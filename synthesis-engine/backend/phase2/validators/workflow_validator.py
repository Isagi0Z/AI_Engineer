"""
phase2.validators.workflow_validator
====================================
WorkflowValidator — FSM reachability at blueprint level.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from core.contracts.enums import ValidationSeverity, ValidatorType
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from core.contracts.validation_contracts import ValidationReport, ValidationViolation
from orchestration.interfaces import IValidator


class WorkflowValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase2.workflow_validator"

    @property
    def phase_id(self) -> str:
        return "phase2"

    @property
    def category(self) -> str:
        return "workflow"

    async def validate(self, contract: ExecutableSystemBlueprint, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []

        for wf in contract.workflow_architecture.workflows:
            state_ids = {s.state_id for s in wf.states}
            if wf.initial_state not in state_ids:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.WORKFLOW,
                        severity=ValidationSeverity.ERROR,
                        message=f"Workflow '{wf.name}' invalid initial_state",
                        affected_node_ids=[wf.node_id],
                        is_blocking=True,
                        rule_id="P2-WF-001",
                    )
                )
            for t in wf.transitions:
                if t.from_state not in state_ids or t.to_state not in state_ids:
                    violations.append(
                        ValidationViolation(
                            violation_id=str(uuid4()),
                            validator_type=ValidatorType.WORKFLOW,
                            severity=ValidationSeverity.ERROR,
                            message=f"Workflow '{wf.name}' has dangling transition",
                            affected_node_ids=[wf.node_id],
                            is_blocking=True,
                            rule_id="P2-WF-002",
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
