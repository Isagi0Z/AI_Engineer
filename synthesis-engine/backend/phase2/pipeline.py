"""
phase2.pipeline
===============
Phase2Pipeline — Architectural Synthesis Engine (IPhaseExecutor).

Transforms ValidatedSemanticIR → ExecutableSystemBlueprint via internal DAG.
"""

from __future__ import annotations

from typing import Any, Dict, List
from uuid import UUID

from core.contracts.base import PhaseContract
from core.contracts.phase1_contracts import ValidatedSemanticIR
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from core.dag.executor import DAGExecutor
from core.dag.graph import ExecutionGraph
from core.dag.node import DAGNode
from orchestration.enums import ExecutionMode, OrchestrationEvent
from orchestration.interfaces import IPhaseExecutor

from phase2.blueprint_builder import BlueprintBuilder
from phase2.decomposition.boundary_decomposer import SystemBoundaryDecomposer
from phase2.generators.api_topology import APITopologyConstructor
from phase2.generators.rbac_architect import RBACPolicyArchitect
from phase2.generators.runtime_planner import RuntimeCompositionPlanner
from phase2.generators.workflow_generator import WorkflowRuntimeMapper
from phase2.graph.consistency_graph import CrossSystemConsistencyGraphBuilder
from phase2.reasoning.architectural_reasoner import ArchitecturalReasoningEngine
from phase2.state import Phase2ExecutionState


class Phase2Pipeline(IPhaseExecutor):
    """
    Internal DAG:
        reason → decompose → api_topology → rbac → workflow_runtime
        → runtime_plan → consistency_graph → build_blueprint
    """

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
    def phase_id(self) -> str:
        return "phase2"

    @property
    def input_contract_type(self) -> type:
        return ValidatedSemanticIR

    @property
    def output_contract_type(self) -> type:
        return ExecutableSystemBlueprint

    async def execute(
        self,
        input_contract: PhaseContract,
        context: Any,
    ) -> ExecutableSystemBlueprint:
        if not isinstance(input_contract, ValidatedSemanticIR):
            raise TypeError(f"Phase2 expects ValidatedSemanticIR, got {type(input_contract)}")

        await context.emit(OrchestrationEvent.PHASE_STARTED, {"phase_id": "phase2"})

        state = Phase2ExecutionState(semantic_ir=input_contract)
        graph = self._build_dag()
        executors = self._build_executors(state, graph)

        async def emit(event, _ctx, payload):
            await context.emit(event, payload)

        executor = DAGExecutor(graph, mode=ExecutionMode.SEQUENTIAL, event_emitter=emit)
        await executor.run(executors, context)

        blueprint = state.blueprint
        if blueprint is None:
            raise RuntimeError("Phase 2 DAG completed without ExecutableSystemBlueprint")

        context.set_phase_output("phase2", blueprint)
        await context.emit(OrchestrationEvent.PHASE_COMPLETED, {
            "phase_id": "phase2",
            "services": len(blueprint.services),
            "api_groups": len(blueprint.api_topology.groups),
        })
        return blueprint

    async def execute_partial(
        self,
        input_contract: PhaseContract,
        dirty_node_ids: List[UUID],
        context: Any,
    ) -> ExecutableSystemBlueprint:
        if isinstance(input_contract, ExecutableSystemBlueprint):
            blueprint = input_contract
            ir = context.get_phase_output("phase1")
            if ir is None:
                raise RuntimeError("Phase 1 IR required for partial Phase 2 repair")
            state = Phase2ExecutionState(semantic_ir=ir, blueprint=blueprint)
            state.services = list(blueprint.services)
            state.api_topology = blueprint.api_topology
            state.rbac_architecture = blueprint.rbac_architecture
            state.workflow_architecture = blueprint.workflow_architecture
            state.runtime_composition = blueprint.runtime_composition
            state.architecture_pattern = blueprint.architecture_pattern

            # Map dirty nodes to repair passes
            if any(g.node_id in dirty_node_ids for g in blueprint.api_topology.groups):
                await self._api.synthesize(state)
            if blueprint.rbac_architecture.node_id in dirty_node_ids:
                await self._rbac.synthesize(state)
            await self._consistency.build(state)
            new_bp = self._builder.build(state)
            new_bp.run_id = blueprint.run_id
            new_bp.contract_id = blueprint.contract_id
            new_bp.dirty_node_ids = []
            context.set_phase_output("phase2", new_bp)
            return new_bp

        return await self.execute(input_contract, context)

    def _build_dag(self) -> ExecutionGraph:
        graph = ExecutionGraph(phase="phase2")
        names = [
            "reason",
            "decompose",
            "api_topology",
            "rbac",
            "workflow_runtime",
            "runtime_plan",
            "consistency_graph",
            "build_blueprint",
        ]
        nodes = {
            n: DAGNode(name=n, phase="phase2", node_type="generator")
            for n in names
        }
        for node in nodes.values():
            graph.add_node(node)
        ordered = list(nodes.values())
        for i in range(len(ordered) - 1):
            graph.add_edge(ordered[i].node_id, ordered[i + 1].node_id)
        return graph

    def _build_executors(
        self, state: Phase2ExecutionState, graph: ExecutionGraph
    ) -> Dict[UUID, Any]:
        node_map = {n.name: n for n in graph.nodes.values()}

        async def run_reason(_ctx, _up):
            await self._reasoner.reason(state)
            return state

        async def run_decompose(_ctx, _up):
            await self._decomposer.decompose(state)
            return state

        async def run_api(_ctx, _up):
            await self._api.synthesize(state)
            return state

        async def run_rbac(_ctx, _up):
            await self._rbac.synthesize(state)
            return state

        async def run_workflow(_ctx, _up):
            await self._workflow.map_workflows(state)
            return state

        async def run_runtime(_ctx, _up):
            await self._runtime.plan(state)
            return state

        async def run_consistency(_ctx, _up):
            await self._consistency.build(state)
            return state

        async def run_build(_ctx, _up):
            bp = self._builder.build(state)
            return bp

        handlers = {
            "reason": run_reason,
            "decompose": run_decompose,
            "api_topology": run_api,
            "rbac": run_rbac,
            "workflow_runtime": run_workflow,
            "runtime_plan": run_runtime,
            "consistency_graph": run_consistency,
            "build_blueprint": run_build,
        }
        return {node_map[name].node_id: handlers[name] for name in handlers}
