"""
core.contracts.validation_contracts
=====================================
ValidationReport — cross-cutting validation contract.

Design philosophy:
    Validation is a SEPARATE compiler pass from generation.
    Every phase runs its generators, then runs its validators
    as a distinct step that produces a ValidationReport.

    The ValidationReport is the typed output of that pass.
    It is NEVER mixed with generation logic.

    Separation of concerns:
    - Generator:  produces a PhaseContract
    - Validator:  consumes a PhaseContract, produces a ValidationReport
    - Repair:     consumes a ValidationReport, produces a RepairInstruction

    This three-way separation means:
    - Validators can be swapped without touching generators
    - New validators can be added without changing existing ones
    - Repair strategies can be changed without affecting validators

Compiler analogy:
    ValidationReport ≈ compiler diagnostic output (error list)
    ValidationViolation ≈ a single compiler error/warning
    affected_node_ids ≈ source locations of errors

How this enables selective repair:
    Each ValidationViolation carries:
    - affected_node_ids → which SynthesisNodes need repair
    - validator_type    → what category of issue was found
    - suggested_fix     → a hint for the repair prompt
    - is_blocking       → whether this violation blocks phase advancement

    The RepairOrchestrator reads the ValidationReport and generates
    RepairInstructions targeting ONLY the affected_node_ids,
    not the entire phase output.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from .base import SynthesisNode
from .enums import ValidationSeverity, ValidatorType


# ---------------------------------------------------------------------------
# Violation — single diagnostic item
# ---------------------------------------------------------------------------

class ValidationViolation(SynthesisNode):
    """
    A single validation violation — the atomic unit of diagnostic output.

    Compiler analogy: a single compiler error or warning with a source location.

    Fields:
        violation_id:     stable ID used to correlate violations across
                          repair cycles (same violation before and after repair)
        validator_type:   which category of validator produced this
        severity:         ERROR blocks phase; WARNING allows advancement
        message:          human-readable description of the problem
        affected_node_ids: the SynthesisNode UUIDs that need to be repaired
        field_path:       JSONPath into the contract where the violation occurs
        expected:         what was expected (for automated repair prompts)
        actual:           what was found
        suggested_fix:    a natural language hint for the repair prompt
        is_blocking:      if True, the phase cannot advance until resolved
        rule_id:          identifies the specific validation rule that fired
    """
    violation_id:      str                     = ""
    validator_type:    ValidatorType           = ValidatorType.STRUCTURAL
    severity:          ValidationSeverity      = ValidationSeverity.ERROR
    message:           str
    affected_node_ids: List[UUID]              = Field(
        default_factory=list,
        description="UUIDs of SynthesisNodes that need repair to fix this violation.",
    )
    field_path:        Optional[str]           = None    # JSONPath, e.g. "entities[0].fields[2].field_type"
    expected:          Optional[Any]           = None
    actual:            Optional[Any]           = None
    suggested_fix:     Optional[str]           = None
    is_blocking:       bool                    = True
    rule_id:           Optional[str]           = None    # e.g. "V001" for a registered rule
    context:           Dict[str, Any]          = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Validator Run Record
# ---------------------------------------------------------------------------

class ValidatorRunRecord(SynthesisNode):
    """
    Metadata about a single validator's execution run.

    Provides observability into which validators ran, how long they took,
    and how many violations they produced. Aggregated in ValidationReport.
    """
    validator_name:   str
    validator_type:   ValidatorType
    started_at:       datetime        = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at:     Optional[datetime] = None
    violations_found: int             = Field(default=0, ge=0)
    nodes_checked:    int             = Field(default=0, ge=0)
    duration_ms:      Optional[float] = None
    error:            Optional[str]   = None    # if the validator itself crashed


# ---------------------------------------------------------------------------
# ValidationReport — the typed output of a validation pass
# ---------------------------------------------------------------------------

class ValidationReport(SynthesisNode):
    """
    The complete output of a single validation pass on a PhaseContract.

    A ValidationReport is produced by EVERY phase after generation:
    Phase 1 → validates ValidatedSemanticIR
    Phase 2 → validates ExecutableSystemBlueprint
    Phase 3 → validates ExecutableAppSpec
    Phase 4 → validates RuntimeGraph (at startup and continuously)

    Key design decisions:

    1. phase and contract_id link the report to the specific PhaseContract
       version that was validated. If the contract is repaired and re-run,
       a NEW ValidationReport is produced — the history is preserved.

    2. is_passing is a computed summary: True only if there are zero
       blocking violations (all remaining violations are WARNING or INFO).

    3. blocking_violations() filters the list for the repair orchestrator:
       only blocking violations generate RepairInstructions.

    4. affected_node_summary pre-groups violations by node_id, so the
       RepairOrchestrator can immediately identify which nodes need repair
       without scanning the full violation list.

    5. run_records provide full observability into validator execution:
       latency, nodes checked, validator errors.
    """
    phase:              str                       = ""
    contract_id:        Optional[UUID]            = None
    run_id:             Optional[UUID]            = None
    validated_at:       datetime                  = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Violations — the primary output
    violations:         List[ValidationViolation]  = Field(default_factory=list)

    # Validator execution records (observability)
    run_records:        List[ValidatorRunRecord]   = Field(default_factory=list)

    # Summary
    is_passing:         bool                       = False
    total_errors:       int                        = Field(default=0, ge=0)
    total_warnings:     int                        = Field(default=0, ge=0)
    total_info:         int                        = Field(default=0, ge=0)
    nodes_validated:    int                        = Field(default=0, ge=0)
    repair_required:    bool                       = False

    # Pre-grouped for repair dispatch
    affected_node_summary: Dict[str, List[str]]  = Field(
        default_factory=dict,
        description="str(node_id) → [violation_ids] for quick repair targeting.",
    )

    # Convenience methods
    def blocking_violations(self) -> List[ValidationViolation]:
        """Return only violations that block phase advancement."""
        return [v for v in self.violations if v.is_blocking]

    def warnings(self) -> List[ValidationViolation]:
        return [v for v in self.violations if v.severity == ValidationSeverity.WARNING]

    def errors(self) -> List[ValidationViolation]:
        return [v for v in self.violations if v.severity == ValidationSeverity.ERROR]

    def violations_for_node(self, node_id: UUID) -> List[ValidationViolation]:
        """Return all violations that affect a specific node."""
        return [v for v in self.violations if node_id in v.affected_node_ids]

    def all_affected_node_ids(self) -> List[UUID]:
        """Return deduplicated list of all node_ids referenced in any violation."""
        seen = set()
        result = []
        for v in self.violations:
            for nid in v.affected_node_ids:
                if nid not in seen:
                    seen.add(nid)
                    result.append(nid)
        return result

    def has_blocking_errors(self) -> bool:
        return any(v.is_blocking and v.severity == ValidationSeverity.ERROR
                   for v in self.violations)
