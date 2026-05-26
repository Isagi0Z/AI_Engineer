"""Integration: demo scenarios load and run through synthesis pipeline."""

from __future__ import annotations

import asyncio

import pytest

from demos.scenarios import get_scenario, list_scenario_ids, load_scenarios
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


def test_all_demo_scenarios_defined() -> None:
    ids = list_scenario_ids()
    assert ids == ["crm", "lms", "inventory", "vague", "conflicting"]
    assert len(load_scenarios()) == 5


@pytest.mark.parametrize("scenario_id", list_scenario_ids())
def test_demo_scenario_full_pipeline(engine: SynthesisEngine, scenario_id: str) -> None:
    async def _run():
        scenario = get_scenario(scenario_id)
        prompt = scenario.user_prompt()
        ctx = OrchestrationContext(run_id=prompt.run_id, user_prompt=prompt)
        router = ValidatorRouter(engine.registry)

        contract = prompt
        for phase_id in ("phase1", "phase2", "phase3", "phase4"):
            contract = await engine.registry.get_phase(phase_id).execute(contract, ctx)
            ctx.set_phase_output(phase_id, contract)
            report = await router.validate(contract, phase_id, ctx)
            assert report is not None
        return ctx

    ctx = asyncio.run(_run())
    ir = ctx.get_phase_output("phase1")
    assert len(ir.entities) >= 1
    rg = ctx.get_phase_output("phase4")
    assert len(rg.nodes) >= 1


def test_crm_extracts_core_entities(engine: SynthesisEngine) -> None:
    async def _run():
        scenario = get_scenario("crm")
        ctx = OrchestrationContext(
            run_id=scenario.user_prompt().run_id,
            user_prompt=scenario.user_prompt(),
        )
        ir = await engine.registry.get_phase("phase1").execute(scenario.user_prompt(), ctx)
        names = {e.name for e in ir.entities}
        assert "Customer" in names
        assert "Contact" in names
        return ir

    ir = asyncio.run(_run())
    assert len(ir.workflows) >= 1
    assert any(r.name == "admin" for r in ir.roles)


def test_conflicting_scenario_may_have_violations(engine: SynthesisEngine) -> None:
    """Conflicting prompt is designed to stress validators; pipeline should still complete."""
    async def _run():
        scenario = get_scenario("conflicting")
        ctx = OrchestrationContext(
            run_id=scenario.user_prompt().run_id,
            user_prompt=scenario.user_prompt(),
        )
        router = ValidatorRouter(engine.registry)
        contract = scenario.user_prompt()
        violations_total = 0
        for phase_id in ("phase1", "phase2", "phase3", "phase4"):
            contract = await engine.registry.get_phase(phase_id).execute(contract, ctx)
            ctx.set_phase_output(phase_id, contract)
            report = await router.validate(contract, phase_id, ctx)
            violations_total += len(report.violations)
        return violations_total

    total = asyncio.run(_run())
    assert total >= 0
