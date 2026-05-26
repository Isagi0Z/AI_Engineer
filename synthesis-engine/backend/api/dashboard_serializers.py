"""
api.dashboard_serializers
=========================
Backward-compatible payload serialization for the dashboard UI.
"""

from __future__ import annotations

from typing import Any, Dict

from api.orchestration_service import result_to_response
from api.runtime_dispatch import build_runtime_config
from demos.demo_runner import DemoRunResult


def run_result_to_dashboard_payload(result: DemoRunResult) -> Dict[str, Any]:
    """Map DemoRunResult → flat dashboard dict (legacy UI shape)."""
    r = result_to_response(result)
    validations = []
    for vr in r.validation_reports:
        for viol in vr.violations:
            validations.append(
                {
                    "phase_id": vr.phase_id,
                    "cycle": vr.cycle,
                    "passed": vr.passed,
                    "rule_id": viol.get("rule_id"),
                    "message": viol.get("message"),
                    "blocking": viol.get("blocking", True),
                    "duration_ms": vr.duration_ms,
                }
            )
        if not vr.violations and vr.passed:
            validations.append(
                {
                    "phase_id": vr.phase_id,
                    "cycle": vr.cycle,
                    "passed": True,
                    "duration_ms": vr.duration_ms,
                }
            )

    repairs = [
        {
            "phase_id": re.phase_id,
            "cycle": re.cycle,
            "success": re.success,
            "repaired_nodes": re.repaired_nodes,
            "duration_ms": re.duration_ms,
            "details": re.details,
        }
        for re in r.repair_events
    ]

    phases = []
    for ps in r.phase_summaries:
        phase_vr = [v for v in r.validation_reports if v.phase_id == ps.phase_id]
        phase_re = [x for x in r.repair_events if x.phase_id == ps.phase_id]
        phases.append(
            {
                "phase_id": ps.phase_id,
                "started_at": None,
                "execute_ms": ps.execute_ms,
                "validate_repair_ms": ps.validate_repair_ms,
                "total_ms": ps.total_ms,
                "repair_cycles": ps.repair_cycles,
                "passed": ps.passed,
                "contract_type": ps.contract_type,
                "summary": ps.summary,
                "injected": ps.injected,
                "validations": [
                    {
                        "cycle": v.cycle,
                        "passed": v.passed,
                        "total_errors": v.total_errors,
                        "duration_ms": v.duration_ms,
                        "violations": v.violations,
                    }
                    for v in phase_vr
                ],
                "repairs": [
                    {
                        "cycle": x.cycle,
                        "success": x.success,
                        "repaired_nodes": x.repaired_nodes,
                        "duration_ms": x.duration_ms,
                        "details": x.details,
                    }
                    for x in phase_re
                ],
            }
        )

    rg = r.runtime_graph
    runtime_graph = None
    if rg:
        runtime_graph = {
            "app_name": rg.app_name,
            "overall_status": rg.overall_status,
            "nodes": [n.model_dump() for n in rg.nodes],
            "edges": rg.edge_count,
            "snapshots": rg.snapshot_count,
            "heal_attempts": rg.heal_attempts,
            "total_heals": rg.total_heals,
            "total_failures": rg.total_failures,
            "execution_events": rg.execution_events,
        }

    m = r.metrics_snapshot
    runtime_config = {}
    try:
        runtime_config = build_runtime_config(str(r.run_id))
    except Exception:
        runtime_config = {}

    return {
        "run_id": r.run_id,
        "scenario_id": r.scenario_id,
        "run_state": r.run_state,
        "succeeded": r.succeeded,
        "total_ms": m.total_ms,
        "prompt": r.prompt,
        "phases": phases,
        "validations": validations,
        "repairs": repairs,
        "events": [e.model_dump() for e in r.orchestration_events],
        "metrics": {
            "total_ms": m.total_ms,
            "run_state": m.run_state,
            "total_token_usage": m.total_token_usage,
            "total_llm_calls": m.total_llm_calls,
            "total_repair_attempts": m.total_repair_attempts,
            "phases_passed": m.phases_passed,
            "phases_total": m.phases_total,
            "validation_events": m.validation_event_count,
            "repair_events": m.repair_event_count,
        },
        "runtime_graph": runtime_graph,
        "startup_order": rg.startup_order if rg else [],
        "recovery_trace": r.recovery_trace,
        "runtime_config": runtime_config or None,
    }
