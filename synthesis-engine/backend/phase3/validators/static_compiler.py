"""
phase3.validators.static_compiler
=================================
Static validation — structural completeness of all sub-contracts.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from core.contracts.enums import ValidationSeverity, ValidatorType
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.validation_contracts import ValidationReport, ValidationViolation
from orchestration.interfaces import IValidator


class StaticCompilerValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase3.static_compiler"

    @property
    def phase_id(self) -> str:
        return "phase3"

    @property
    def category(self) -> str:
        return "structural"

    async def validate(self, contract: ExecutableAppSpec, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []

        if not contract.db_schema.tables:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.STRUCTURAL,
                    severity=ValidationSeverity.ERROR,
                    message="DB schema has no tables",
                    is_blocking=True,
                    rule_id="P3-STRUCT-001",
                )
            )
        if not contract.api_contract.endpoints:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.STRUCTURAL,
                    severity=ValidationSeverity.ERROR,
                    message="API contract has no endpoints",
                    is_blocking=True,
                    rule_id="P3-STRUCT-002",
                )
            )
        if not contract.ui_schema.components:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.STRUCTURAL,
                    severity=ValidationSeverity.WARNING,
                    message="UI schema has no components",
                    is_blocking=False,
                    rule_id="P3-STRUCT-003",
                )
            )

        errors = sum(1 for v in violations if v.is_blocking)
        return ValidationReport(
            phase="phase3",
            contract_id=contract.contract_id,
            run_id=contract.run_id,
            violations=violations,
            is_passing=errors == 0,
            total_errors=errors,
            repair_required=errors > 0,
        )
