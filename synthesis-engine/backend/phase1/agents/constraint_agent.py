"""Constraint extraction agent."""

from __future__ import annotations

from core.contracts.phase1_contracts import ConstraintAgentOutput

from phase1.agents.base_agent import BaseSemanticAgent
from phase1.extraction.heuristic_extractor import extract_constraints, extract_entities
from phase1.state import Phase1ExecutionState


class ConstraintAgent(BaseSemanticAgent):
    agent_name = "constraint_agent"
    prompt_id = "phase1.agents.constraint_extract"
    output_model = ConstraintAgentOutput

    def build_heuristic_payload(self, state: Phase1ExecutionState) -> dict:
        entities = (
            state.entity_output.entities
            if state.entity_output
            else extract_entities(state.canonical_text())
        )
        constraints = extract_constraints(state.canonical_text(), entities)
        return ConstraintAgentOutput(
            run_id=state.user_prompt.run_id,
            phase="phase1",
            agent_name=self.agent_name,
            constraints=constraints,
            confidence=0.78,
        ).model_dump(mode="json")

    def apply_to_state(self, state: Phase1ExecutionState, output: ConstraintAgentOutput) -> None:
        state.constraint_output = output
