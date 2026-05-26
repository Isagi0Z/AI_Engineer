"""Integration: demo_runner full orchestration trace."""

from __future__ import annotations

import asyncio

from orchestration.enums import RunState

from demos.demo_runner import DemoRunner
from demos.failure_injection import get_injection
from demos.scenarios import get_scenario


def test_demo_runner_crm_full_pipeline() -> None:
    async def _run():
        scenario = get_scenario("crm")
        result = await DemoRunner().run(scenario)
        assert result.run_state == RunState.SUCCEEDED
        assert len(result.phases) == 4
        assert all(p.passed for p in result.phases)
        assert result.context.get_phase_output("phase4") is not None
        return result

    result = asyncio.run(_run())
    assert result.total_ms > 0


def test_demo_runner_inject_triggers_repair() -> None:
    async def _run():
        scenario = get_scenario("crm")
        injection = get_injection("phase3:rbac")
        result = await DemoRunner().run(scenario, injection=injection)
        phase3 = next(p for p in result.phases if p.phase_id == "phase3")
        assert phase3.injected == "phase3:rbac"
        assert phase3.repair_cycles >= 1 or len(phase3.repairs) >= 1
        return result

    asyncio.run(_run())
