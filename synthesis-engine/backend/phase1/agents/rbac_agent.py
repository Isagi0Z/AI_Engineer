"""RBAC extraction agent."""

from __future__ import annotations

from core.contracts.phase1_contracts import RBACAgentOutput

from phase1.agents.base_agent import BaseSemanticAgent
from phase1.extraction.heuristic_extractor import extract_roles
from phase1.state import Phase1ExecutionState


class RBACAgent(BaseSemanticAgent):
    agent_name = "rbac_agent"
    prompt_id = "phase1.agents.rbac_extract"
    output_model = RBACAgentOutput

    def build_heuristic_payload(self, state: Phase1ExecutionState) -> dict:
        roles = extract_roles(state.canonical_text())
        return RBACAgentOutput(
            run_id=state.user_prompt.run_id,
            phase="phase1",
            agent_name=self.agent_name,
            roles=roles,
            confidence=0.8,
        ).model_dump(mode="json")

    def apply_to_state(self, state: Phase1ExecutionState, output: RBACAgentOutput) -> None:
        state.rbac_output = output
