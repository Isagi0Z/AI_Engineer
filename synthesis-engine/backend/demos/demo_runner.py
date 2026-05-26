#!/usr/bin/env python
"""
demos.demo_runner
=================
Full synthesis pipeline demo runner (phases 1→4) with traced orchestration.

Usage:
    python -m demos.demo_runner crm
    python -m demos.demo_runner crm --inject phase3:rbac
    python -m demos.demo_runner crm --post-recovery phase4:node_fail
    python -m demos.demo_runner --list
    python -m demos.demo_runner --list-injections
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from core.contracts.base import PhaseContract, UserPrompt
from core.contracts.phase1_contracts import ValidatedSemanticIR
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.phase4_contracts import RuntimeGraph
from core.dag.checkpoint import CheckpointManager
from orchestration.context import OrchestrationContext
from orchestration.enums import OrchestrationEvent, PipelineMode, RunState
from orchestration.pipeline import MAX_REPAIR_CYCLES_PER_PHASE, PHASE_SEQUENCE, MasterPipeline
from orchestration.registry import PhaseRegistry
from orchestration.repair_router import RepairRouter
from orchestration.retry_manager import RetryManager
from orchestration.validator_router import ValidatorRouter
from phase1.bootstrap import register_phase1
from phase2.bootstrap import register_phase2
from phase3.bootstrap import register_phase3
from phase4.bootstrap import register_phase4

from demos.failure_injection import FailureInjection, get_injection, list_injections
from demos.scenarios import DemoScenario, get_scenario, list_scenario_ids, load_scenarios


# ---------------------------------------------------------------------------
# Trace model
# ---------------------------------------------------------------------------


@dataclass
class ValidationRecord:
    cycle: int
    passed: bool
    total_errors: int
    violations: List[Dict[str, Any]]
    duration_ms: float


@dataclass
class RepairRecord:
    cycle: int
    success: bool
    repaired_nodes: int
    duration_ms: float
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PhaseTrace:
    phase_id: str
    started_at: datetime
    execute_ms: float = 0.0
    validate_repair_ms: float = 0.0
    total_ms: float = 0.0
    repair_cycles: int = 0
    passed: bool = False
    contract_type: str = ""
    summary: Dict[str, Any] = field(default_factory=dict)
    validations: List[ValidationRecord] = field(default_factory=list)
    repairs: List[RepairRecord] = field(default_factory=list)
    injected: Optional[str] = None


@dataclass
class EventRecord:
    timestamp: datetime
    event: str
    payload: Dict[str, Any]


@dataclass
class DemoRunResult:
    scenario_id: str
    run_id: UUID
    run_state: RunState
    context: OrchestrationContext
    phases: List[PhaseTrace]
    events: List[EventRecord]
    total_ms: float
    recovery_trace: Optional[Dict[str, Any]] = None


class DemoTraceHook:
    """Captures orchestration lifecycle events from OrchestrationContext.emit."""

    def __init__(self, events: List[EventRecord]) -> None:
        self._events = events

    async def on_event(
        self,
        event: OrchestrationEvent,
        context: OrchestrationContext,
        payload: Dict[str, Any],
    ) -> None:
        self._events.append(
            EventRecord(
                timestamp=datetime.now(timezone.utc),
                event=event.value,
                payload=dict(payload),
            )
        )


# ---------------------------------------------------------------------------
# Contract summaries
# ---------------------------------------------------------------------------


def _summarize_contract(contract: PhaseContract) -> Dict[str, Any]:
    if isinstance(contract, UserPrompt):
        return {"prompt_chars": len(contract.raw_text)}
    if isinstance(contract, ValidatedSemanticIR):
        return {
            "entities": [e.name for e in contract.entities],
            "workflows": [w.name for w in contract.workflows],
            "roles": [r.name for r in contract.roles],
            "features": len(contract.features),
            "ambiguities": len(contract.ambiguities),
        }
    if isinstance(contract, ExecutableSystemBlueprint):
        return {
            "services": len(contract.services),
            "api_groups": len(contract.api_topology.groups) if contract.api_topology else 0,
            "entities": len(contract.data_relationships.entities),
            "workflows": len(contract.workflow_architecture.workflows)
            if contract.workflow_architecture
            else 0,
            "pattern": contract.architecture_pattern.value
            if hasattr(contract.architecture_pattern, "value")
            else str(contract.architecture_pattern),
        }
    if isinstance(contract, ExecutableAppSpec):
        return {
            "tables": len(contract.db_schema.tables),
            "endpoints": len(contract.api_contract.endpoints),
            "ui_components": len(contract.ui_schema.components),
            "policy_rules": len(contract.rbac_contract.policy_rules),
            "workflows": len(contract.workflow_contract.workflows),
            "runtime_regs": len(contract.runtime_metadata.registrations),
            "completeness": round(contract.contract_completeness, 3),
        }
    if isinstance(contract, RuntimeGraph):
        return {
            "app_name": contract.app_name,
            "overall_status": contract.overall_status.value,
            "nodes": [
                {"name": n.name, "type": n.node_type.value, "status": n.status.value}
                for n in contract.nodes
            ],
            "edges": len(contract.edges),
            "snapshots": len(contract.snapshots),
            "heal_attempts": contract.heal_attempts,
            "execution_events": len(contract.execution_events),
        }
    return {"type": type(contract).__name__}


# ---------------------------------------------------------------------------
# Demo runner
# ---------------------------------------------------------------------------


class DemoRunner:
    """
    Runs phases 1→4 with MasterPipeline validate/repair loops,
    preserving OrchestrationContext and collecting trace data.
    """

    def __init__(self, registry: Optional[PhaseRegistry] = None) -> None:
        self._registry = registry or self._build_registry()
        self._checkpoints = CheckpointManager()
        self._pipeline = MasterPipeline(self._registry, self._checkpoints)
        self._validator_router = ValidatorRouter(self._registry)
        self._repair_router = RepairRouter(self._registry, RetryManager())

    @staticmethod
    def _build_registry() -> PhaseRegistry:
        registry = PhaseRegistry()
        register_phase1(registry)
        register_phase2(registry)
        register_phase3(registry)
        register_phase4(registry)
        return registry

    async def run(
        self,
        scenario: DemoScenario,
        injection: Optional[FailureInjection] = None,
        post_recovery: Optional[FailureInjection] = None,
    ) -> DemoRunResult:
        prompt = scenario.user_prompt()
        events: List[EventRecord] = []
        ctx = OrchestrationContext(
            run_id=prompt.run_id,
            user_prompt=prompt,
            pipeline_mode=PipelineMode.FULL,
            config={
                "scenario_id": scenario.id,
                "demo_injection": injection.name if injection else None,
            },
        )
        ctx.register_hook(DemoTraceHook(events))
        ctx.run_record.state = RunState.RUNNING

        await ctx.emit(OrchestrationEvent.RUN_STARTED, {
            "scenario_id": scenario.id,
            "title": scenario.title,
        })

        run_t0 = time.perf_counter()
        phase_traces: List[PhaseTrace] = []
        current_input: Any = prompt

        for phase_id in PHASE_SEQUENCE:
            ptrace = PhaseTrace(phase_id=phase_id, started_at=datetime.now(timezone.utc))
            phase_t0 = time.perf_counter()

            executor = self._registry.get_phase(phase_id)
            if executor is None:
                ptrace.passed = False
                phase_traces.append(ptrace)
                ctx.mark_phase_failed(phase_id)
                break

            ctx.mark_phase_started(phase_id)
            await ctx.emit(OrchestrationEvent.PHASE_STARTED, {"phase_id": phase_id})

            exec_t0 = time.perf_counter()
            try:
                output = await executor.execute(current_input, ctx)
            except Exception as exc:
                await ctx.emit(OrchestrationEvent.PHASE_FAILED, {
                    "phase_id": phase_id,
                    "error": str(exc),
                })
                ptrace.passed = False
                ptrace.total_ms = (time.perf_counter() - phase_t0) * 1000
                phase_traces.append(ptrace)
                ctx.mark_phase_failed(phase_id)
                break
            ptrace.execute_ms = (time.perf_counter() - exec_t0) * 1000
            ptrace.contract_type = type(output).__name__

            if injection and injection.phase == phase_id:
                output = injection.corrupt(output, ctx)
                ptrace.injected = injection.name
                await ctx.emit(OrchestrationEvent.CONTRACT_INVALIDATED, {
                    "phase_id": phase_id,
                    "reason": injection.description,
                })

            vr_t0 = time.perf_counter()
            output, passed, cycles, validations, repairs = await self._validate_repair_loop(
                phase_id, output, ctx, phase_input=current_input
            )
            ptrace.validate_repair_ms = (time.perf_counter() - vr_t0) * 1000
            ptrace.repair_cycles = cycles
            ptrace.validations = validations
            ptrace.repairs = repairs
            ptrace.passed = passed

            if not passed or output is None:
                ptrace.total_ms = (time.perf_counter() - phase_t0) * 1000
                phase_traces.append(ptrace)
                ctx.mark_phase_failed(phase_id)
                ctx.run_record.state = RunState.FAILED
                break

            ptrace.summary = _summarize_contract(output)
            ptrace.total_ms = (time.perf_counter() - phase_t0) * 1000
            phase_traces.append(ptrace)

            await self._save_checkpoint_safe(phase_id, output, ctx)
            current_input = output

        else:
            ctx.mark_run_completed()
            await ctx.emit(OrchestrationEvent.RUN_COMPLETED, {
                "run_id": str(ctx.run_id),
            })

        total_ms = (time.perf_counter() - run_t0) * 1000
        recovery_trace: Optional[Dict[str, Any]] = None

        if post_recovery and ctx.get_phase_output(post_recovery.phase):
            recovery_trace = await self._run_post_recovery(ctx, post_recovery, events)

        return DemoRunResult(
            scenario_id=scenario.id,
            run_id=ctx.run_id,
            run_state=ctx.run_record.state,
            context=ctx,
            phases=phase_traces,
            events=events,
            total_ms=total_ms,
            recovery_trace=recovery_trace,
        )

    async def _validate_repair_loop(
        self,
        phase_id: str,
        output: PhaseContract,
        context: OrchestrationContext,
        phase_input: Any,
    ) -> tuple[
        Optional[PhaseContract],
        bool,
        int,
        List[ValidationRecord],
        List[RepairRecord],
    ]:
        executor = self._registry.get_phase(phase_id)
        validations: List[ValidationRecord] = []
        repairs: List[RepairRecord] = []
        repair_cycle = 0

        while repair_cycle <= MAX_REPAIR_CYCLES_PER_PHASE:
            v_t0 = time.perf_counter()
            report = await self._validator_router.validate(output, phase_id, context)
            v_ms = (time.perf_counter() - v_t0) * 1000

            validations.append(
                ValidationRecord(
                    cycle=repair_cycle,
                    passed=report.is_passing,
                    total_errors=report.total_errors,
                    violations=[
                        {
                            "rule_id": v.rule_id,
                            "message": v.message,
                            "blocking": v.is_blocking,
                        }
                        for v in report.violations[:8]
                    ],
                    duration_ms=v_ms,
                )
            )

            if report.is_passing:
                context.mark_phase_completed(phase_id, output)
                await context.emit(OrchestrationEvent.PHASE_COMPLETED, {
                    "phase_id": phase_id,
                    "repair_cycles": repair_cycle,
                })
                return output, True, repair_cycle, validations, repairs

            if repair_cycle >= MAX_REPAIR_CYCLES_PER_PHASE:
                await context.emit(OrchestrationEvent.PHASE_FAILED, {
                    "phase_id": phase_id,
                    "reason": "repair_cycles_exhausted",
                })
                return None, False, repair_cycle, validations, repairs

            r_t0 = time.perf_counter()
            output, repaired_ids = await self._repair_router.repair(
                output, report, phase_id, context
            )
            r_ms = (time.perf_counter() - r_t0) * 1000
            repairs.append(
                RepairRecord(
                    cycle=repair_cycle,
                    success=bool(repaired_ids),
                    repaired_nodes=len(repaired_ids),
                    duration_ms=r_ms,
                    details={"violation_count": report.total_errors},
                )
            )

            if not repaired_ids:
                return None, False, repair_cycle, validations, repairs

            if output.dirty_node_ids and executor:
                try:
                    output = await executor.execute_partial(
                        phase_input, output.dirty_node_ids, context
                    )
                except Exception:
                    return None, False, repair_cycle, validations, repairs

            repair_cycle += 1

        return None, False, repair_cycle, validations, repairs

    async def _save_checkpoint_safe(
        self,
        phase_id: str,
        output: PhaseContract,
        context: OrchestrationContext,
    ) -> None:
        try:
            await self._pipeline._save_checkpoint(phase_id, output, context)  # type: ignore[attr-defined]
        except Exception:
            pass

    async def _run_post_recovery(
        self,
        context: OrchestrationContext,
        injection: FailureInjection,
        events: List[EventRecord],
    ) -> Dict[str, Any]:
        """After a successful run, inject a runtime fault and trigger repair."""
        phase_id = injection.phase
        contract = context.get_phase_output(phase_id)
        if contract is None:
            return {"error": "no contract for post-recovery"}

        corrupted = injection.corrupt(contract, context)
        context.set_phase_output(phase_id, corrupted)

        t0 = time.perf_counter()
        report = await self._validator_router.validate(corrupted, phase_id, context)
        if report.is_passing:
            return {
                "phase_id": phase_id,
                "injection": injection.name,
                "note": "validation passed after injection (no repair needed)",
            }

        patched, repaired_ids = await self._repair_router.repair(
            corrupted, report, phase_id, context
        )
        if repaired_ids:
            context.set_phase_output(phase_id, patched)
            executor = self._registry.get_phase(phase_id)
            if patched.dirty_node_ids and executor:
                try:
                    patched = await executor.execute_partial(
                        patched, patched.dirty_node_ids, context
                    )
                except Exception as exc:
                    return {"error": str(exc)}
                context.set_phase_output(phase_id, patched)

        report2 = await self._validator_router.validate(
            context.get_phase_output(phase_id), phase_id, context
        )
        return {
            "phase_id": phase_id,
            "injection": injection.name,
            "description": injection.description,
            "initial_violations": report.total_errors,
            "repaired_nodes": len(repaired_ids),
            "final_passing": report2.is_passing,
            "duration_ms": (time.perf_counter() - t0) * 1000,
            "runtime_nodes": _summarize_contract(context.get_phase_output(phase_id)).get(
                "nodes", []
            ),
        }


# ---------------------------------------------------------------------------
# Formatted output
# ---------------------------------------------------------------------------


class DemoFormatter:
    def __init__(self, use_color: bool = True) -> None:
        self._color = use_color and sys.stdout.isatty()

    def _c(self, code: str, text: str) -> str:
        if not self._color:
            return text
        return f"\033[{code}m{text}\033[0m"

    def _ok(self, text: str) -> str:
        return self._c("32", text)

    def _fail(self, text: str) -> str:
        return self._c("31", text)

    def _warn(self, text: str) -> str:
        return self._c("33", text)

    def _hdr(self, text: str) -> str:
        return self._c("1;36", text)

    def print_run(self, scenario: DemoScenario, result: DemoRunResult) -> None:
        lines: List[str] = []
        lines.append("")
        lines.append(self._hdr("=" * 72))
        lines.append(self._hdr(f"  SYNTHESIS DEMO - {scenario.title}"))
        lines.append(self._hdr(f"  Scenario: {scenario.id}  |  Run: {result.run_id}"))
        lines.append(self._hdr("=" * 72))
        lines.append("")

        state = result.run_state.value.upper()
        state_str = self._ok(state) if result.run_state == RunState.SUCCEEDED else self._fail(state)
        lines.append(f"  Run state: {state_str}    Total time: {result.total_ms:.0f} ms")
        lines.append("")

        for pt in result.phases:
            lines.extend(self._format_phase(pt))

        lines.extend(self._format_events(result.events))
        lines.extend(self._format_runtime_startup(result))

        if result.recovery_trace:
            lines.append(self._hdr("-" * 72))
            lines.append(self._hdr("  RUNTIME RECOVERY (post-run injection)"))
            lines.append(self._hdr("-" * 72))
            for k, v in result.recovery_trace.items():
                lines.append(f"    {k}: {v}")
            lines.append("")

        lines.append(self._hdr("-" * 72))
        lines.append("  Expected vs actual (Phase 1)")
        ir = result.context.get_phase_output("phase1")
        if ir:
            actual_ent = [e.name for e in ir.entities]
            lines.append(f"    Expected entities: {scenario.expected_entities}")
            lines.append(f"    Actual entities:   {actual_ent}")
        lines.append(self._hdr("=" * 72))
        lines.append("")

        text = "\n".join(lines)
        try:
            print(text)
        except UnicodeEncodeError:
            print(text.encode("ascii", errors="replace").decode("ascii"))

    def _format_phase(self, pt: PhaseTrace) -> List[str]:
        out: List[str] = []
        status = self._ok("PASS") if pt.passed else self._fail("FAIL")
        out.append(self._hdr(f"-- {pt.phase_id.upper()} {status} --"))
        out.append(
            f"    Execute: {pt.execute_ms:.0f} ms  |  "
            f"Validate/Repair: {pt.validate_repair_ms:.0f} ms  |  "
            f"Total: {pt.total_ms:.0f} ms  |  "
            f"Repair cycles: {pt.repair_cycles}"
        )
        if pt.injected:
            out.append(f"    {self._warn('! Injected fault:')} {pt.injected}")
        if pt.summary:
            out.append(f"    Contract: {pt.contract_type}")
            for key, val in pt.summary.items():
                if key == "nodes" and isinstance(val, list):
                    out.append(f"      {key}:")
                    for node in val[:12]:
                        out.append(f"        - {node['name']} ({node['type']}) -> {node['status']}")
                elif isinstance(val, list) and len(val) > 6:
                    out.append(f"      {key}: {val[:6]} … (+{len(val) - 6})")
                else:
                    out.append(f"      {key}: {val}")

        for v in pt.validations:
            tag = self._ok("PASS") if v.passed else self._fail(f"FAIL ({v.total_errors} errors)")
            out.append(f"    Validation cycle {v.cycle}: {tag}  ({v.duration_ms:.0f} ms)")
            for viol in v.violations[:4]:
                prefix = "      [X]" if viol["blocking"] else "      [W]"
                out.append(f"{prefix} [{viol['rule_id']}] {viol['message'][:70]}")

        for r in pt.repairs:
            tag = self._ok("OK") if r.success else self._fail("FAILED")
            out.append(
                f"    Repair cycle {r.cycle}: {tag}  "
                f"({r.repaired_nodes} nodes, {r.duration_ms:.0f} ms)"
            )
        out.append("")
        return out

    def _format_events(self, events: List[EventRecord]) -> List[str]:
        out: List[str] = []
        repair_events = [e for e in events if "repair" in e.event]
        validation_events = [e for e in events if "validation" in e.event]
        if not repair_events and not validation_events:
            return out

        out.append(self._hdr("-- ORCHESTRATION EVENTS (repair / validation) --"))
        for e in validation_events[:6]:
            out.append(f"    [{e.timestamp.strftime('%H:%M:%S')}] {e.event}")
        for e in repair_events[:8]:
            payload = e.payload
            extra = ""
            if "repaired_nodes" in payload:
                extra = f" -> repaired_nodes={payload['repaired_nodes']}"
            if "violations" in payload:
                extra = f" -> violations={payload['violations']}"
            out.append(f"    [{e.timestamp.strftime('%H:%M:%S')}] {e.event}{extra}")
        out.append("")
        return out

    def _format_runtime_startup(self, result: DemoRunResult) -> List[str]:
        rg = result.context.get_phase_output("phase4")
        if not isinstance(rg, RuntimeGraph):
            return []

        out: List[str] = []
        out.append(self._hdr("-- RUNTIME GRAPH SUMMARY --"))
        out.append(f"    App: {rg.app_name}  |  Status: {rg.overall_status.value}")
        out.append(f"    Nodes: {len(rg.nodes)}  |  Edges: {len(rg.edges)}  |  Snapshots: {len(rg.snapshots)}")
        out.append(f"    Heals: {rg.total_heals}  |  Failures: {rg.total_failures}")
        out.append("    Startup order (from registrations):")

        spec = result.context.get_phase_output("phase3")
        if isinstance(spec, ExecutableAppSpec):
            for name in spec.runtime_metadata.startup_order:
                node = rg.get_node_by_name(name)
                if node:
                    st = node.status.value
                    st_disp = self._ok(st) if node.is_healthy() else self._fail(st)
                    out.append(f"      -> {name}: {st_disp}")
                else:
                    out.append(f"      -> {name}: (not in graph)")

        if rg.execution_events:
            out.append("    Recent execution events:")
            for ev in rg.execution_events[-5:]:
                out.append(f"      * {ev.event_type}: {ev.description[:60]}")
        out.append("")
        return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Full synthesis pipeline demo runner (phases 1→4)",
    )
    parser.add_argument("scenario_id", nargs="?", help="Demo scenario id")
    parser.add_argument("--list", action="store_true", help="List scenarios")
    parser.add_argument("--list-injections", action="store_true", help="List fault injections")
    parser.add_argument(
        "--inject",
        metavar="KEY",
        help="Inject fault before validation (e.g. phase3:rbac)",
    )
    parser.add_argument(
        "--post-recovery",
        metavar="KEY",
        help="After successful run, inject fault and trigger repair (e.g. phase4:node_fail)",
    )
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI colors")
    args = parser.parse_args(argv)

    if args.list_injections:
        for key in list_injections():
            inj = get_injection(key)
            print(f"  {key:22}  {inj.description}")
        return 0

    if args.list:
        for s in load_scenarios():
            print(f"  {s.id:12}  {s.title}")
        return 0

    if not args.scenario_id:
        parser.print_help()
        return 1

    if args.scenario_id not in list_scenario_ids():
        print(f"Unknown scenario. Choose: {', '.join(list_scenario_ids())}", file=sys.stderr)
        return 1

    injection = get_injection(args.inject) if args.inject else None
    post_recovery = get_injection(args.post_recovery) if args.post_recovery else None

    scenario = get_scenario(args.scenario_id)
    runner = DemoRunner()
    result = asyncio.run(runner.run(scenario, injection=injection, post_recovery=post_recovery))

    DemoFormatter(use_color=not args.no_color).print_run(scenario, result)
    return 0 if result.run_state == RunState.SUCCEEDED else 1


if __name__ == "__main__":
    raise SystemExit(main())
