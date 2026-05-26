"""
phase1.validators.semantic_validator
====================================
SemanticValidator — cross-agent semantic consistency checks.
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


class SemanticValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase1.semantic_validator"

    @property
    def phase_id(self) -> str:
        return "phase1"

    @property
    def category(self) -> str:
        return "semantic"

    async def validate(self, contract: ValidatedSemanticIR, context: Any) -> ValidationReport:
        started = datetime.now(timezone.utc)
        violations: list[ValidationViolation] = []

        role_names = {r.name for r in contract.roles}
        for feat in contract.features:
            for req in feat.required_roles:
                if req not in role_names:
                    violations.append(
                        ValidationViolation(
                            violation_id=str(uuid4()),
                            validator_type=ValidatorType.RBAC,
                            severity=ValidationSeverity.ERROR,
                            message=f"Feature '{feat.name}' requires unknown role '{req}'",
                            affected_node_ids=[feat.node_id],
                            is_blocking=True,
                            rule_id="P1-SEM-RBAC-001",
                            suggested_fix=f"Add role '{req}' or remove from feature.required_roles",
                        )
                    )

        # Hallucinated relationship detection: workflow without entity anchor
        for wf in contract.workflows:
            if wf.entity_context and not contract.get_entity_by_name(wf.entity_context):
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.SEMANTIC,
                        severity=ValidationSeverity.ERROR,
                        message=f"Workflow '{wf.name}' hallucinated entity_context '{wf.entity_context}'",
                        affected_node_ids=[wf.node_id],
                        is_blocking=True,
                        rule_id="P1-SEM-HALL-001",
                    )
                )

        # Unresolved dependencies in graph
        known_ids = {e.node_id for e in contract.entities}
        known_ids |= {f.node_id for f in contract.features}
        known_ids |= {w.node_id for w in contract.workflows}
        for edge in contract.dependency_graph.edges:
            if edge.source_id not in known_ids or edge.target_id not in known_ids:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.DEPENDENCY,
                        severity=ValidationSeverity.WARNING,
                        message="Dependency edge references unknown node_id",
                        is_blocking=False,
                        rule_id="P1-DEP-002",
                    )
                )

        completed = datetime.now(timezone.utc)
        errors = sum(1 for v in violations if v.is_blocking and v.severity == ValidationSeverity.ERROR)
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
                    duration_ms=(completed - started).total_seconds() * 1000,
                )
            ],
            is_passing=errors == 0,
            total_errors=errors,
            repair_required=errors > 0,
        )
