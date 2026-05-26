"""
phase2.decomposition.boundary_decomposer
======================================
Entity-to-service mapping (bounded context decomposition).
"""

from __future__ import annotations

from core.contracts.enums import ArchitecturePattern, GenerationMode
from core.contracts.phase2_contracts import ServiceDefinition

from phase2.state import Phase2ExecutionState


class SystemBoundaryDecomposer:
    """Maps Semantic IR entities/features/workflows → ServiceDefinition units."""

    async def decompose(self, state: Phase2ExecutionState) -> Phase2ExecutionState:
        ir = state.semantic_ir
        pattern = state.architecture_pattern
        services: list[ServiceDefinition] = []

        entity_names = [e.name for e in ir.entities]
        feature_names = [f.name for f in ir.features]
        workflow_names = [w.name for w in ir.workflows]

        if pattern == ArchitecturePattern.MICROSERVICE and len(ir.entities) > 1:
            for ent in ir.entities:
                ent_features = [f.name for f in ir.features if ent.name in f.entity_contexts]
                ent_workflows = [
                    w.name for w in ir.workflows if w.entity_context == ent.name
                ]
                services.append(
                    ServiceDefinition(
                        name=f"{ent.name.lower()}_service",
                        description=f"Bounded context for {ent.label}",
                        entities=[ent.name],
                        features=ent_features,
                        workflows=ent_workflows,
                        exposes_api=True,
                        has_own_db=True,
                        generation_mode=GenerationMode.INTERPRETED,
                    )
                )
        else:
            services.append(
                ServiceDefinition(
                    name="core_service",
                    description="Primary application bounded context",
                    entities=entity_names,
                    features=feature_names,
                    workflows=workflow_names,
                    exposes_api=True,
                    has_own_db=False,
                    generation_mode=GenerationMode.HYBRID,
                )
            )

        # Wire service-level dependency hints from IR graph
        for svc in services:
            for ent_name in svc.entities:
                ir_id = ir.get_entity_by_name(ent_name)
                if ir_id:
                    svc.dependency_graph.nodes[ent_name] = ir_id.node_id

        state.services = services
        return state
