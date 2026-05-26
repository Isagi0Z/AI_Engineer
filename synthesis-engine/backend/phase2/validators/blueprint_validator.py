"""
phase2.validators.blueprint_validator
=====================================
BlueprintValidator — structural completeness of ExecutableSystemBlueprint.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from core.contracts.enums import ValidationSeverity, ValidatorType
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from core.contracts.validation_contracts import (
    ValidationReport,
    ValidationViolation,
    ValidatorRunRecord,
)
from orchestration.interfaces import IValidator


class BlueprintValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase2.blueprint_validator"

    @property
    def phase_id(self) -> str:
        return "phase2"

    @property
    def category(self) -> str:
        return "structural"

    async def validate(
        self, contract: ExecutableSystemBlueprint, context: Any
    ) -> ValidationReport:
        started = datetime.now(timezone.utc)
        violations: list[ValidationViolation] = []

        if not contract.services:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.STRUCTURAL,
                    severity=ValidationSeverity.ERROR,
                    message="Blueprint must define at least one service",
                    is_blocking=True,
                    rule_id="P2-BP-001",
                )
            )

        assigned = {e for s in contract.services for e in s.entities}
        for ent in contract.get_all_entities():
            if ent.name not in assigned:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.STRUCTURAL,
                        severity=ValidationSeverity.ERROR,
                        message=f"Entity '{ent.name}' not assigned to any service",
                        affected_node_ids=[ent.node_id],
                        is_blocking=True,
                        rule_id="P2-BP-002",
                        suggested_fix=f"Add {ent.name} to a ServiceDefinition.entities list",
                    )
                )

        if not contract.runtime_composition.components:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.RUNTIME,
                    severity=ValidationSeverity.ERROR,
                    message="Runtime composition plan has no components",
                    is_blocking=True,
                    rule_id="P2-BP-003",
                )
            )

        completed = datetime.now(timezone.utc)
        errors = sum(1 for v in violations if v.is_blocking)
        return ValidationReport(
            phase="phase2",
            contract_id=contract.contract_id,
            run_id=contract.run_id,
            violations=violations,
            run_records=[
                ValidatorRunRecord(
                    validator_name=self.validator_id,
                    validator_type=ValidatorType.STRUCTURAL,
                    completed_at=completed,
                    violations_found=len(violations),
                )
            ],
            is_passing=errors == 0,
            total_errors=errors,
            repair_required=errors > 0,
        )
