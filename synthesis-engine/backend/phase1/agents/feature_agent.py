"""Feature extraction agent."""

from __future__ import annotations

from core.contracts.phase1_contracts import FeatureAgentOutput

from phase1.agents.base_agent import BaseSemanticAgent
from phase1.extraction.heuristic_extractor import extract_entities, extract_features
from phase1.state import Phase1ExecutionState


class FeatureAgent(BaseSemanticAgent):
    agent_name = "feature_agent"
    prompt_id = "phase1.agents.feature_extract"
    output_model = FeatureAgentOutput

    def build_heuristic_payload(self, state: Phase1ExecutionState) -> dict:
        entities = (
            state.entity_output.entities
            if state.entity_output
            else extract_entities(state.canonical_text())
        )
        features = extract_features(state.canonical_text(), entities)
        return FeatureAgentOutput(
            run_id=state.user_prompt.run_id,
            phase="phase1",
            agent_name=self.agent_name,
            features=features,
            confidence=0.8,
        ).model_dump(mode="json")

    def apply_to_state(self, state: Phase1ExecutionState, output: FeatureAgentOutput) -> None:
        state.feature_output = output
