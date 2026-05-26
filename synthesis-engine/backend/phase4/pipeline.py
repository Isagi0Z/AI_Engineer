"""
phase4.pipeline
===============
Phase4Pipeline — Runtime Compilation & Execution Engine.
"""

from __future__ import annotations

from typing import Any, Dict, List
from uuid import UUID

from core.contracts.base import PhaseContract
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.phase4_contracts import RuntimeGraph
from core.dag.executor import DAGExecutor
from core.dag.graph import ExecutionGraph
from core.dag.node import DAGNode
from orchestration.enums import ExecutionMode, OrchestrationEvent
from orchestration.interfaces import IPhaseExecutor

from phase4.assembly.assembly_planner import DynamicRuntimeAssemblyPlanner
from phase4.compiler.runtime_compiler import RuntimeCompilationEngine
from phase4.graph.dependency_resolver import RuntimeDependencyResolver
from phase4.graph.execution_graph import UnifiedExecutionGraphBuilder
from phase4.runtime_graph_builder import RuntimeGraphBuilder
from phase4.runtime_loader import RuntimeLoader
from phase4.state import Phase4ExecutionState


class Phase4Pipeline(IPhaseExecutor):
    """
    Internal DAG:
        plan_assembly → compile_specs → build_graph → resolve_order
        → event_bus → db → rbac → api → workflow → ui
        → bind_runtimes → start_runtimes → finalize_graph
    """

    def __init__(self) -> None:
        self._planner = DynamicRuntimeAssemblyPlanner()
        self._compiler = RuntimeCompilationEngine()
        self._graph_builder = UnifiedExecutionGraphBuilder()
        self._resolver = RuntimeDependencyResolver()
        self._loader = RuntimeLoader()
        self._finalizer = RuntimeGraphBuilder()

    @property
    def phase_id(self) -> str:
        return "phase4"

    @property
    def input_contract_type(self) -> type:
        return ExecutableAppSpec

    @property
    def output_contract_type(self) -> type:
        return RuntimeGraph

    async def execute(
        self,
        input_contract: PhaseContract,
        context: Any,
    ) -> RuntimeGraph:
        if not isinstance(input_contract, ExecutableAppSpec):
            raise TypeError(f"Phase4 expects ExecutableAppSpec, got {type(input_contract)}")

        await context.emit(OrchestrationEvent.PHASE_STARTED, {"phase_id": "phase4"})

        state = Phase4ExecutionState(app_spec=input_contract)
        graph = self._build_dag()
        executors = self._build_executors(state, graph)

        async def emit(event, _ctx, payload):
            await context.emit(event, payload)

        await DAGExecutor(graph, mode=ExecutionMode.SEQUENTIAL, event_emitter=emit).run(
            executors, context
        )

        runtime_graph = state.runtime_graph
        if runtime_graph is None:
            raise RuntimeError("Phase 4 completed without RuntimeGraph")

        context.set_phase_output("phase4", runtime_graph)
        await context.emit(OrchestrationEvent.PHASE_COMPLETED, {
            "phase_id": "phase4",
            "nodes": len(runtime_graph.nodes),
            "healthy": runtime_graph.is_fully_healthy(),
        })
        return runtime_graph

    async def execute_partial(
        self,
        input_contract: PhaseContract,
        dirty_node_ids: List[UUID],
        context: Any,
    ) -> RuntimeGraph:
        from phase4.repair.hot_patcher import HotPatcher

        if isinstance(input_contract, RuntimeGraph):
            graph = input_contract
            app_spec = context.get_phase_output("phase3")
            if app_spec is None:
                raise RuntimeError("Phase 3 AppSpec required for partial reload")
            state = await HotPatcher().patch_from_graph(graph, app_spec, dirty_node_ids)
            new_graph = self._finalizer.build(state)
            new_graph.run_id = graph.run_id
            new_graph.contract_id = graph.contract_id
            context.set_phase_output("phase4", new_graph)
            return new_graph

        return await self.execute(input_contract, context)

    def _build_dag(self) -> ExecutionGraph:
        graph = ExecutionGraph(phase="phase4")
        names = [
            "plan_assembly",
            "compile_specs",
            "build_graph",
            "resolve_order",
            "load_event_bus",
            "load_db",
            "load_rbac",
            "load_api",
            "load_workflow",
            "load_ui",
            "bind_runtimes",
            "start_runtimes",
            "finalize_graph",
        ]
        nodes = {n: DAGNode(name=n, phase="phase4", node_type="runtime") for n in names}
        for node in nodes.values():
            graph.add_node(node)
        ordered = list(nodes.values())
        for i in range(len(ordered) - 1):
            graph.add_edge(ordered[i].node_id, ordered[i + 1].node_id)
        return graph

    def _build_executors(
        self, state: Phase4ExecutionState, graph: ExecutionGraph
    ) -> Dict[UUID, Any]:
        node_map = {n.name: n for n in graph.nodes.values()}

        async def plan(_c, _u):
            return await self._planner.plan(state)

        async def compile_specs(_c, _u):
            return await self._compiler.compile(state)

        async def build_graph(_c, _u):
            return await self._graph_builder.build(state)

        async def resolve_order(_c, _u):
            if not state.startup_order:
                regs = state.app_spec.runtime_metadata.registrations
                state.startup_order = self._resolver.resolve(regs)
            return state

        async def load_event_bus(_c, _u):
            return await self._loader.load_event_bus(state)

        async def load_db(_c, _u):
            return await self._loader.load_db(state)

        async def load_rbac(_c, _u):
            return await self._loader.load_rbac(state)

        async def load_api(_c, _u):
            return await self._loader.load_api(state)

        async def load_workflow(_c, _u):
            return await self._loader.load_workflow(state)

        async def load_ui(_c, _u):
            return await self._loader.load_ui(state)

        async def bind_runtimes(_c, _u):
            return await self._loader.bind_runtimes(state)

        async def start_runtimes(_c, _u):
            return await self._loader.start_runtimes(state)

        async def finalize_graph(_c, _u):
            return self._finalizer.build(state)

        handlers = {
            "plan_assembly": plan,
            "compile_specs": compile_specs,
            "build_graph": build_graph,
            "resolve_order": resolve_order,
            "load_event_bus": load_event_bus,
            "load_db": load_db,
            "load_rbac": load_rbac,
            "load_api": load_api,
            "load_workflow": load_workflow,
            "load_ui": load_ui,
            "bind_runtimes": bind_runtimes,
            "start_runtimes": start_runtimes,
            "finalize_graph": finalize_graph,
        }
        return {node_map[n].node_id: handlers[n] for n in handlers}
