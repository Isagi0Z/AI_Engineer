"""
phase3.appspec_builder
======================
Assemble ExecutableAppSpec from Phase3ExecutionState.
"""

from __future__ import annotations

from core.contracts.enums import PhaseStatus
from core.contracts.phase3_contracts import (
    APIContract,
    DBSchemaContract,
    EventContract,
    ExecutableAppSpec,
    RBACContract,
    RuntimeMetadata,
    UISchemaContract,
    WorkflowContract,
)

from phase3.state import Phase3ExecutionState


class AppSpecBuilder:
    def build(self, state: Phase3ExecutionState) -> ExecutableAppSpec:
        bp = state.blueprint
        entity_count = max(1, len(bp.data_relationships.entities))
        tables = state.db_schema.tables if state.db_schema else []
        covered = {t.source_entity_name for t in tables}

        type_refs = 0
        type_ok = 0
        if state.api_contract and state.db_schema:
            for name, schema in state.api_contract.schema_components.items():
                for prop in schema.properties:
                    type_refs += 1
                    ent_name = name.replace("List", "")
                    if state.type_registry and state.type_registry.resolve(ent_name, prop.property_name):
                        type_ok += 1
                    elif any(t.source_entity_name == ent_name for t in tables):
                        type_ok += 1

        spec = ExecutableAppSpec(
            run_id=bp.run_id,
            phase="phase3",
            status=PhaseStatus.COMPLETED,
            db_schema=state.db_schema or DBSchemaContract(),
            api_contract=state.api_contract or APIContract(),
            ui_schema=state.ui_schema or UISchemaContract(),
            rbac_contract=state.rbac_contract or RBACContract(),
            workflow_contract=state.workflow_contract or WorkflowContract(),
            event_contract=state.event_contract or EventContract(),
            runtime_metadata=state.runtime_metadata
            or RuntimeMetadata(app_id=bp.run_id, app_name="App"),
            cross_contract_dependency_graph=state.cross_contract_graph,
            contract_completeness=len(covered) / entity_count,
            type_consistency=(type_ok / type_refs) if type_refs else 1.0,
        )
        state.app_spec = spec
        return spec
