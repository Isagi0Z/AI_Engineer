"""
phase2.validators.rbac_validator
================================
RBACValidator — policy integrity for RBACArchitectureSpec.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from core.contracts.enums import ValidationSeverity, ValidatorType
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from core.contracts.validation_contracts import ValidationReport, ValidationViolation
from orchestration.interfaces import IValidator


class RBACValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase2.rbac_validator"

    @property
    def phase_id(self) -> str:
        return "phase2"

    @property
    def category(self) -> str:
        return "rbac"

    async def validate(self, contract: ExecutableSystemBlueprint, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []
        rbac = contract.rbac_architecture
        role_names = {r.name for r in rbac.roles}

        if not rbac.default_role:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.RBAC,
                    severity=ValidationSeverity.ERROR,
                    message="RBAC architecture missing default_role",
                    affected_node_ids=[rbac.node_id],
                    is_blocking=True,
                    rule_id="P2-RBAC-001",
                )
            )
        elif rbac.default_role not in role_names:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.RBAC,
                    severity=ValidationSeverity.ERROR,
                    message=f"default_role '{rbac.default_role}' not in roles",
                    is_blocking=True,
                    rule_id="P2-RBAC-002",
                )
            )

        for feat, roles in rbac.feature_guards.items():
            for r in roles:
                if r not in role_names:
                    violations.append(
                        ValidationViolation(
                            violation_id=str(uuid4()),
                            validator_type=ValidatorType.RBAC,
                            severity=ValidationSeverity.ERROR,
                            message=f"Feature '{feat}' references unknown role '{r}'",
                            is_blocking=True,
                            rule_id="P2-RBAC-003",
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
