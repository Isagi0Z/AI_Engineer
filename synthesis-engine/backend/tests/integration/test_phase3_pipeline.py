"""Integration: Phase 1 → 2 → 3 contract synthesis."""

from __future__ import annotations

import asyncio

import pytest

from core.contracts.base import UserPrompt
from core.contracts.phase3_contracts import ExecutableAppSpec
from orchestration.context import OrchestrationContext
from orchestration.engine import SynthesisEngine
from orchestration.validator_router import ValidatorRouter
from phase1.bootstrap import register_phase1
from phase2.bootstrap import register_phase2
from phase3.bootstrap import register_phase3


@pytest.fixture
def engine() -> SynthesisEngine:
    eng = SynthesisEngine()
    register_phase1(eng.registry)
    register_phase2(eng.registry)
    register_phase3(eng.registry)
    return eng


def test_phase3_app_spec_from_blueprint(engine: SynthesisEngine) -> None:
    async def _run():
        prompt = UserPrompt(
            raw_text=(
                "CRM with customers, contacts, orders. Admin and user roles. "
                "Order workflow from draft to completed."
            ),
        )
        ctx = OrchestrationContext(run_id=prompt.run_id, user_prompt=prompt)
        ir = await engine.registry.get_phase("phase1").execute(prompt, ctx)
        ctx.set_phase_output("phase1", ir)
        bp = await engine.registry.get_phase("phase2").execute(ir, ctx)
        ctx.set_phase_output("phase2", bp)
        spec = await engine.registry.get_phase("phase3").execute(bp, ctx)
        assert isinstance(spec, ExecutableAppSpec)
        assert len(spec.db_schema.tables) >= 1
        assert len(spec.api_contract.endpoints) >= 1
        assert len(spec.ui_schema.components) >= 1
        report = await ValidatorRouter(engine.registry).validate(spec, "phase3", ctx)
        assert report.is_passing, [v.message for v in report.violations]
        return spec

    asyncio.run(_run())
