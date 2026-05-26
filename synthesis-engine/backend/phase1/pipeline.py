"""
phase1.pipeline
===============
Phase1Pipeline — Semantic Understanding Engine (IPhaseExecutor).

Transforms UserPrompt → ValidatedSemanticIR via internal DAG execution.
Validation and repair are handled by the orchestration engine externally.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from core.contracts.base import PhaseContract, UserPrompt
from core.contracts.phase1_contracts import ValidatedSemanticIR
from core.dag.executor import DAGExecutor
from core.dag.graph import ExecutionGraph
from core.dag.node import DAGNode
from core.llm.gateway import LLMGateway
from orchestration.enums import ExecutionMode, OrchestrationEvent
from orchestration.interfaces import IPhaseExecutor
from prompts import create_default_registry

from phase1.agents.coordinator import AgentCoordinator
from phase1.classification.classifier import IntentDomainClassifier
from phase1.intake import PromptIntakeLayer
from phase1.ir.builder import IRBuilder
from phase1.ontology.retriever import OntologyRetriever
from phase1.planning.planner import HierarchicalPlanner
from phase1.preprocessing.canonicalizer import SemanticCanonicalizer
from phase1.preprocessing.preprocessor import CognitivePreprocessor
from phase1.state import Phase1ExecutionState


class Phase1Pipeline(IPhaseExecutor):
    """
    Phase 1 executor: full semantic understanding pipeline.

    Internal DAG:
        intake → canonicalize → classify → ontology → plan → agents → build_ir
    """

    def __init__(self, gateway: Optional[LLMGateway] = None) -> None:
        registry = create_default_registry()
        self._gateway = gateway or LLMGateway(registry, deterministic=True)
        self._intake = PromptIntakeLayer()
        self._preprocessor = CognitivePreprocessor(self._intake)
        self._canonicalizer = SemanticCanonicalizer()
        self._classifier = IntentDomainClassifier()
        self._ontology = OntologyRetriever()
        self._planner = HierarchicalPlanner()
        self._coordinator = AgentCoordinator(self._gateway)
        self._builder = IRBuilder()
        self._state: Optional[Phase1ExecutionState] = None

    @property
    def phase_id(self) -> str:
        return "phase1"

    @property
    def input_contract_type(self) -> type:
        return UserPrompt

    @property
    def output_contract_type(self) -> type:
        return ValidatedSemanticIR

    async def execute(
        self,
        input_contract: PhaseContract,
        context: Any,
    ) -> ValidatedSemanticIR:
        if not isinstance(input_contract, UserPrompt):
            raise TypeError(f"Phase1 expects UserPrompt, got {type(input_contract)}")

        await context.emit(OrchestrationEvent.PHASE_STARTED, {"phase_id": "phase1"})

        state = self._intake.ingest(input_contract)
        self._state = state
        graph = self._build_dag()
        self._graph = graph
        executors = self._build_executors(state, context, graph)

        async def emit(event, ctx, payload):
            await context.emit(event, payload)

        executor = DAGExecutor(graph, mode=ExecutionMode.SEQUENTIAL, event_emitter=emit)
        await executor.run(executors, context)

        ir = state.semantic_ir
        if ir is None:
            raise RuntimeError("Phase 1 DAG completed without producing ValidatedSemanticIR")

        ir.status = ir.status  # keep contract status
        context.set_phase_output("phase1", ir)
        context.record_llm_call(0)
        await context.emit(OrchestrationEvent.PHASE_COMPLETED, {
            "phase_id": "phase1",
            "entities": len(ir.entities),
            "features": len(ir.features),
        })
        return ir

    async def execute_partial(
        self,
        input_contract: PhaseContract,
        dirty_node_ids: List[UUID],
        context: Any,
    ) -> ValidatedSemanticIR:
        """Selective recompilation: re-run agents for dirty nodes only."""
        if not isinstance(input_contract, ValidatedSemanticIR):
            return await self.execute(input_contract, context)

        ir = input_contract
        agents: set[str] = set()
        for nid in dirty_node_ids:
            if any(e.node_id == nid for e in ir.entities):
                agents.add("entity_agent")
            if any(f.node_id == nid for f in ir.features):
                agents.add("feature_agent")
            if any(w.node_id == nid for w in ir.workflows):
                agents.add("workflow_agent")
            if any(r.node_id == nid for r in ir.roles):
                agents.add("rbac_agent")
            if any(c.node_id == nid for c in ir.constraints):
                agents.add("constraint_agent")

        state = Phase1ExecutionState(user_prompt=context.user_prompt)
        from phase1.extraction.heuristic_extractor import canonicalize_text

        state.canonical = canonicalize_text(context.user_prompt.raw_text)
        from core.contracts.phase1_contracts import (
            ConstraintAgentOutput,
            EntityAgentOutput,
            FeatureAgentOutput,
            RBACAgentOutput,
            WorkflowAgentOutput,
        )

        state.entity_output = EntityAgentOutput(
            run_id=ir.run_id, phase="phase1", entities=list(ir.entities)
        )
        state.feature_output = FeatureAgentOutput(
            run_id=ir.run_id, phase="phase1", features=list(ir.features)
        )
        state.workflow_output = WorkflowAgentOutput(
            run_id=ir.run_id,
            phase="phase1",
            workflows=list(ir.workflows),
            events=list(ir.events),
        )
        state.rbac_output = RBACAgentOutput(
            run_id=ir.run_id, phase="phase1", roles=list(ir.roles)
        )
        state.constraint_output = ConstraintAgentOutput(
            run_id=ir.run_id, phase="phase1", constraints=list(ir.constraints)
        )

        await self._coordinator.run_agents(state, sorted(agents) if agents else ["entity_agent"])
        new_ir = self._builder.build(state)
        new_ir.run_id = ir.run_id
        new_ir.contract_id = ir.contract_id
        new_ir.dirty_node_ids = []
        context.set_phase_output("phase1", new_ir)
        return new_ir

    def _build_dag(self) -> ExecutionGraph:
        graph = ExecutionGraph(phase="phase1")
        nodes = {
            "intake": DAGNode(name="intake", phase="phase1", node_type="control"),
            "canonicalize": DAGNode(name="canonicalize", phase="phase1", node_type="generator"),
            "classify": DAGNode(name="classify", phase="phase1", node_type="generator"),
            "ontology": DAGNode(name="ontology", phase="phase1", node_type="generator"),
            "plan": DAGNode(name="plan", phase="phase1", node_type="generator"),
            "agents": DAGNode(
                name="agents",
                phase="phase1",
                node_type="generator",
                is_parallel_safe=True,
            ),
            "build_ir": DAGNode(name="build_ir", phase="phase1", node_type="generator"),
        }
        for n in nodes.values():
            graph.add_node(n)

        graph.add_edge(nodes["intake"].node_id, nodes["canonicalize"].node_id)
        graph.add_edge(nodes["canonicalize"].node_id, nodes["classify"].node_id)
        graph.add_edge(nodes["classify"].node_id, nodes["ontology"].node_id)
        graph.add_edge(nodes["ontology"].node_id, nodes["plan"].node_id)
        graph.add_edge(nodes["plan"].node_id, nodes["agents"].node_id)
        graph.add_edge(nodes["agents"].node_id, nodes["build_ir"].node_id)
        return graph

    def _build_executors(
        self,
        state: Phase1ExecutionState,
        context: Any,
        graph: ExecutionGraph,
    ) -> Dict[UUID, Any]:
        node_map = {n.name: n for n in graph.nodes.values()}

        async def run_intake(ctx, _upstream):
            state.normalized = self._preprocessor.process(state).normalized
            return state

        async def run_canonicalize(ctx, _upstream):
            await self._canonicalizer.canonicalize(state)
            return state

        async def run_classify(ctx, _upstream):
            await self._classifier.classify(state)
            return state

        async def run_ontology(ctx, _upstream):
            await self._ontology.retrieve(state)
            return state

        async def run_plan(ctx, _upstream):
            await self._planner.plan(state)
            return state

        async def run_agents(ctx, _upstream):
            await self._coordinator.run_all(state)
            return state

        async def run_build_ir(ctx, _upstream):
            ir = self._builder.build(state)
            state.semantic_ir = ir
            return ir

        handlers = {
            "intake": run_intake,
            "canonicalize": run_canonicalize,
            "classify": run_classify,
            "ontology": run_ontology,
            "plan": run_plan,
            "agents": run_agents,
            "build_ir": run_build_ir,
        }
        return {node_map[name].node_id: handlers[name] for name in handlers}
