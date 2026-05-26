"""
phase1.validators.assumption_engine
===================================
AssumptionEngine — validates explicit assumption records (validator pass).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from core.contracts.enums import ValidationSeverity, ValidatorType
from core.contracts.phase1_contracts import ValidatedSemanticIR
from core.contracts.validation_contracts import (
    ValidationReport,
    ValidationViolation,
    ValidatorRunRecord,
)
from orchestration.interfaces import IValidator


class AssumptionEngine(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase1.assumption_validator"

    @property
    def phase_id(self) -> str:
        return "phase1"

    @property
    def category(self) -> str:
        return "semantic"

    async def validate(self, contract: ValidatedSemanticIR, context: Any) -> ValidationReport:
        started = datetime.now(timezone.utc)
        violations: list[ValidationViolation] = []

        if contract.has_unresolved_ambiguities():
            for amb in contract.ambiguities:
                if amb.chosen_value is None and amb.requires_human:
                    violations.append(
                        ValidationViolation(
                            violation_id=str(uuid4()),
                            validator_type=ValidatorType.SEMANTIC,
                            severity=ValidationSeverity.ERROR,
                            message=f"Unresolved ambiguity: {amb.description}",
                            is_blocking=True,
                            rule_id="P1-AMB-001",
                        )
                    )

        for asm in contract.assumptions:
            if not asm.rationale:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.SEMANTIC,
                        severity=ValidationSeverity.WARNING,
                        message=f"Assumption '{asm.assumption_id}' missing rationale",
                        is_blocking=False,
                        rule_id="P1-ASM-001",
                    )
                )

        completed = datetime.now(timezone.utc)
        errors = sum(1 for v in violations if v.is_blocking)
        return ValidationReport(
            phase="phase1",
            contract_id=contract.contract_id,
            run_id=contract.run_id,
            violations=violations,
            run_records=[
                ValidatorRunRecord(
                    validator_name=self.validator_id,
                    validator_type=ValidatorType.SEMANTIC,
                    completed_at=completed,
                    violations_found=len(violations),
                )
            ],
            is_passing=errors == 0,
            total_errors=errors,
            repair_required=errors > 0,
        )
