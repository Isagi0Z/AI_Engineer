#!/usr/bin/env python
"""
Run a synthesis demo scenario through phases 1–4.

Usage:
    python -m demos.run_demo crm
    python -m demos.run_demo --list
    python -m demos.run_demo conflicting --phases phase1,phase2,phase3
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import List

from orchestration.context import OrchestrationContext
from orchestration.engine import SynthesisEngine
from orchestration.validator_router import ValidatorRouter
from phase1.bootstrap import register_phase1
from phase2.bootstrap import register_phase2
from phase3.bootstrap import register_phase3
from phase4.bootstrap import register_phase4

from demos.scenarios import get_scenario, list_scenario_ids, load_scenarios


def _build_engine() -> SynthesisEngine:
    engine = SynthesisEngine()
    register_phase1(engine.registry)
    register_phase2(engine.registry)
    register_phase3(engine.registry)
    register_phase4(engine.registry)
    return engine


async def _run_scenario(scenario_id: str, phases: List[str]) -> dict:
    scenario = get_scenario(scenario_id)
    engine = _build_engine()
    prompt = scenario.user_prompt()
    ctx = OrchestrationContext(run_id=prompt.run_id, user_prompt=prompt)
    router = ValidatorRouter(engine.registry)

    report: dict = {
        "id": scenario.id,
        "title": scenario.title,
        "domain": scenario.domain,
        "phases": {},
        "validation": {},
        "expected": {
            "entities": scenario.expected_entities,
            "workflows": scenario.expected_workflows,
            "runtime_components": scenario.expected_runtime_components,
            "premium_gating": scenario.premium_gating,
        },
        "validation_risks": [
            {"rule_id": r.rule_id, "phase": r.phase, "risk": r.risk}
            for r in scenario.validation_risks
        ],
    }

    sequence = ["phase1", "phase2", "phase3", "phase4"]
    contract = prompt
    for phase_id in sequence:
        if phase_id not in phases:
            continue
        executor = engine.registry.get_phase(phase_id)
        if executor is None:
            raise RuntimeError(f"Phase {phase_id} not registered")
        contract = await executor.execute(contract, ctx)
        ctx.set_phase_output(phase_id, contract)
        val = await router.validate(contract, phase_id, ctx)
        report["phases"][phase_id] = {
            "contract_type": type(contract).__name__,
            "validation_passing": val.is_passing,
            "violations": len(val.violations),
            "repair_required": val.repair_required,
        }
        report["validation"][phase_id] = [
            {"rule_id": v.rule_id, "message": v.message, "blocking": v.is_blocking}
            for v in val.violations[:10]
        ]

    if "phase1" in phases and ctx.get_phase_output("phase1"):
        ir = ctx.get_phase_output("phase1")
        report["actual"] = {
            "entities": [e.name for e in ir.entities],
            "workflows": [w.name for w in ir.workflows],
            "roles": [r.name for r in ir.roles],
        }
    if "phase4" in phases and ctx.get_phase_output("phase4"):
        rg = ctx.get_phase_output("phase4")
        report["actual"]["runtime_nodes"] = [n.name for n in rg.nodes]
        report["actual"]["runtime_status"] = rg.overall_status.value

    return report


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run synthesis engine demo scenarios")
    parser.add_argument("scenario_id", nargs="?", help="Scenario id (crm, lms, inventory, vague, conflicting)")
    parser.add_argument("--list", action="store_true", help="List available scenarios")
    parser.add_argument(
        "--phases",
        default="phase1,phase2,phase3,phase4",
        help="Comma-separated phases to run",
    )
    parser.add_argument("--json", action="store_true", help="Print full JSON report")
    args = parser.parse_args(argv)

    if args.list:
        for s in load_scenarios():
            print(f"  {s.id:12}  {s.title}")
        return 0

    if not args.scenario_id:
        parser.print_help()
        return 1

    phases = [p.strip() for p in args.phases.split(",")]
    unknown = set(phases) - {"phase1", "phase2", "phase3", "phase4"}
    if unknown:
        print(f"Unknown phases: {unknown}", file=sys.stderr)
        return 1
    if args.scenario_id not in list_scenario_ids():
        print(f"Unknown scenario. Choose from: {', '.join(list_scenario_ids())}", file=sys.stderr)
        return 1

    report = asyncio.run(_run_scenario(args.scenario_id, phases))
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        print(f"\n=== {report['title']} ({report['id']}) ===\n")
        for phase_id, info in report["phases"].items():
            status = "PASS" if info["validation_passing"] else "FAIL"
            print(f"  {phase_id}: {status}  ({info['contract_type']}, {info['violations']} violations)")
        if "actual" in report:
            print(f"\n  Entities:   {report['actual'].get('entities', [])}")
            print(f"  Workflows:  {report['actual'].get('workflows', [])}")
            print(f"  Roles:      {report['actual'].get('roles', [])}")
            if "runtime_nodes" in report["actual"]:
                print(f"  Runtime:    {report['actual']['runtime_nodes']} [{report['actual'].get('runtime_status')}]")
        print(f"\n  Expected entities: {report['expected']['entities']}")
        print(f"  Documented risks:  {len(report['validation_risks'])} rule(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
