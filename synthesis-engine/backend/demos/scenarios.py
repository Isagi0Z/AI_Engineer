"""
demos.scenarios
===============
Load and run synthesis engine demo scenarios.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from core.contracts.base import UserPrompt

_SCENARIOS_PATH = Path(__file__).parent / "scenarios.yaml"


@dataclass
class ValidationRisk:
    rule_id: str
    phase: str
    risk: str
    severity: str = "error"
    mitigation: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ValidationRisk":
        return cls(
            rule_id=data["rule_id"],
            phase=data["phase"],
            risk=data["risk"],
            severity=data.get("severity", "error"),
            mitigation=data.get("mitigation"),
        )


@dataclass
class DemoScenario:
    id: str
    title: str
    domain: str
    prompt: str
    orchestration: Dict[str, Any]
    expected: Dict[str, Any]
    validation_risks: List[ValidationRisk] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DemoScenario":
        return cls(
            id=data["id"],
            title=data["title"],
            domain=data.get("domain", ""),
            prompt=data["prompt"].strip(),
            orchestration=data.get("orchestration", {}),
            expected=data.get("expected", {}),
            validation_risks=[
                ValidationRisk.from_dict(v) for v in data.get("validation_risks", [])
            ],
        )

    def user_prompt(self, **kwargs: Any) -> UserPrompt:
        return UserPrompt(raw_text=self.prompt, **kwargs)

    @property
    def expected_entities(self) -> List[str]:
        return [e.get("name", e) if isinstance(e, dict) else str(e) for e in self.expected.get("entities", [])]

    @property
    def expected_workflows(self) -> List[str]:
        wfs = self.expected.get("workflows", [])
        return [w.get("name", w) if isinstance(w, dict) else str(w) for w in wfs]

    @property
    def expected_runtime_components(self) -> List[str]:
        comps = self.expected.get("runtime_components", [])
        return [
            c.get("name", c.get("component_type", "")) if isinstance(c, dict) else str(c)
            for c in comps
        ]

    @property
    def premium_gating(self) -> Dict[str, Any]:
        return self.orchestration.get("premium_gating", {})


def load_scenarios(path: Optional[Path] = None) -> List[DemoScenario]:
    path = path or _SCENARIOS_PATH
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return [DemoScenario.from_dict(s) for s in data.get("scenarios", [])]


def get_scenario(scenario_id: str, path: Optional[Path] = None) -> DemoScenario:
    for scenario in load_scenarios(path):
        if scenario.id == scenario_id:
            return scenario
    raise KeyError(f"Unknown scenario id: {scenario_id!r}")


def list_scenario_ids(path: Optional[Path] = None) -> List[str]:
    return [s.id for s in load_scenarios(path)]
