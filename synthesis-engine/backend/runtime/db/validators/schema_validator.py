"""
runtime.db.validators.schema_validator
======================================
Table existence, column compatibility, FK integrity validation.
"""

from __future__ import annotations

from typing import Any, List, Optional
from uuid import uuid4

from core.contracts.enums import ValidationSeverity, ValidatorType
from core.contracts.phase3_contracts import DBSchemaContract, ExecutableAppSpec
from core.contracts.phase4_contracts import RuntimeGraph
from core.contracts.validation_contracts import ValidationReport, ValidationViolation
from orchestration.interfaces import IValidator

from phase4.runtimes.db_runtime import DBRuntime
from runtime.db.sqlite_runtime import SqliteRuntime


def validate_live_schema(
    contract: DBSchemaContract,
    *,
    database_id: Optional[str] = None,
) -> Any:
    rt = SqliteRuntime(database_id=database_id)
    rt.load(contract)
    if contract.migration_strategy != "none":
        rt.create_all_tables()
    return rt.validate_schema()


class SchemaRuntimeValidator(IValidator):
    """ValidatorRouter integration for live SQLite schema checks."""

    @property
    def validator_id(self) -> str:
        return "runtime.db_schema_live"

    @property
    def phase_id(self) -> str:
        return "phase4"

    @property
    def category(self) -> str:
        return "runtime"

    async def validate(self, contract: RuntimeGraph, context: Any) -> ValidationReport:
        violations: List[ValidationViolation] = []
        app_spec = context.get_phase_output("phase3")
        if not isinstance(app_spec, ExecutableAppSpec):
            return _empty(contract, violations)

        run_id = getattr(context, "run_id", None) or app_spec.run_id
        db = DBRuntime(database_id=str(run_id) if run_id else None)
        db.load(app_spec.db_schema)
        if app_spec.db_schema.migration_strategy != "none":
            db.create_all_tables()
        result = db.validate_schema()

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

        errors = len(violations)
        return ValidationReport(
            phase="phase4",
            contract_id=contract.contract_id,
            run_id=contract.run_id,
            violations=violations,
            is_passing=errors == 0,
            total_errors=errors,
            repair_required=errors > 0,
        )


def _empty(contract: RuntimeGraph, violations: list) -> ValidationReport:
    return ValidationReport(
        phase="phase4",
        contract_id=contract.contract_id,
        run_id=contract.run_id,
        violations=violations,
        is_passing=True,
        total_errors=0,
        repair_required=False,
    )
