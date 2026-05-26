"""
phase4.assembly.assembly_planner
==================================
DynamicRuntimeAssemblyPlanner — dependency-aware runtime assembly plan.
"""

from __future__ import annotations

from core.contracts.enums import RuntimeNodeType, RuntimeStatus
from core.contracts.phase4_contracts import RuntimeNode, RuntimeNodeConfig

from phase4.graph.dependency_resolver import RuntimeDependencyResolver
from phase4.state import Phase4ExecutionState

_COMPONENT_TO_NODE_TYPE = {
    "db": RuntimeNodeType.DB_RUNTIME,
    "api": RuntimeNodeType.API_RUNTIME,
    "ui": RuntimeNodeType.UI_RUNTIME,
    "rbac": RuntimeNodeType.RBAC_RUNTIME,
    "workflow": RuntimeNodeType.WORKFLOW_RUNTIME,
    "event_bus": RuntimeNodeType.EVENT_BUS,
}


class DynamicRuntimeAssemblyPlanner:
    """Build runtime registration plan and planned RuntimeNodes from AppSpec."""

    def __init__(self) -> None:
        self._resolver = RuntimeDependencyResolver()

    async def plan(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        spec = state.app_spec
        meta = spec.runtime_metadata
        registrations = list(meta.registrations)

        order = self._resolver.resolve(registrations)
        if meta.startup_order:
            ordered_known = [n for n in meta.startup_order if n in {r.component_name for r in registrations}]
            tail = [n for n in order if n not in ordered_known]
            state.startup_order = ordered_known + tail
        else:
            state.startup_order = order

        planned: list[RuntimeNode] = []
        for reg in registrations:
            node_type = _COMPONENT_TO_NODE_TYPE.get(
                reg.component_type, RuntimeNodeType.ORCHESTRATOR
            )
            contract_id = _contract_id_for_type(reg.component_type, spec)
            planned.append(
                RuntimeNode(
                    node_type=node_type,
                    name=reg.component_name,
                    status=RuntimeStatus.INITIALIZING,
                    config=RuntimeNodeConfig(
                        source_contract_id=contract_id,
                        config={
                            **reg.config,
                            "component_type": reg.component_type,
                            "dependencies": reg.dependencies,
                        },
                    ),
                    is_hot_patchable=True,
                )
            )

        state.planned_nodes = planned
        return state


def _contract_id_for_type(component_type: str, spec) -> object:
    mapping = {
        "db": spec.db_schema.node_id,
        "api": spec.api_contract.node_id,
        "ui": spec.ui_schema.node_id,
        "rbac": spec.rbac_contract.node_id,
        "workflow": spec.workflow_contract.node_id,
        "event_bus": spec.event_contract.node_id,
    }
    return mapping.get(component_type)
