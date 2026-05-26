"""
phase1.agents.base_agent
========================
BaseSemanticAgent — isolated agent with prompt composition + typed output.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Type, TypeVar

from pydantic import BaseModel

from core.contracts.phase1_contracts import AgentExtractionResult
from core.llm.gateway import LLMGateway
from prompts import PromptContextManager
from phase1.state import Phase1ExecutionState

T = TypeVar("T", bound=AgentExtractionResult)


class BaseSemanticAgent(ABC):
    """One semantic extraction pass — no cross-domain synthesis."""

    agent_name: str
    prompt_id: str
    output_model: Type[T]

    def __init__(self, gateway: LLMGateway) -> None:
        self._gateway = gateway

    @abstractmethod
    def build_heuristic_payload(self, state: Phase1ExecutionState) -> dict:
        """Deterministic JSON payload matching output_model."""
        ...

    @abstractmethod
    def apply_to_state(self, state: Phase1ExecutionState, output: T) -> None:
        ...

    def build_prompt_context(self, state: Phase1ExecutionState) -> PromptContextManager:
        ctx = PromptContextManager(run_id=state.user_prompt.run_id)
        ctx.put("canonicalized_prompt", state.canonical_text())
        if state.plan:
            ctx.put("planner_subtree", state.plan.model_dump(mode="json"))
        if state.ontology:
            ctx.put("ontology_snippets", state.ontology.entries)
        return ctx

    async def run(self, state: Phase1ExecutionState) -> T:
        prompt_ctx = self.build_prompt_context(state)
        payload = self.build_heuristic_payload(state)
        output = await self._gateway.invoke_structured(
            self.prompt_id,
            self.output_model,
            prompt_ctx,
            heuristic_payload=payload,
        )
        output.agent_name = self.agent_name
        output.run_id = state.user_prompt.run_id
        output.phase = "phase1"
        output.raw_output = output.model_dump_json()
        self.apply_to_state(state, output)
        return output
