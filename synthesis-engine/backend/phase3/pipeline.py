"""
phase3.pipeline
===============
Phase3Pipeline — Contract Synthesis Engine (IPhaseExecutor).

Transforms ExecutableSystemBlueprint → ExecutableAppSpec via DAG.
"""

from __future__ import annotations

from typing import Any, Dict, List
from uuid import UUID

from core.contracts.base import PhaseContract
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.dag.executor import DAGExecutor
from core.dag.graph import ExecutionGraph
from core.dag.node import DAGNode
from orchestration.enums import ExecutionMode, OrchestrationEvent
from orchestration.interfaces import IPhaseExecutor

from phase3.appspec_builder import AppSpecBuilder
from phase3.generators.api_synthesizer import APIContractSynthesizer
from phase3.generators.db_synthesizer import DBSchemaSynthesizer
from phase3.generators.rbac_synthesizer import RBACContractSynthesizer
from phase3.generators.ui_synthesizer import UISchemaSynthesizer
from phase3.generators.workflow_synthesizer import WorkflowContractSynthesizer
from phase3.graph.contract_dependency_graph import ContractDependencyGraphBuilder
from phase3.metadata.runtime_metadata import RuntimeMetadataSynthesizer
from phase3.state import Phase3ExecutionState
from phase3.types.type_registry import TypeRegistry


class Phase3Pipeline(IPhaseExecutor):
    """
    Internal DAG:
        canonical_types → db_schema → api_contract → rbac_contract
        → workflow_contract → ui_schema → runtime_metadata
        → contract_graph → build_appspec
    """

    def __init__(self) -> None:
        self._db = DBSchemaSynthesizer()
        self._api = APIContractSynthesizer()
        self._ui = UISchemaSynthesizer()
        self._rbac = RBACContractSynthesizer()
        self._workflow = WorkflowContractSynthesizer()
        self._runtime = RuntimeMetadataSynthesizer()
        self._graph = ContractDependencyGraphBuilder()
        self._builder = AppSpecBuilder()

    @property
    def phase_id(self) -> str:
        return "phase3"

    @property
    def input_contract_type(self) -> type:
        return ExecutableSystemBlueprint

    @property
    def output_contract_type(self) -> type:
        return ExecutableAppSpec

    async def execute(
        self,
        input_contract: PhaseContract,
        context: Any,
    ) -> ExecutableAppSpec:
        if not isinstance(input_contract, ExecutableSystemBlueprint):
            raise TypeError(f"Phase3 expects ExecutableSystemBlueprint, got {type(input_contract)}")

        await context.emit(OrchestrationEvent.PHASE_STARTED, {"phase_id": "phase3"})

        state = Phase3ExecutionState(blueprint=input_contract)
        graph = self._build_dag()
        executors = self._build_executors(state, graph)

        async def emit(event, _ctx, payload):
            await context.emit(event, payload)

        await DAGExecutor(graph, mode=ExecutionMode.SEQUENTIAL, event_emitter=emit).run(
            executors, context
        )

        spec = state.app_spec
        if spec is None:
            raise RuntimeError("Phase 3 completed without ExecutableAppSpec")

        context.set_phase_output("phase3", spec)
        await context.emit(OrchestrationEvent.PHASE_COMPLETED, {
            "phase_id": "phase3",
            "tables": len(spec.db_schema.tables),
            "endpoints": len(spec.api_contract.endpoints),
        })
        return spec

    async def execute_partial(
        self,
        input_contract: PhaseContract,
        dirty_node_ids: List[UUID],
        context: Any,
    ) -> ExecutableAppSpec:
        if isinstance(input_contract, ExecutableAppSpec):
            spec = input_contract
            blueprint = context.get_phase_output("phase2")
            if blueprint is None:
                raise RuntimeError("Phase 2 blueprint required")
            state = Phase3ExecutionState(
                blueprint=blueprint,
                db_schema=spec.db_schema,
                api_contract=spec.api_contract,
                ui_schema=spec.ui_schema,
                rbac_contract=spec.rbac_contract,
                workflow_contract=spec.workflow_contract,
                event_contract=spec.event_contract,
                runtime_metadata=spec.runtime_metadata,
            )
            state.type_registry = TypeRegistry.from_entities(blueprint.data_relationships.entities)

            dirty_tables = {t.node_id for t in spec.db_schema.tables} & set(dirty_node_ids)
            dirty_api = {e.node_id for e in spec.api_contract.endpoints} & set(dirty_node_ids)
            dirty_ui = {c.node_id for c in spec.ui_schema.components} & set(dirty_node_ids)

            if dirty_tables:
                await self._db.synthesize(state)
            if dirty_api or dirty_tables:
                await self._api.synthesize(state)
            if dirty_ui or dirty_api:
                await self._ui.synthesize(state)
            await self._graph.build(state)
            new_spec = self._builder.build(state)
            new_spec.run_id = spec.run_id
            new_spec.contract_id = spec.contract_id
            new_spec.dirty_node_ids = []
            context.set_phase_output("phase3", new_spec)
            return new_spec

        return await self.execute(input_contract, context)

    def _build_dag(self) -> ExecutionGraph:
        graph = ExecutionGraph(phase="phase3")
        names = [
            "canonical_types",
            "db_schema",
            "api_contract",
            "rbac_contract",
            "workflow_contract",
            "ui_schema",
            "runtime_metadata",
            "contract_graph",
            "build_appspec",
        ]
        nodes = {n: DAGNode(name=n, phase="phase3", node_type="generator") for n in names}
        for node in nodes.values():
            graph.add_node(node)
        ordered = list(nodes.values())
        for i in range(len(ordered) - 1):
            graph.add_edge(ordered[i].node_id, ordered[i + 1].node_id)
        return graph

    def _build_executors(
        self, state: Phase3ExecutionState, graph: ExecutionGraph
    ) -> Dict[UUID, Any]:
        node_map = {n.name: n for n in graph.nodes.values()}

        async def run_types(_c, _u):
            state.type_registry = TypeRegistry.from_entities(
                state.blueprint.data_relationships.entities
            )
            return state

        async def run_db(_c, _u):
            await self._db.synthesize(state)
            return state

        async def run_api(_c, _u):
            await self._api.synthesize(state)
            return state

        async def run_rbac(_c, _u):
            await self._rbac.synthesize(state)
            return state

        async def run_wf(_c, _u):
            await self._workflow.synthesize(state)
            return state

        async def run_ui(_c, _u):
            await self._ui.synthesize(state)
            return state

        async def run_rt(_c, _u):
            await self._runtime.synthesize(state)
            return state

        async def run_graph(_c, _u):
            await self._graph.build(state)
            return state

        async def run_build(_c, _u):
            return self._builder.build(state)

        handlers = {
            "canonical_types": run_types,
            "db_schema": run_db,
            "api_contract": run_api,
            "rbac_contract": run_rbac,
            "workflow_contract": run_wf,
            "ui_schema": run_ui,
            "runtime_metadata": run_rt,
            "contract_graph": run_graph,
            "build_appspec": run_build,
        }
        return {node_map[n].node_id: handlers[n] for n in handlers}
