"""
phase4.validators.runtime_validator
=====================================
Runtime validation — bindings, dependencies, components, event flows.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from core.contracts.enums import RuntimeStatus, ValidationSeverity, ValidatorType
from core.contracts.phase4_contracts import RuntimeGraph
from core.contracts.validation_contracts import ValidationReport, ValidationViolation
from orchestration.interfaces import IValidator

from phase4.graph.dependency_resolver import RuntimeDependencyResolver


class RuntimeBindingValidator(IValidator):
    """Detect invalid runtime bindings (UI ↔ entity ↔ API)."""

    @property
    def validator_id(self) -> str:
        return "phase4.runtime_binding"

    @property
    def phase_id(self) -> str:
        return "phase4"

    @property
    def category(self) -> str:
        return "runtime"

    async def validate(self, contract: RuntimeGraph, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []
        app_spec = context.get_phase_output("phase3")
        if app_spec is None:
            return _empty_report(contract, violations)

        bindings = (app_spec.ui_schema.global_layout or {}).get("bindings", {})
        for comp_name, entity in bindings.items():
            if not app_spec.get_table_by_entity(entity):
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.RUNTIME,
                        severity=ValidationSeverity.ERROR,
                        message=f"UI binding '{comp_name}' → '{entity}' has no DB table",
                        is_blocking=True,
                        rule_id="P4-BIND-001",
                    )
                )
            if not app_spec.get_endpoints_for_entity(entity):
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.RUNTIME,
                        severity=ValidationSeverity.WARNING,
                        message=f"Binding '{comp_name}' has no API endpoints for '{entity}'",
                        is_blocking=False,
                        rule_id="P4-BIND-002",
                    )
                )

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


class RuntimeDependencyValidator(IValidator):
    """Detect unresolved startup dependencies."""

    @property
    def validator_id(self) -> str:
        return "phase4.runtime_dependency"

    @property
    def phase_id(self) -> str:
        return "phase4"

    @property
    def category(self) -> str:
        return "dependency"

    async def validate(self, contract: RuntimeGraph, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []
        app_spec = context.get_phase_output("phase3")
        if app_spec is None:
            return _empty_report(contract, violations)

        missing = RuntimeDependencyResolver().unresolved_dependencies(
            app_spec.runtime_metadata.registrations
        )
        for dep in missing:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.DEPENDENCY,
                    severity=ValidationSeverity.ERROR,
                    message=f"Unresolved runtime dependency '{dep}'",
                    is_blocking=True,
                    rule_id="P4-DEP-001",
                )
            )

        node_names = {n.name for n in contract.nodes}
        for edge in contract.edges:
            src = contract.get_node_by_id(edge.source_node_id)
            tgt = contract.get_node_by_id(edge.target_node_id)
            if src and src.name not in node_names:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.DEPENDENCY,
                        severity=ValidationSeverity.ERROR,
                        message=f"Edge source '{src.name}' missing from runtime graph",
                        is_blocking=True,
                        rule_id="P4-DEP-002",
                    )
                )
            if tgt and tgt.name not in node_names:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.DEPENDENCY,
                        severity=ValidationSeverity.ERROR,
                        message=f"Edge target '{tgt.name}' missing from runtime graph",
                        is_blocking=True,
                        rule_id="P4-DEP-002",
                    )
                )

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


class RuntimeComponentValidator(IValidator):
    """Detect missing or failed runtime components."""

    @property
    def validator_id(self) -> str:
        return "phase4.runtime_component"

    @property
    def phase_id(self) -> str:
        return "phase4"

    @property
    def category(self) -> str:
        return "structural"

    async def validate(self, contract: RuntimeGraph, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []
        app_spec = context.get_phase_output("phase3")
        expected = set()
        if app_spec:
            expected = {r.component_name for r in app_spec.runtime_metadata.registrations}

        present = {n.name for n in contract.nodes}
        for name in expected - present:
            violations.append(
                ValidationViolation(
                    violation_id=str(uuid4()),
                    validator_type=ValidatorType.STRUCTURAL,
                    severity=ValidationSeverity.ERROR,
                    message=f"Missing runtime component '{name}'",
                    is_blocking=True,
                    rule_id="P4-RT-001",
                )
            )

        for node in contract.nodes:
            if node.status == RuntimeStatus.FAILED:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.RUNTIME,
                        severity=ValidationSeverity.ERROR,
                        message=f"Runtime node '{node.name}' failed: {node.last_error}",
                        affected_node_ids=[node.node_id],
                        is_blocking=True,
                        rule_id="P4-RT-002",
                    )
                )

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


class WorkflowFlowValidator(IValidator):
    """Detect invalid event routing / workflow flows."""

    @property
    def validator_id(self) -> str:
        return "phase4.workflow_flow"

    @property
    def phase_id(self) -> str:
        return "phase4"

    @property
    def category(self) -> str:
        return "workflow"

    async def validate(self, contract: RuntimeGraph, context: Any) -> ValidationReport:
        violations: list[ValidationViolation] = []
        app_spec = context.get_phase_output("phase3")
        if app_spec is None:
            return _empty_report(contract, violations)

        known_events = {e.name for e in app_spec.event_contract.events}
        known_wfs = {w.name for w in app_spec.workflow_contract.workflows}

        for event_name, targets in app_spec.event_contract.routing_table.items():
            if event_name not in known_events:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.WORKFLOW,
                        severity=ValidationSeverity.ERROR,
                        message=f"Routing references unknown event '{event_name}'",
                        is_blocking=True,
                        rule_id="P4-EVT-001",
                    )
                )
            for wf in targets:
                if wf not in known_wfs:
                    violations.append(
                        ValidationViolation(
                            violation_id=str(uuid4()),
                            validator_type=ValidatorType.WORKFLOW,
                            severity=ValidationSeverity.ERROR,
                            message=f"Event '{event_name}' routes to unknown workflow '{wf}'",
                            is_blocking=True,
                            rule_id="P4-EVT-002",
                        )
                    )

        for wf in app_spec.workflow_contract.workflows:
            state_ids = {s.state_id for s in wf.states}
            if wf.initial_state not in state_ids:
                violations.append(
                    ValidationViolation(
                        violation_id=str(uuid4()),
                        validator_type=ValidatorType.WORKFLOW,
                        severity=ValidationSeverity.ERROR,
                        message=f"Workflow '{wf.name}' has invalid initial_state",
                        is_blocking=True,
                        rule_id="P4-WF-001",
                    )
                )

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


def _empty_report(contract: RuntimeGraph, violations: list) -> ValidationReport:
    return ValidationReport(
        phase="phase4",
        contract_id=contract.contract_id,
        run_id=contract.run_id,
        violations=violations,
        is_passing=True,
        total_errors=0,
        repair_required=False,
    )
