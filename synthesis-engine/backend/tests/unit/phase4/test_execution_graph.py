"""Unit tests: runtime dependency resolution and execution graph."""

from __future__ import annotations

import asyncio

from core.contracts.phase3_contracts import RuntimeRegistration
from phase4.graph.dependency_resolver import RuntimeDependencyResolver
from phase4.graph.execution_graph import UnifiedExecutionGraphBuilder
from phase4.state import Phase4ExecutionState


def test_topological_startup_order() -> None:
    regs = [
        RuntimeRegistration(component_type="db", component_name="db", init_order=0),
        RuntimeRegistration(
            component_type="api",
            component_name="api",
            init_order=1,
            dependencies=["db"],
        ),
        RuntimeRegistration(
            component_type="ui",
            component_name="ui",
            init_order=2,
            dependencies=["api"],
        ),
    ]
    order = RuntimeDependencyResolver().resolve(regs)
    assert order.index("db") < order.index("api")
    assert order.index("api") < order.index("ui")


def test_unresolved_dependencies_detected() -> None:
    regs = [
        RuntimeRegistration(
            component_type="api",
            component_name="api",
            dependencies=["missing_db"],
        ),
    ]
    missing = RuntimeDependencyResolver().unresolved_dependencies(regs)
    assert "missing_db" in missing


def test_execution_graph_builds_edges() -> None:
    from core.contracts.base import UserPrompt
    from orchestration.context import OrchestrationContext
    from orchestration.engine import SynthesisEngine
    from phase1.bootstrap import register_phase1
    from phase2.bootstrap import register_phase2
    from phase3.bootstrap import register_phase3

    async def _run():
        eng = SynthesisEngine()
        register_phase1(eng.registry)
        register_phase2(eng.registry)
        register_phase3(eng.registry)
        prompt = UserPrompt(raw_text="CRM with customers.")
        ctx = OrchestrationContext(run_id=prompt.run_id, user_prompt=prompt)
        ir = await eng.registry.get_phase("phase1").execute(prompt, ctx)
        bp = await eng.registry.get_phase("phase2").execute(ir, ctx)
        spec = await eng.registry.get_phase("phase3").execute(bp, ctx)
        from phase4.assembly.assembly_planner import DynamicRuntimeAssemblyPlanner

        state = Phase4ExecutionState(app_spec=spec)
        await DynamicRuntimeAssemblyPlanner().plan(state)
        await UnifiedExecutionGraphBuilder().build(state)
        assert len(state.planned_nodes) >= 1
        return state

    state = asyncio.run(_run())
    assert state.execution_graph.nodes
