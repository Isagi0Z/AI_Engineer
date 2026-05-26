"""
phase2.blueprint_builder
========================
Assembles ExecutableSystemBlueprint from Phase2ExecutionState.
"""

from __future__ import annotations

from core.contracts.enums import Cardinality, PhaseStatus
from core.contracts.phase2_contracts import (
    APITopologySpec,
    DataRelationshipSpec,
    ExecutableSystemBlueprint,
    RBACArchitectureSpec,
    RuntimeCompositionPlan,
    WorkflowArchitectureSpec,
)
from core.contracts.primitives import RelationshipDefinition

from phase2.state import Phase2ExecutionState


class BlueprintBuilder:
    def build(self, state: Phase2ExecutionState) -> ExecutableSystemBlueprint:
        ir = state.semantic_ir
        relationships: list[RelationshipDefinition] = []

        for ent in ir.entities:
            for field in ent.fields:
                if field.references_entity:
                    relationships.append(
                        RelationshipDefinition(
                            source_entity=ent.name,
                            target_entity=field.references_entity,
                            cardinality=Cardinality.MANY_TO_ONE,
                            relationship_name=field.name,
                            is_required=field.constraints.required,
                        )
                    )

        data_spec = DataRelationshipSpec(
            entities=list(ir.entities),
            relationships=relationships,
            constraints=list(ir.constraints),
        )

        api_topology = state.api_topology or APITopologySpec()
        rbac = state.rbac_architecture or RBACArchitectureSpec()
        workflow_arch = state.workflow_architecture or WorkflowArchitectureSpec()
        runtime = state.runtime_composition or RuntimeCompositionPlan()

        entity_count = max(1, len(ir.entities))
        covered_entities = {
            g.entity_context
            for g in api_topology.groups
            if g.entity_context
        }

        blueprint = ExecutableSystemBlueprint(
            run_id=ir.run_id,
            phase="phase2",
            status=PhaseStatus.COMPLETED,
            architecture_pattern=state.architecture_pattern,
            domain=ir.domain,
            architecture_rationale=(
                state.decisions[0].rationale if state.decisions else None
            ),
            services=state.services,
            api_topology=api_topology,
            rbac_architecture=rbac,
            data_relationships=data_spec,
            workflow_architecture=workflow_arch,
            runtime_composition=runtime,
            consistency_graph=state.consistency_graph,
            consistency_constraints=state.consistency_constraints,
            decisions=state.decisions,
            decomposition_coverage=len({e for s in state.services for e in s.entities})
            / entity_count,
            rbac_coverage=len(rbac.feature_guards) / max(1, len(ir.features)),
            api_coverage=len(covered_entities) / entity_count,
        )
        state.blueprint = blueprint
        return blueprint
