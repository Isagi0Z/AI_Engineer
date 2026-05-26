"""
phase2.repair.replanner
=======================
ArchitecturalReplanner — selective blueprint subgraph repair.
"""

from __future__ import annotations

from typing import Any, List

from core.contracts.enums import RepairStrategy
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from core.contracts.repair_contracts import RepairInstruction, RepairResult
from orchestration.interfaces import IRepairAgent

from phase2.blueprint_builder import BlueprintBuilder
from phase2.decomposition.boundary_decomposer import SystemBoundaryDecomposer
from phase2.generators.api_topology import APITopologyConstructor
from phase2.generators.rbac_architect import RBACPolicyArchitect
from phase2.generators.runtime_planner import RuntimeCompositionPlanner
from phase2.generators.workflow_generator import WorkflowRuntimeMapper
from phase2.graph.consistency_graph import CrossSystemConsistencyGraphBuilder
from phase2.reasoning.architectural_reasoner import ArchitecturalReasoningEngine
from phase2.state import Phase2ExecutionState


_PASS_MAP = {
    "structural": ["decompose", "api_topology", "consistency"],
    "dependency": ["consistency", "decompose"],
    "rbac": ["rbac", "consistency"],
    "workflow": ["workflow_runtime", "runtime_plan", "consistency"],
    "runtime": ["runtime_plan", "consistency"],
    "semantic": ["decompose", "api_topology", "rbac"],
}


class ArchitecturalReplanner(IRepairAgent):
    def __init__(self) -> None:
        self._reasoner = ArchitecturalReasoningEngine()
        self._decomposer = SystemBoundaryDecomposer()
        self._api = APITopologyConstructor()
        self._rbac = RBACPolicyArchitect()
        self._workflow = WorkflowRuntimeMapper()
        self._runtime = RuntimeCompositionPlanner()
        self._consistency = CrossSystemConsistencyGraphBuilder()
        self._builder = BlueprintBuilder()

    @property
    def agent_id(self) -> str:
        return "phase2.architectural_replanner"

    @property
    def phase_id(self) -> str:
        return "phase2"

    @property
    def handles_categories(self) -> List[str]:
        return ["structural", "dependency", "rbac", "workflow", "runtime", "semantic"]

    async def _run_pass(self, state: Phase2ExecutionState, pass_name: str) -> None:
        if pass_name == "reason":
            await self._reasoner.reason(state)
        elif pass_name == "decompose":
            await self._decomposer.decompose(state)
        elif pass_name == "api_topology":
            await self._api.synthesize(state)
        elif pass_name == "rbac":
            await self._rbac.synthesize(state)
        elif pass_name == "workflow_runtime":
            await self._workflow.map_workflows(state)
        elif pass_name == "runtime_plan":
            await self._runtime.plan(state)
        elif pass_name == "consistency":
            await self._consistency.build(state)

    async def repair(
        self,
        instruction: RepairInstruction,
        contract: ExecutableSystemBlueprint,
        context: Any,
    ) -> RepairResult:
        if not isinstance(contract, ExecutableSystemBlueprint):
            return RepairResult(
                instruction_id=instruction.node_id,
                run_id=instruction.run_id,
                phase="phase2",
                is_successful=False,
                error="Expected ExecutableSystemBlueprint",
            )

        ir = context.get_phase_output("phase1")
        if ir is None:
            return RepairResult(
                instruction_id=instruction.node_id,
                run_id=instruction.run_id,
                phase="phase2",
                is_successful=False,
                error="Phase 1 ValidatedSemanticIR not found in context",
            )

        category = "structural"
        if instruction.targets:
            category = instruction.targets[0].repair_context.get("category", "structural")

        passes = _PASS_MAP.get(category, ["decompose", "api_topology", "rbac", "consistency"])

        state = Phase2ExecutionState(
            semantic_ir=ir,
            architecture_pattern=contract.architecture_pattern,
            decisions=list(contract.decisions),
            services=list(contract.services),
            api_topology=contract.api_topology,
            rbac_architecture=contract.rbac_architecture,
            workflow_architecture=contract.workflow_architecture,
            runtime_composition=contract.runtime_composition,
            consistency_graph=contract.consistency_graph,
        )

        for p in passes:
            await self._run_pass(state, p)

        new_bp = self._builder.build(state)
        new_bp.run_id = contract.run_id
        new_bp.contract_id = contract.contract_id

        return RepairResult(
            instruction_id=instruction.node_id,
            run_id=instruction.run_id,
            phase="phase2",
            is_successful=True,
            repaired_node_ids=instruction.target_node_ids(),
            preserved_node_ids=[],
            patched_values={"__full_blueprint__": new_bp.model_dump(mode="json")},
            strategy_used=RepairStrategy.REPHRASE,
        )
