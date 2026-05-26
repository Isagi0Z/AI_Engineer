"""
phase4.validators.api_contract_validator
========================================
Validate APIContract bindings: entities, schemas, RBAC.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from core.contracts.enums import ValidationSeverity, ValidatorType
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.phase4_contracts import RuntimeGraph
from core.contracts.validation_contracts import ValidationReport, ValidationViolation
from orchestration.interfaces import IValidator

from runtime.api.route_compiler import RouteCompiler


class APIContractRuntimeValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase4.api_contract"

    @property
    def phase_id(self) -> str:
        return "phase4"

    @property
    def category(self) -> str:
        return "runtime"

    async def validate(self, contract: RuntimeGraph, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []
        app_spec = context.get_phase_output("phase3")
        if not isinstance(app_spec, ExecutableAppSpec):
            return _report(contract, violations)

        result = RouteCompiler().validate_contract(app_spec)
        for issue in result.issues:
            if not issue.blocking:
                continue
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.RUNTIME,
                    severity=ValidationSeverity.ERROR,
                    message=issue.message,
                    is_blocking=True,
                    rule_id=issue.code,
                )
            )

        return _report(contract, violations)


def _report(contract: RuntimeGraph, violations: list) -> ValidationReport:
    errors = sum(1 for v in violations if v.is_blocking)
    return ValidationReport(
        phase="phase4",
        contract_id=contract.contract_id,
        run_id=contract.run_id,
        violations=violations,
        is_passing=errors == 0,
        total_errors=errors,
        repair_required=errors > 0,
    )
