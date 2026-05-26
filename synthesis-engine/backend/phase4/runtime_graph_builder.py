"""
phase4.runtime_graph_builder
============================
Assemble final RuntimeGraph contract from live runtime state.
"""

from __future__ import annotations

from datetime import datetime, timezone

from core.contracts.enums import PhaseStatus, RuntimeStatus
from core.contracts.phase4_contracts import RuntimeGraph, RuntimeSnapshot

from phase4.state import Phase4ExecutionState


class RuntimeGraphBuilder:
    def build(self, state: Phase4ExecutionState) -> RuntimeGraph:
        spec = state.app_spec
        meta = spec.runtime_metadata

        for node in state.planned_nodes:
            runtime = _runtime_for_name(state, node.name)
            if runtime is not None:
                node.status = RuntimeStatus.RUNNING
                node.started_at = datetime.now(timezone.utc)
                node.last_healthy_at = node.started_at
                node.record_event("started", f"Runtime '{node.name}' started")

        overall = RuntimeStatus.RUNNING
        if any(n.status == RuntimeStatus.FAILED for n in state.planned_nodes):
            overall = RuntimeStatus.DEGRADED
        if not state.planned_nodes:
            overall = RuntimeStatus.FAILED

        graph = RuntimeGraph(
            run_id=spec.run_id,
            phase="phase4",
            status=PhaseStatus.COMPLETED,
            app_id=meta.app_id,
            app_name=meta.app_name,
            overall_status=overall,
            nodes=state.planned_nodes,
            edges=state.planned_edges,
            execution_graph=state.execution_graph,
            snapshots=[],
        )

        snapshot = RuntimeSnapshot(
            trigger="startup",
            node_statuses={str(n.node_id): n.status.value for n in graph.nodes},
            is_healthy=graph.is_fully_healthy(),
            notes="Initial runtime assembly",
        )
        graph.snapshots.append(snapshot)
        if snapshot.is_healthy:
            graph.last_healthy_snapshot_id = snapshot.snapshot_id
        graph.add_event("runtime_started", f"Application '{meta.app_name}' running")

        state.runtime_graph = graph
        return graph


def _runtime_for_name(state: Phase4ExecutionState, name: str):
    reg = next(
        (r for r in state.app_spec.runtime_metadata.registrations if r.component_name == name),
        None,
    )
    if reg is None:
        return None
    mapping = {
        "db": state.db_runtime,
        "api": state.api_runtime,
        "ui": state.ui_runtime,
        "rbac": state.rbac_runtime,
        "workflow": state.workflow_runtime,
        "event_bus": state.event_bus,
    }
    return mapping.get(reg.component_type)
