"""
phase2.validators.api_validator
===============================
APIValidator — API topology coverage and route uniqueness.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from core.contracts.enums import ValidationSeverity, ValidatorType
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from core.contracts.validation_contracts import ValidationReport, ValidationViolation, ValidatorRunRecord
from orchestration.interfaces import IValidator


class APIValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase2.api_validator"

    @property
    def phase_id(self) -> str:
        return "phase2"

    @property
    def category(self) -> str:
        return "structural"

    async def validate(self, contract: ExecutableSystemBlueprint, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []
        paths: set[str] = set()

        for grp in contract.api_topology.groups:
            for ep in grp.endpoints:
                key = f"{ep.method}:{ep.path}"
                if key in paths:
                    violations.append(
                        ValidationViolation(
                            violation_id=str(uuid4()),
                            validator_type=ValidatorType.STRUCTURAL,
                            severity=ValidationSeverity.ERROR,
                            message=f"Duplicate API route {key}",
                            affected_node_ids=[ep.node_id],
                            is_blocking=True,
                            rule_id="P2-API-001",
                        )
                    )
                paths.add(key)

        for ent in contract.get_all_entities():
            if ent.expose_via_api and not any(
                g.entity_context == ent.name for g in contract.api_topology.groups
            ):
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.STRUCTURAL,
                        severity=ValidationSeverity.WARNING,
                        message=f"Entity '{ent.name}' has no API group",
                        affected_node_ids=[ent.node_id],
                        is_blocking=False,
                        rule_id="P2-API-002",
                        suggested_fix="Run api_topology synthesis pass",
                    )
                )

        errors = sum(1 for v in violations if v.is_blocking)
        return ValidationReport(
            phase="phase2",
            contract_id=contract.contract_id,
            run_id=contract.run_id,
            violations=violations,
            is_passing=errors == 0,
            total_errors=errors,
            repair_required=errors > 0,
        )
