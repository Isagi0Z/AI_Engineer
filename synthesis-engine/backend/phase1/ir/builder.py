"""
phase1.ir.builder
=================
IRBuilder — synthesize ValidatedSemanticIR from agent outputs + graph.
"""

from __future__ import annotations

from typing import Dict, List

from core.contracts.enums import DomainType, PhaseStatus
from core.contracts.phase1_contracts import ValidatedSemanticIR
from core.contracts.primitives import AmbiguityRecord, AssumptionRecord

from phase1.graph.dependency_graph import SemanticDependencyGraphBuilder
from phase1.graph.reconciler import CrossAgentReconciler
from phase1.state import Phase1ExecutionState


class IRBuilder:
    def __init__(self) -> None:
        self._reconciler = CrossAgentReconciler()
        self._graph_builder = SemanticDependencyGraphBuilder()

    def build(self, state: Phase1ExecutionState) -> ValidatedSemanticIR:
        state, reconciliation_log = self._reconciler.reconcile(state)

        entities = state.entity_output.entities if state.entity_output else []
        features = state.feature_output.features if state.feature_output else []
        workflows = state.workflow_output.workflows if state.workflow_output else []
        roles = state.rbac_output.roles if state.rbac_output else []
        events = state.workflow_output.events if state.workflow_output else []
        constraints = state.constraint_output.constraints if state.constraint_output else []

        graph = self._graph_builder.build(entities, features, workflows, roles)

        domain = DomainType.CUSTOM
        domain_conf = 0.0
        rationale = None
        if state.classification:
            try:
                domain = DomainType(state.classification.primary_domain)
            except ValueError:
                domain = DomainType.CUSTOM
            domain_conf = state.classification.confidence
            rationale = state.classification.rationale

        assumptions: List[AssumptionRecord] = []
        if not workflows and any(w in state.canonical_text().lower() for w in ("approve", "status")):
            assumptions.append(
                AssumptionRecord(
                    assumption_id="assume_no_workflow",
                    field="workflows",
                    assumed_value=[],
                    confidence=0.6,
                    rationale="Workflow language detected but no FSM extracted",
                )
            )

        ambiguities: List[AmbiguityRecord] = []
        if state.canonical and state.canonical.ambiguity_flags:
            for i, flag in enumerate(state.canonical.ambiguity_flags):
                ambiguities.append(
                    AmbiguityRecord(
                        ambiguity_id=f"amb_{i}",
                        description=flag,
                        location="canonicalized_prompt",
                        requires_human=False,
                    )
                )

        agent_outputs: Dict[str, str] = {}
        for key, out in [
            ("entity_agent", state.entity_output),
            ("feature_agent", state.feature_output),
            ("workflow_agent", state.workflow_output),
            ("rbac_agent", state.rbac_output),
            ("constraint_agent", state.constraint_output),
        ]:
            if out is not None:
                agent_outputs[key] = out.model_dump_json()

        total_nodes = len(entities) + len(features) + len(workflows) + len(roles)
        coverage = min(1.0, total_nodes / max(1, 3 + len(state.canonical_text().split()) // 50))

        ir = ValidatedSemanticIR(
            run_id=state.user_prompt.run_id,
            phase="phase1",
            status=PhaseStatus.COMPLETED,
            domain=domain,
            domain_confidence=domain_conf,
            domain_rationale=rationale,
            entities=entities,
            features=features,
            workflows=workflows,
            roles=roles,
            events=events,
            constraints=constraints,
            dependency_graph=graph,
            assumptions=assumptions,
            ambiguities=ambiguities,
            reconciliation_log=reconciliation_log,
            agent_outputs=agent_outputs,
            extraction_coverage=coverage,
            semantic_confidence=min(domain_conf, 0.85) if entities else 0.3,
            unresolved_count=sum(1 for a in ambiguities if a.chosen_value is None),
        )
        state.semantic_ir = ir
        return ir
