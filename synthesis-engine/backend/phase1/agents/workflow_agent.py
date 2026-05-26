"""Workflow extraction agent."""

from __future__ import annotations

from core.contracts.phase1_contracts import WorkflowAgentOutput

from phase1.agents.base_agent import BaseSemanticAgent
from phase1.extraction.heuristic_extractor import extract_entities, extract_workflows
from phase1.state import Phase1ExecutionState


class WorkflowAgent(BaseSemanticAgent):
    agent_name = "workflow_agent"
    prompt_id = "phase1.agents.workflow_extract"
    output_model = WorkflowAgentOutput

    def build_heuristic_payload(self, state: Phase1ExecutionState) -> dict:
        entities = (
            state.entity_output.entities
            if state.entity_output
            else extract_entities(state.canonical_text())
        )
        workflows = extract_workflows(state.canonical_text(), entities)
        return WorkflowAgentOutput(
            run_id=state.user_prompt.run_id,
            phase="phase1",
            agent_name=self.agent_name,
            workflows=workflows,
            events=[],
            confidence=0.75,
        ).model_dump(mode="json")

    def apply_to_state(self, state: Phase1ExecutionState, output: WorkflowAgentOutput) -> None:
        state.workflow_output = output
