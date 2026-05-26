"""
phase4.validators.ui_schema_validator
=======================================
Validate UI component bindings against AppSpec contracts.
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


class UISchemaRuntimeValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase4.ui_schema"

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

        api_result = RouteCompiler().validate_contract(app_spec)
        entities = {t.source_entity_name for t in app_spec.db_schema.tables}

        for comp in app_spec.ui_schema.components:
            if comp.entity_context and comp.entity_context not in entities:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.RUNTIME,
                        severity=ValidationSeverity.ERROR,
                        message=(
                            f"UI component '{comp.component_name}' references "
                            f"unknown entity '{comp.entity_context}'"
                        ),
                        is_blocking=True,
                        rule_id="RT-UI-001",
                    )
                )

        bindings = (app_spec.ui_schema.global_layout or {}).get("bindings", {})
        for comp_name, entity in bindings.items():
            if entity and entity not in entities:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.RUNTIME,
                        severity=ValidationSeverity.ERROR,
                        message=f"Binding '{comp_name}' → '{entity}' has no DB entity",
                        is_blocking=True,
                        rule_id="RT-UI-002",
                    )
                )

        for issue in api_result.issues:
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
