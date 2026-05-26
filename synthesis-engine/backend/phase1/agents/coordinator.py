"""
phase1.agents.coordinator
=========================
AgentCoordinator — parallel multi-agent extraction with isolated scopes.
"""

from __future__ import annotations

import asyncio
from typing import List, Optional

from core.llm.gateway import LLMGateway

from phase1.agents.constraint_agent import ConstraintAgent
from phase1.agents.entity_agent import EntityAgent
from phase1.agents.feature_agent import FeatureAgent
from phase1.agents.rbac_agent import RBACAgent
from phase1.agents.workflow_agent import WorkflowAgent
from phase1.state import Phase1ExecutionState

_AGENT_ORDER = ["entity_agent", "feature_agent", "workflow_agent", "rbac_agent", "constraint_agent"]


class AgentCoordinator:
    """
    Fan-out/fan-in coordinator.

    Entity agent runs first (others depend on entity names in heuristic mode).
    In LLM mode, agents can run fully parallel when dependency_slice is injected.
    """

    def __init__(self, gateway: LLMGateway) -> None:
        self._entity = EntityAgent(gateway)
        self._feature = FeatureAgent(gateway)
        self._workflow = WorkflowAgent(gateway)
        self._rbac = RBACAgent(gateway)
        self._constraint = ConstraintAgent(gateway)
        self._agents = {
            "entity_agent": self._entity,
            "feature_agent": self._feature,
            "workflow_agent": self._workflow,
            "rbac_agent": self._rbac,
            "constraint_agent": self._constraint,
        }

    async def run_all(self, state: Phase1ExecutionState) -> Phase1ExecutionState:
        await self._entity.run(state)
        await asyncio.gather(
            self._feature.run(state),
            self._workflow.run(state),
            self._rbac.run(state),
            self._constraint.run(state),
        )
        return state

    async def run_agents(
        self,
        state: Phase1ExecutionState,
        agent_names: Optional[List[str]] = None,
    ) -> Phase1ExecutionState:
        names = agent_names or list(self._agents.keys())
        if "entity_agent" in names:
            await self._entity.run(state)
            names = [n for n in names if n != "entity_agent"]
        if names:
            await asyncio.gather(*[self._agents[n].run(state) for n in names if n in self._agents])
        return state
