"""
orchestration.validator_router
================================
ValidatorRouter — routes contracts to the correct validators.

The ValidatorRouter is a pure dispatcher: given a PhaseContract and
a phase_id, it finds all registered validators, runs them in parallel,
merges their ValidationReports into one, and returns the merged report.

Separation of concerns:
    PhaseRegistry:    stores the validator implementations
    ValidatorRouter:  dispatches to them and merges their reports
    OrchestrationContext: receives the merged report event

This three-way split means:
- Adding a new validator doesn't touch the router
- Changing dispatch logic doesn't touch the registry
- The orchestrator engine only sees "pass/fail" from the router

Compiler analogy:
    ValidatorRouter ≈ the diagnostic engine in a compiler —
    it runs all registered analysis passes over the IR and
    merges their diagnostic outputs into a single report.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from core.contracts.base import PhaseContract
from core.contracts.validation_contracts import (
    ValidationReport,
    ValidationViolation,
    ValidatorRunRecord,
)
from core.contracts.enums import ValidationSeverity
from .enums import OrchestrationEvent, ValidatorCategory
from .interfaces import IValidator
from .registry import PhaseRegistry


class ValidatorRouter:
    """
    Dispatches validation requests to registered validators and merges results.

    Usage:
        router = ValidatorRouter(registry)
        report = await router.validate(contract, "phase1", context)

        if not report.is_passing:
            # hand report to RepairRouter
            ...
    """

    def __init__(self, registry: PhaseRegistry) -> None:
        self._registry = registry

    async def validate(
        self,
        contract: PhaseContract,
        phase_id: str,
        context: Any,
        categories: Optional[List[ValidatorCategory]] = None,
    ) -> ValidationReport:
        """
        Run all registered validators for a phase (or a specific category subset)
        and merge their reports into a single ValidationReport.

        Args:
            contract:   The PhaseContract to validate
            phase_id:   Which phase's validators to run
            context:    OrchestrationContext for event emission and config
            categories: If provided, only run validators of these categories

        Returns:
            Merged ValidationReport. is_passing=True only if zero blocking errors.
        """
        await context.emit(OrchestrationEvent.VALIDATION_STARTED, {
            "phase_id": phase_id,
            "contract_id": str(contract.contract_id),
        })

        # Resolve which validators to run
        if categories:
            validators: List[IValidator] = []
            for cat in categories:
                validators.extend(self._registry.get_validators(phase_id, cat.value))
        else:
            validators = self._registry.get_validators(phase_id)

        if not validators:
            # No validators registered — pass vacuously (with a warning)
            report = self._empty_passing_report(phase_id, contract)
            report.violations.append(ValidationViolation(
                violation_id=str(uuid4()),
                severity=ValidationSeverity.WARNING,
                message=f"No validators registered for phase '{phase_id}'. "
                        f"Validation passed vacuously.",
                is_blocking=False,
            ))
            return report

        # Run all validators concurrently
        tasks = [
            self._run_single_validator(v, contract, context)
            for v in validators
        ]
        individual_reports: List[ValidationReport] = await asyncio.gather(
            *tasks, return_exceptions=False
        )

        # Merge all reports into one
        merged = self._merge_reports(phase_id, contract, individual_reports)

        event = (
            OrchestrationEvent.VALIDATION_PASSED
            if merged.is_passing
            else OrchestrationEvent.VALIDATION_FAILED
        )
        await context.emit(event, {
            "phase_id":      phase_id,
            "contract_id":   str(contract.contract_id),
            "total_errors":  merged.total_errors,
            "total_warnings": merged.total_warnings,
            "is_passing":    merged.is_passing,
        })

        return merged

    async def validate_nodes(
        self,
        contract: PhaseContract,
        phase_id: str,
        node_ids: List[UUID],
        context: Any,
    ) -> ValidationReport:
        """
        Run validators but filter violations to only those affecting
        the specified node_ids. Used after selective repair to validate
        only the repaired nodes, not the entire contract.

        Compiler analogy: re-running type checking only on the
        functions affected by a repaired type definition.
        """
        full_report = await self.validate(contract, phase_id, context)

        # Filter to only violations affecting the specified nodes
        relevant_violations = [
            v for v in full_report.violations
            if any(nid in node_ids for nid in v.affected_node_ids)
            or not v.affected_node_ids    # unscoped violations always included
        ]

        filtered = full_report.model_copy(update={
            "violations":   relevant_violations,
            "total_errors": sum(1 for v in relevant_violations
                                if v.severity == ValidationSeverity.ERROR),
            "total_warnings": sum(1 for v in relevant_violations
                                  if v.severity == ValidationSeverity.WARNING),
        })
        filtered.is_passing = not filtered.has_blocking_errors()
        filtered.repair_required = not filtered.is_passing
        return filtered

    # ── Internal Helpers ──────────────────────────────────────────────────

    async def _run_single_validator(
        self,
        validator: IValidator,
        contract: PhaseContract,
        context: Any,
    ) -> ValidationReport:
        """Run one validator and handle errors without crashing the router."""
        start = datetime.now(timezone.utc)
        try:
            report = await validator.validate(contract, context)
            return report
        except Exception as exc:
            # Validator itself crashed — record as a blocking error
            error_report = self._empty_failing_report(
                contract.phase, contract,
                f"Validator '{validator.validator_id}' crashed: {exc}"
            )
            error_report.run_records.append(ValidatorRunRecord(
                validator_name=validator.validator_id,
                validator_type=validator.category,     # type: ignore
                completed_at=datetime.now(timezone.utc),
                violations_found=1,
                error=str(exc),
            ))
            return error_report

    def _merge_reports(
        self,
        phase_id: str,
        contract: PhaseContract,
        reports: List[ValidationReport],
    ) -> ValidationReport:
        """Merge multiple ValidationReports into one."""
        all_violations: List[ValidationViolation] = []
        all_run_records: List[ValidatorRunRecord] = []

        for report in reports:
            all_violations.extend(report.violations)
            all_run_records.extend(report.run_records)

        errors   = sum(1 for v in all_violations if v.severity == ValidationSeverity.ERROR)
        warnings = sum(1 for v in all_violations if v.severity == ValidationSeverity.WARNING)
        infos    = sum(1 for v in all_violations if v.severity == ValidationSeverity.INFO)
        blocking = [v for v in all_violations if v.is_blocking]

        # Build affected_node_summary for repair targeting
        node_summary: Dict[str, List[str]] = {}
        for v in all_violations:
            for nid in v.affected_node_ids:
                key = str(nid)
                if key not in node_summary:
                    node_summary[key] = []
                node_summary[key].append(v.violation_id)

        is_passing = len(blocking) == 0

        return ValidationReport(
            phase=phase_id,
            contract_id=contract.contract_id,
            run_id=contract.run_id,
            validated_at=datetime.now(timezone.utc),
            violations=all_violations,
            run_records=all_run_records,
            is_passing=is_passing,
            total_errors=errors,
            total_warnings=warnings,
            total_info=infos,
            nodes_validated=sum(r.nodes_checked for r in all_run_records),
            repair_required=not is_passing,
            affected_node_summary=node_summary,
        )

    @staticmethod
    def _empty_passing_report(phase_id: str, contract: PhaseContract) -> ValidationReport:
        return ValidationReport(
            phase=phase_id,
            contract_id=contract.contract_id,
            run_id=contract.run_id,
            is_passing=True,
            repair_required=False,
        )

    @staticmethod
    def _empty_failing_report(
        phase_id: str,
        contract: PhaseContract,
        error_msg: str,
    ) -> ValidationReport:
        v = ValidationViolation(
            violation_id=str(uuid4()),
            message=error_msg,
            is_blocking=True,
            severity=ValidationSeverity.ERROR,
        )
        return ValidationReport(
            phase=phase_id,
            contract_id=contract.contract_id,
            run_id=contract.run_id,
            violations=[v],
            is_passing=False,
            total_errors=1,
            repair_required=True,
        )
