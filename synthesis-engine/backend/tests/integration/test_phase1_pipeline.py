"""Integration test: Phase 1 semantic pipeline via SynthesisEngine."""

from __future__ import annotations

import asyncio

import pytest

from core.contracts.phase1_contracts import ValidatedSemanticIR
from orchestration.engine import SynthesisEngine
from orchestration.enums import PipelineMode
from phase1.bootstrap import register_phase1


@pytest.fixture
def engine() -> SynthesisEngine:
    eng = SynthesisEngine()
    register_phase1(eng.registry)
    return eng


def test_phase1_produces_validated_semantic_ir(engine: SynthesisEngine) -> None:
    async def _run():
        from core.contracts.base import UserPrompt
        from orchestration.context import OrchestrationContext

        prompt = UserPrompt(
            raw_text=(
                "Build a CRM for sales teams to manage customers, contacts, and leads "
                "with role-based access for admin and sales users. Orders follow a "
                "workflow from draft to completed."
            ),
        )
        ctx = OrchestrationContext(run_id=prompt.run_id, user_prompt=prompt)
        pipeline = engine.registry.get_phase("phase1")
        ir = await pipeline.execute(prompt, ctx)
        assert isinstance(ir, ValidatedSemanticIR)
        assert len(ir.entities) >= 1
        assert ir.domain_confidence > 0
        return ir

    ir = asyncio.run(_run())
    names = {e.name for e in ir.entities}
    assert "Customer" in names or "Contact" in names or "Record" in names


def test_phase1_only_mode(engine: SynthesisEngine) -> None:
    async def _run():
        from orchestration.context import OrchestrationContext
        from orchestration.enums import PipelineMode
        from core.contracts.base import UserPrompt

        prompt = UserPrompt(raw_text="Track tasks and projects for a small team with admin users.")
        ctx = OrchestrationContext(
            run_id=prompt.run_id,
            pipeline_mode=PipelineMode.FULL,
            user_prompt=prompt,
        )
        pipeline = engine.registry.get_phase("phase1")
        assert pipeline is not None
        ir = await pipeline.execute(prompt, ctx)
        assert isinstance(ir, ValidatedSemanticIR)
        assert len(ir.features) >= 1

    asyncio.run(_run())
