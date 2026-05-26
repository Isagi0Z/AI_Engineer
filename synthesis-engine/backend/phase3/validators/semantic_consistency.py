"""
phase3.validators.semantic_consistency
======================================
Cross-contract semantic consistency (API/DB/UI/RBAC/workflow).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from core.contracts.enums import ValidationSeverity, ValidatorType
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.validation_contracts import ValidationReport, ValidationViolation
from orchestration.interfaces import IValidator


class SemanticConsistencyValidator(IValidator):
    @property
    def validator_id(self) -> str:
        return "phase3.semantic_consistency"

    @property
    def phase_id(self) -> str:
        return "phase3"

    @property
    def category(self) -> str:
        return "semantic"

    async def validate(self, contract: ExecutableAppSpec, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []

        for ep in contract.api_contract.endpoints:
            if not ep.entity_context:
                continue
            table = contract.get_table_by_entity(ep.entity_context)
            if table is None:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.SEMANTIC,
                        severity=ValidationSeverity.ERROR,
                        message=f"API endpoint '{ep.endpoint_id}' has no DB table for entity '{ep.entity_context}'",
                        affected_node_ids=[ep.node_id],
                        is_blocking=True,
                        rule_id="P3-DB-API-001",
                        suggested_fix="Run db_schema synthesis for this entity",
                    )
                )
            elif ep.request_schema_ref:
                schema = contract.api_contract.schema_components.get(ep.request_schema_ref)
                if schema:
                    col_names = {c.column_name for c in table.columns}
                    for prop in schema.properties:
                        if prop.property_name not in col_names and prop.property_name not in (
                            "id",
                            "created_at",
                            "updated_at",
                        ):
                            violations.append(
                                ValidationViolation(
                                    violation_id=str(uuid4()),
                                    validator_type=ValidatorType.SEMANTIC,
                                    severity=ValidationSeverity.ERROR,
                                    message=(
                                        f"API property '{prop.property_name}' missing in table "
                                        f"'{table.table_name}'"
                                    ),
                                    affected_node_ids=[ep.node_id, table.node_id],
                                    field_path=f"properties.{prop.property_name}",
                                    is_blocking=True,
                                    rule_id="P3-DB-API-002",
                                )
                            )

        for comp in contract.ui_schema.components:
            if comp.entity_context and not contract.get_endpoints_for_entity(comp.entity_context):
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.SEMANTIC,
                        severity=ValidationSeverity.WARNING,
                        message=f"UI component '{comp.component_name}' has no API endpoints",
                        affected_node_ids=[comp.node_id],
                        is_blocking=False,
                        rule_id="P3-UI-API-001",
                    )
                )

        for ep in contract.api_contract.endpoints:
            if ep.auth_required and ep.required_permission_ids:
                known = {r.rule_id for r in contract.rbac_contract.policy_rules}
                for pid in ep.required_permission_ids:
                    if pid and pid not in known:
                        violations.append(
                            ValidationViolation(
                                violation_id=str(uuid4()),
                                validator_type=ValidatorType.RBAC,
                                severity=ValidationSeverity.ERROR,
                                message=f"Endpoint '{ep.path}' references unknown permission '{pid}'",
                                affected_node_ids=[ep.node_id],
                                is_blocking=True,
                                rule_id="P3-RBAC-API-001",
                            )
                        )

        for wf in contract.workflow_contract.workflows:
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
                        rule_id="P3-WF-001",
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
