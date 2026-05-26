"""
api.orchestration_service
=========================
Shared orchestration logic for FastAPI routes (DemoRunner integration).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from api.run_store import RUN_STORE, StoredRun
from api.schemas import (
    MetricsSnapshot,
    OrchestrationEventSummary,
    OrchestrationRunResponse,
    PhaseSummary,
    RepairEventSummary,
    RuntimeGraphState,
    RuntimeNodeState,
    ValidationReportSummary,
)
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.phase4_contracts import RuntimeGraph
from demos.demo_runner import DemoRunner, DemoRunResult
from demos.failure_injection import FailureInjection, get_injection
from demos.scenarios import DemoScenario, get_scenario, list_scenario_ids
from orchestration.enums import RunState
from orchestration.repair_router import RepairRouter
from orchestration.retry_manager import RetryManager
from orchestration.validator_router import ValidatorRouter


def resolve_scenario(
    prompt: str,
    scenario_id: Optional[str] = None,
) -> DemoScenario:
    if scenario_id:
        if scenario_id not in list_scenario_ids():
            raise ValueError(f"Unknown scenario: {scenario_id}")
        base = get_scenario(scenario_id)
        text = prompt.strip() or base.prompt
        return DemoScenario(
            id=base.id,
            title=base.title,
            domain=base.domain,
            prompt=text,
            orchestration=base.orchestration,
            expected=base.expected,
            validation_risks=base.validation_risks,
        )
    return DemoScenario(
        id="custom",
        title="Custom synthesis run",
        domain="custom",
        prompt=prompt,
        orchestration={"pipeline_mode": "FULL"},
        expected={},
    )


async def run_synthesis(
    prompt: str,
    scenario_id: Optional[str] = None,
    injection: Optional[FailureInjection] = None,
    post_recovery: Optional[FailureInjection] = None,
) -> OrchestrationRunResponse:
    scenario = resolve_scenario(prompt, scenario_id)
    runner = DemoRunner()
    result = await runner.run(scenario, injection=injection, post_recovery=post_recovery)
    return persist_run(result)


def persist_run(result: DemoRunResult) -> OrchestrationRunResponse:
    response = result_to_response(result)
    stored = StoredRun(result=result, payload=response.model_dump(mode="json"))
    RUN_STORE.put(result.run_id, stored)
    RUN_STORE.set_active(str(result.run_id))
    _activate_live_runtime(stored)
    return response


def _activate_live_runtime(stored: StoredRun) -> None:
    """Build RuntimeAssembly and mount synthesized CRUD routes on the orchestration app."""
    spec = stored.result.context.get_phase_output("phase3")
    if not isinstance(spec, ExecutableAppSpec):
        return
    try:
        from api.main import app
        from runtime.assembly import build_assembly, mount_synthesis_routes

        assembly = build_assembly(spec, run_id=str(stored.result.run_id))
        stored.assembly = assembly
        mount_synthesis_routes(app, assembly)
    except Exception:
        pass


def result_to_response(result: DemoRunResult) -> OrchestrationRunResponse:
    ctx = result.context
    now = datetime.now(timezone.utc).isoformat()

    phase_summaries = [
        PhaseSummary(
            phase_id=p.phase_id,
            passed=p.passed,
            contract_type=p.contract_type,
            execute_ms=p.execute_ms,
            validate_repair_ms=p.validate_repair_ms,
            total_ms=p.total_ms,
            repair_cycles=p.repair_cycles,
            injected=p.injected,
            summary=p.summary,
        )
        for p in result.phases
    ]

    validation_reports: List[ValidationReportSummary] = []
    repair_events: List[RepairEventSummary] = []

    for p in result.phases:
        for v in p.validations:
            validation_reports.append(
                ValidationReportSummary(
                    phase_id=p.phase_id,
                    cycle=v.cycle,
                    passed=v.passed,
                    total_errors=v.total_errors,
                    duration_ms=v.duration_ms,
                    violations=list(v.violations),
                )
            )
        for r in p.repairs:
            repair_events.append(
                RepairEventSummary(
                    phase_id=p.phase_id,
                    cycle=r.cycle,
                    success=r.success,
                    repaired_nodes=r.repaired_nodes,
                    duration_ms=r.duration_ms,
                    details=dict(r.details),
                )
            )

    orchestration_events = [
        OrchestrationEventSummary(
            timestamp=e.timestamp.isoformat() if e.timestamp else None,
            event=e.event,
            payload=dict(e.payload),
        )
        for e in result.events
    ]

    runtime_graph, startup_order = _runtime_graph_from_context(ctx)
    metrics = MetricsSnapshot(
        run_id=str(result.run_id),
        run_state=result.run_state.value,
        total_ms=result.total_ms,
        total_token_usage=ctx.run_record.total_token_usage,
        total_llm_calls=ctx.run_record.total_llm_calls,
        total_repair_attempts=ctx.run_record.total_repair_attempts,
        phases_passed=sum(1 for p in result.phases if p.passed),
        phases_total=len(result.phases),
        validation_event_count=len([e for e in result.events if "validation" in e.event]),
        repair_event_count=len([e for e in result.events if "repair" in e.event]),
        captured_at=now,
    )

    if runtime_graph:
        runtime_graph.startup_order = startup_order

    return OrchestrationRunResponse(
        run_id=str(result.run_id),
        scenario_id=result.scenario_id,
        run_state=result.run_state.value,
        succeeded=result.run_state == RunState.SUCCEEDED,
        prompt=ctx.user_prompt.raw_text if ctx.user_prompt else "",
        phase_summaries=phase_summaries,
        validation_reports=validation_reports,
        repair_events=repair_events,
        orchestration_events=orchestration_events,
        runtime_graph=runtime_graph,
        metrics_snapshot=metrics,
        recovery_trace=result.recovery_trace,
    )


def _runtime_graph_from_context(ctx) -> Tuple[Optional[RuntimeGraphState], List[str]]:
    startup_order: List[str] = []
    spec = ctx.get_phase_output("phase3")
    if isinstance(spec, ExecutableAppSpec):
        startup_order = list(spec.runtime_metadata.startup_order)

    rg = ctx.get_phase_output("phase4")
    if not isinstance(rg, RuntimeGraph):
        return None, startup_order

    return (
        RuntimeGraphState(
            app_name=rg.app_name,
            overall_status=rg.overall_status.value,
            nodes=[
                RuntimeNodeState(
                    name=n.name,
                    type=n.node_type.value,
                    status=n.status.value,
                    last_error=n.last_error,
                    restart_count=n.restart_count,
                )
                for n in rg.nodes
            ],
            edge_count=len(rg.edges),
            snapshot_count=len(rg.snapshots),
            heal_attempts=rg.heal_attempts,
            total_heals=rg.total_heals,
            total_failures=rg.total_failures,
            startup_order=startup_order,
            execution_events=[
                {"type": ev.event_type, "description": ev.description}
                for ev in rg.execution_events[-20:]
            ],
        ),
        startup_order,
    )


def get_stored_run(run_id: Optional[str] = None) -> StoredRun:
    rid = run_id or RUN_STORE.active_run_id
    if not rid:
        raise LookupError("No active run. POST /synthesize first.")
    stored = RUN_STORE.get(rid)
    if stored is None:
        raise LookupError(f"Run not found: {rid}")
    return stored


async def inject_failure(
    run_id: str,
    injection_key: str,
    phase_id: Optional[str] = None,
) -> OrchestrationRunResponse:
    stored = get_stored_run(run_id)
    inj = get_injection(injection_key)
    target_phase = phase_id or inj.phase
    contract = stored.result.context.get_phase_output(target_phase)
    if contract is None:
        raise ValueError(f"No contract for phase {target_phase}")

    corrupted = inj.corrupt(contract, stored.result.context)
    stored.result.context.set_phase_output(target_phase, corrupted)

    response = result_to_response(stored.result)
    RUN_STORE.update_from_result(stored.result)
    RUN_STORE.set_active(run_id)
    return response


async def trigger_repair(
    run_id: str,
    phase_id: str = "phase3",
    revalidate: bool = True,
) -> OrchestrationRunResponse:
    stored = get_stored_run(run_id)
    ctx = stored.result.context
    contract = ctx.get_phase_output(phase_id)
    if contract is None:
        raise ValueError(f"No contract for phase {phase_id}")

    runner = DemoRunner()
    validator = ValidatorRouter(runner._registry)
    repair_router = RepairRouter(runner._registry, RetryManager())

    report = await validator.validate(contract, phase_id, ctx)
    if report.is_passing:
        return result_to_response(stored.result)

    patched, repaired_ids = await repair_router.repair(contract, report, phase_id, ctx)
    if repaired_ids:
        ctx.set_phase_output(phase_id, patched)
        executor = runner._registry.get_phase(phase_id)
        if patched.dirty_node_ids and executor:
            phase_inputs = {
                "phase1": ctx.user_prompt,
                "phase2": ctx.get_phase_output("phase1"),
                "phase3": ctx.get_phase_output("phase2"),
                "phase4": ctx.get_phase_output("phase3"),
            }
            inp = phase_inputs.get(phase_id) or ctx.user_prompt
            try:
                patched = await executor.execute_partial(inp, patched.dirty_node_ids, ctx)
                ctx.set_phase_output(phase_id, patched)
            except Exception:
                pass

        if phase_id == "phase4" and revalidate:
            recovery = await runner._run_post_recovery(
                ctx,
                get_injection("phase4:node_fail"),
                stored.result.events,
            )
            stored.result.recovery_trace = recovery

    response = persist_run(stored.result)
    return response
