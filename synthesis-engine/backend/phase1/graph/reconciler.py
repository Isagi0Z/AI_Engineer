"""
phase1.graph.reconciler
=======================
CrossAgentReconciler — merge agent outputs and resolve naming conflicts.
"""

from __future__ import annotations

from typing import Dict, List, Set, Tuple

from core.contracts.phase1_contracts import ReconciliationRecord
from core.contracts.primitives import EntityDefinition, FeatureDefinition
from phase1.state import Phase1ExecutionState


class CrossAgentReconciler:
    """
    Merge parallel agent outputs into a unified semantic view.

    Records conflicts for provenance — does not perform architectural synthesis.
    """

    def reconcile(self, state: Phase1ExecutionState) -> Tuple[Phase1ExecutionState, List[ReconciliationRecord]]:
        log: List[ReconciliationRecord] = []
        entity_names: Set[str] = set()
        if state.entity_output:
            entity_names = {e.name for e in state.entity_output.entities}

        # Align feature entity_contexts to known entities
        if state.feature_output:
            for feat in state.feature_output.features:
                valid = [c for c in feat.entity_contexts if c in entity_names]
                invalid = [c for c in feat.entity_contexts if c not in entity_names]
                if invalid and entity_names:
                    fallback = next(iter(entity_names))
                    log.append(
                        ReconciliationRecord(
                            run_id=state.user_prompt.run_id,
                            phase="phase1",
                            conflict_description=f"Feature '{feat.name}' referenced unknown entities",
                            agent_a="feature_agent",
                            agent_b="entity_agent",
                            candidate_a=str(invalid),
                            candidate_b=str(list(entity_names)),
                            chosen=fallback,
                            resolution_rationale=f"Mapped to primary entity '{fallback}'",
                        )
                    )
                    feat.entity_contexts = valid or [fallback]

        # Workflow entity_context must exist
        if state.workflow_output:
            for wf in state.workflow_output.workflows:
                if wf.entity_context and wf.entity_context not in entity_names and entity_names:
                    chosen = next(iter(entity_names))
                    log.append(
                        ReconciliationRecord(
                            run_id=state.user_prompt.run_id,
                            phase="phase1",
                            conflict_description=f"Workflow '{wf.name}' unknown entity_context",
                            agent_a="workflow_agent",
                            agent_b="entity_agent",
                            chosen=chosen,
                            resolution_rationale="Bound workflow to primary entity",
                        )
                    )
                    wf.entity_context = chosen

        return state, log
