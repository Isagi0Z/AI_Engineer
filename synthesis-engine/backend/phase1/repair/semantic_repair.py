"""
phase1.repair.semantic_repair
=============================
SemanticRepairAgent — selective subgraph regeneration for Phase 1.
"""

from __future__ import annotations

from typing import Any, List
from uuid import UUID

from core.contracts.enums import RepairStrategy
from core.contracts.phase1_contracts import (
    ConstraintAgentOutput,
    EntityAgentOutput,
    FeatureAgentOutput,
    RBACAgentOutput,
    ValidatedSemanticIR,
    WorkflowAgentOutput,
)
from core.contracts.repair_contracts import RepairInstruction, RepairResult
from core.llm.gateway import LLMGateway
from orchestration.interfaces import IRepairAgent
from prompts import create_default_registry

from phase1.agents.coordinator import AgentCoordinator
from phase1.extraction.heuristic_extractor import canonicalize_text
from phase1.ir.builder import IRBuilder
from phase1.state import Phase1ExecutionState


def _agents_for_node(ir: ValidatedSemanticIR, node_id: UUID) -> List[str]:
    if any(e.node_id == node_id for e in ir.entities):
        return ["entity_agent"]
    if any(f.node_id == node_id for f in ir.features):
        return ["feature_agent"]
    if any(w.node_id == node_id for w in ir.workflows):
        return ["workflow_agent"]
    if any(r.node_id == node_id for r in ir.roles):
        return ["rbac_agent"]
    if any(c.node_id == node_id for c in ir.constraints):
        return ["constraint_agent"]
    return ["entity_agent"]


class SemanticRepairAgent(IRepairAgent):
    def __init__(self, gateway: LLMGateway | None = None) -> None:
        registry = create_default_registry()
        self._gateway = gateway or LLMGateway(registry, deterministic=True)
        self._coordinator = AgentCoordinator(self._gateway)
        self._builder = IRBuilder()

    @property
    def agent_id(self) -> str:
        return "phase1.semantic_repair"

    @property
    def phase_id(self) -> str:
        return "phase1"

    @property
    def handles_categories(self) -> List[str]:
        return ["structural", "semantic", "dependency", "rbac", "workflow"]

    async def repair(
        self,
        instruction: RepairInstruction,
        contract: ValidatedSemanticIR,
        context: Any,
    ) -> RepairResult:
        if not isinstance(contract, ValidatedSemanticIR):
            return RepairResult(
                instruction_id=instruction.node_id,
                run_id=instruction.run_id,
                phase="phase1",
                is_successful=False,
                error="Contract is not ValidatedSemanticIR",
            )

        target_ids = instruction.target_node_ids()
        agents: set[str] = set()
        for nid in target_ids:
            agents.update(_agents_for_node(contract, nid))

        raw = context.user_prompt.raw_text if context.user_prompt else ""
        state = Phase1ExecutionState(user_prompt=context.user_prompt)
        state.canonical = canonicalize_text(raw)

        # Seed state from existing IR (preserve non-target nodes)
        state.entity_output = EntityAgentOutput(
            run_id=contract.run_id, phase="phase1", entities=list(contract.entities)
        )
        state.feature_output = FeatureAgentOutput(
            run_id=contract.run_id, phase="phase1", features=list(contract.features)
        )
        state.workflow_output = WorkflowAgentOutput(
            run_id=contract.run_id,
            phase="phase1",
            workflows=list(contract.workflows),
            events=list(contract.events),
        )
        state.rbac_output = RBACAgentOutput(
            run_id=contract.run_id, phase="phase1", roles=list(contract.roles)
        )
        state.constraint_output = ConstraintAgentOutput(
            run_id=contract.run_id, phase="phase1", constraints=list(contract.constraints)
        )

        await self._coordinator.run_agents(state, sorted(agents))

        new_ir = self._builder.build(state)
        new_ir.run_id = contract.run_id
        new_ir.contract_id = contract.contract_id

        preserved = [
            nid
            for nid in (
                [e.node_id for e in contract.entities]
                + [f.node_id for f in contract.features]
                + [w.node_id for w in contract.workflows]
                + [r.node_id for r in contract.roles]
            )
            if nid not in target_ids
        ]

        return RepairResult(
            instruction_id=instruction.node_id,
            run_id=instruction.run_id,
            phase="phase1",
            is_successful=True,
            repaired_node_ids=target_ids,
            preserved_node_ids=preserved,
            patched_values={"__full_ir__": new_ir.model_dump(mode="json")},
            strategy_used=RepairStrategy.REPHRASE,
        )
