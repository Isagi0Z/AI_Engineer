"""Integration: Phase 1 → Phase 2 architectural synthesis."""

from __future__ import annotations

import asyncio

import pytest

from core.contracts.base import UserPrompt
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from orchestration.context import OrchestrationContext
from orchestration.engine import SynthesisEngine
from orchestration.validator_router import ValidatorRouter
from phase1.bootstrap import register_phase1
from phase2.bootstrap import register_phase2


@pytest.fixture
def engine() -> SynthesisEngine:
    eng = SynthesisEngine()
    register_phase1(eng.registry)
    register_phase2(eng.registry)
    return eng


def test_phase2_blueprint_from_semantic_ir(engine: SynthesisEngine) -> None:
    async def _run():
        prompt = UserPrompt(
            raw_text=(
                "Build a CRM with customers, contacts, and orders. "
                "Admin and sales roles. Order workflow from draft to completed."
            ),
        )
        ctx = OrchestrationContext(run_id=prompt.run_id, user_prompt=prompt)
        ir = await engine.registry.get_phase("phase1").execute(prompt, ctx)
        ctx.set_phase_output("phase1", ir)

        bp = await engine.registry.get_phase("phase2").execute(ir, ctx)
        assert isinstance(bp, ExecutableSystemBlueprint)
        assert len(bp.services) >= 1
        assert len(bp.api_topology.groups) >= 1
        assert bp.rbac_architecture.default_role

        report = await ValidatorRouter(engine.registry).validate(bp, "phase2", ctx)
        assert report.is_passing, report.violations
        return bp

    asyncio.run(_run())
