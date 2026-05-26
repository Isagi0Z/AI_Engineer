"""
phase3.metadata.runtime_metadata
================================
Runtime metadata — dependency, execution, and binding metadata.
"""

from __future__ import annotations

from core.contracts.phase3_contracts import RuntimeMetadata, RuntimeRegistration
from phase3.state import Phase3ExecutionState


class RuntimeMetadataSynthesizer:
    async def synthesize(self, state: Phase3ExecutionState) -> Phase3ExecutionState:
        bp = state.blueprint
        plan = bp.runtime_composition
        registrations: list[RuntimeRegistration] = []
        name_to_reg: dict[str, str] = {}

        id_to_name = {c.node_id: c.component_name for c in plan.components}
        for i, comp in enumerate(plan.components):
            reg = RuntimeRegistration(
                component_type=comp.component_type,
                component_name=comp.component_name,
                generation_mode=comp.generation_mode,
                init_order=i,
                dependencies=[id_to_name[d] for d in comp.dependencies if d in id_to_name],
                config={
                    **comp.config,
                    "binding": _binding_for_type(comp.component_type, state),
                },
            )
            registrations.append(reg)
            name_to_reg[comp.component_name] = comp.component_name

        startup = [r.component_name for r in sorted(registrations, key=lambda x: x.init_order)]

        state.runtime_metadata = RuntimeMetadata(
            app_id=bp.run_id,
            app_name=state.ui_schema.app_name if state.ui_schema else "App",
            app_version="1.0.0",
            registrations=registrations,
            startup_order=startup,
            shutdown_order=list(reversed(startup)),
            feature_flags={"hot_reload": plan.is_hot_reload},
        )
        return state


def _binding_for_type(component_type: str, state: Phase3ExecutionState) -> dict:
    if component_type == "db" and state.db_schema:
        return {"tables": [t.table_name for t in state.db_schema.tables]}
    if component_type == "api" and state.api_contract:
        return {
            "base_path": state.api_contract.base_path,
            "endpoint_count": len(state.api_contract.endpoints),
        }
    if component_type == "ui" and state.ui_schema:
        return {"component_count": len(state.ui_schema.components)}
    if component_type == "rbac" and state.rbac_contract:
        return {"rule_count": len(state.rbac_contract.policy_rules)}
    if component_type == "workflow" and state.workflow_contract:
        return {"workflow_count": len(state.workflow_contract.workflows)}
    return {}
