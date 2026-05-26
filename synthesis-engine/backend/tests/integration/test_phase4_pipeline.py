"""Integration: Phase 1 → 2 → 3 → 4 full synthesis and runtime."""

from __future__ import annotations

import asyncio

import pytest

from core.contracts.base import UserPrompt
from core.contracts.phase4_contracts import RuntimeGraph
from orchestration.context import OrchestrationContext
from orchestration.engine import SynthesisEngine
from orchestration.validator_router import ValidatorRouter
from phase1.bootstrap import register_phase1
from phase2.bootstrap import register_phase2
from phase3.bootstrap import register_phase3
from phase4.bootstrap import register_phase4


@pytest.fixture
def engine() -> SynthesisEngine:
    eng = SynthesisEngine()
    register_phase1(eng.registry)
    register_phase2(eng.registry)
    register_phase3(eng.registry)
    register_phase4(eng.registry)
    return eng


def test_phase4_runtime_from_app_spec(engine: SynthesisEngine) -> None:
    async def _run():
        prompt = UserPrompt(
            raw_text=(
                "CRM with customers and orders. Admin role. "
                "Order workflow from draft to completed."
            ),
        )
        ctx = OrchestrationContext(run_id=prompt.run_id, user_prompt=prompt)
        ir = await engine.registry.get_phase("phase1").execute(prompt, ctx)
        ctx.set_phase_output("phase1", ir)
        bp = await engine.registry.get_phase("phase2").execute(ir, ctx)
        ctx.set_phase_output("phase2", bp)
        spec = await engine.registry.get_phase("phase3").execute(bp, ctx)
        ctx.set_phase_output("phase3", spec)

        graph = await engine.registry.get_phase("phase4").execute(spec, ctx)
        assert isinstance(graph, RuntimeGraph)
        assert len(graph.nodes) >= 1
        assert graph.overall_status.value in ("running", "ready")

        report = await ValidatorRouter(engine.registry).validate(graph, "phase4", ctx)
        assert report.is_passing, [v.message for v in report.violations]

        api_rt = None
        for reg in spec.runtime_metadata.registrations:
            if reg.component_type == "api":
                api_rt = reg
        assert api_rt is not None
        return graph

    asyncio.run(_run())
