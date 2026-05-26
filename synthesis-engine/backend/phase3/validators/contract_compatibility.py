"""
phase3.validators.contract_compatibility
========================================
Contract compatibility — binding and cross-reference integrity.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from core.contracts.enums import ValidationSeverity, ValidatorType
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.validation_contracts import ValidationReport, ValidationViolation
from orchestration.interfaces import IValidator


class ContractCompatibilityValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase3.contract_compatibility"

    @property
    def phase_id(self) -> str:
        return "phase3"

    @property
    def category(self) -> str:
        return "contract"

    async def validate(self, contract: ExecutableAppSpec, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []

        bindings = (contract.ui_schema.global_layout or {}).get("bindings", {})
        for comp_name, entity in bindings.items():
            if not contract.get_table_by_entity(entity):
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.CONTRACT,
                        severity=ValidationSeverity.ERROR,
                        message=f"UI binding '{comp_name}' → '{entity}' has no DB table",
                        is_blocking=True,
                        rule_id="P3-BIND-001",
                    )
                )

        for ep in contract.api_contract.endpoints:
            if ep.response_schema_ref and ep.response_schema_ref not in contract.api_contract.schema_components:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.CONTRACT,
                        severity=ValidationSeverity.ERROR,
                        message=f"Endpoint references unknown schema '{ep.response_schema_ref}'",
                        affected_node_ids=[ep.node_id],
                        is_blocking=True,
                        rule_id="P3-API-SCHEMA-001",
                    )
                )

        if not contract.runtime_metadata.registrations:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.RUNTIME,
                    severity=ValidationSeverity.ERROR,
                    message="Runtime metadata has no registrations",
                    is_blocking=True,
                    rule_id="P3-RT-001",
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
