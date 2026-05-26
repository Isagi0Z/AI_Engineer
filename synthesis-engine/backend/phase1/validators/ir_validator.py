"""
phase1.validators.ir_validator
================================
IRValidator — structural validation of ValidatedSemanticIR.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from core.contracts.enums import PhaseStatus, ValidationSeverity, ValidatorType
from core.contracts.phase1_contracts import ValidatedSemanticIR
from core.contracts.validation_contracts import (
    ValidationReport,
    ValidationViolation,
    ValidatorRunRecord,
)
from orchestration.interfaces import IValidator


class IRValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase1.ir_validator"

    @property
    def phase_id(self) -> str:
        return "phase1"

    @property
    def category(self) -> str:
        return "structural"

    async def validate(
        self,
        contract: ValidatedSemanticIR,
        context: Any,
    ) -> ValidationReport:
        started = datetime.now(timezone.utc)
        violations: list[ValidationViolation] = []

        if not contract.entities:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.STRUCTURAL,
                    severity=ValidationSeverity.ERROR,
                    message="Semantic IR must contain at least one entity",
                    is_blocking=True,
                    rule_id="P1-STRUCT-001",
                    suggested_fix="Run entity extraction or repair entity_agent subgraph",
                )
            )

        entity_names = {e.name for e in contract.entities}
        for ent in contract.entities:
            if not ent.fields:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.STRUCTURAL,
                        severity=ValidationSeverity.ERROR,
                        message=f"Entity '{ent.name}' has no fields",
                        affected_node_ids=[ent.node_id],
                        field_path=f"entities.{ent.name}.fields",
                        is_blocking=True,
                        rule_id="P1-STRUCT-002",
                    )
                )

        for feat in contract.features:
            for ctx in feat.entity_contexts:
                if ctx not in entity_names:
                    violations.append(
                        ValidationViolation(
                            violation_id=str(uuid4()),
                            validator_type=ValidatorType.STRUCTURAL,
                            severity=ValidationSeverity.ERROR,
                            message=f"Feature '{feat.name}' references unknown entity '{ctx}'",
                            affected_node_ids=[feat.node_id],
                            is_blocking=True,
                            rule_id="P1-STRUCT-003",
                            suggested_fix=f"Add entity '{ctx}' or update feature entity_contexts",
                        )
                    )

        for wf in contract.workflows:
            state_ids = {s.state_id for s in wf.states}
            if wf.initial_state not in state_ids:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.WORKFLOW,
                        severity=ValidationSeverity.ERROR,
                        message=f"Workflow '{wf.name}' initial_state not in states",
                        affected_node_ids=[wf.node_id],
                        is_blocking=True,
                        rule_id="P1-WF-001",
                    )
                )
            for t in wf.transitions:
                if t.from_state not in state_ids or t.to_state not in state_ids:
                    violations.append(
                        ValidationViolation(
                            violation_id=str(uuid4()),
                            validator_type=ValidatorType.WORKFLOW,
                            severity=ValidationSeverity.ERROR,
                            message=f"Workflow '{wf.name}' transition references unknown state",
                            affected_node_ids=[wf.node_id],
                            is_blocking=True,
                            rule_id="P1-WF-002",
                        )
                    )

        if contract.dependency_graph.edges and not contract.dependency_graph.topological_order:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.DEPENDENCY,
                    severity=ValidationSeverity.WARNING,
                    message="Dependency graph missing topological_order",
                    is_blocking=False,
                    rule_id="P1-DEP-001",
                )
            )

        completed = datetime.now(timezone.utc)
        errors = sum(1 for v in violations if v.severity == ValidationSeverity.ERROR and v.is_blocking)
        report = ValidationReport(
            phase="phase1",
            contract_id=contract.contract_id,
            run_id=contract.run_id,
            violations=violations,
            run_records=[
                ValidatorRunRecord(
                    validator_name=self.validator_id,
                    validator_type=ValidatorType.STRUCTURAL,
                    completed_at=completed,
                    violations_found=len(violations),
                    nodes_checked=len(contract.entities) + len(contract.features),
                    duration_ms=(completed - started).total_seconds() * 1000,
                )
            ],
            is_passing=errors == 0,
            total_errors=errors,
            total_warnings=sum(1 for v in violations if v.severity == ValidationSeverity.WARNING),
            repair_required=errors > 0,
        )
        for v in violations:
            for nid in v.affected_node_ids:
                report.affected_node_summary.setdefault(str(nid), []).append(v.violation_id)
        return report
