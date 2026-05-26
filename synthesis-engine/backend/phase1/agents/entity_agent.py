"""Entity extraction agent."""

from __future__ import annotations

from core.contracts.phase1_contracts import EntityAgentOutput

from phase1.agents.base_agent import BaseSemanticAgent
from phase1.extraction.heuristic_extractor import extract_entities
from phase1.state import Phase1ExecutionState


class EntityAgent(BaseSemanticAgent):
    agent_name = "entity_agent"
    prompt_id = "phase1.agents.entity_extract"
    output_model = EntityAgentOutput

    def build_heuristic_payload(self, state: Phase1ExecutionState) -> dict:
        entities = extract_entities(state.canonical_text())
        return EntityAgentOutput(
            run_id=state.user_prompt.run_id,
            phase="phase1",
            agent_name=self.agent_name,
            entities=entities,
            relationships=[],
            confidence=0.85,
        ).model_dump(mode="json")

    def apply_to_state(self, state: Phase1ExecutionState, output: EntityAgentOutput) -> None:
        state.entity_output = output
