"""
core.contracts.repair_contracts
================================
RepairInstruction — cross-cutting repair contract.

Design philosophy:
    Repair is a SEPARATE system from validation.
    The repair system reads a ValidationReport and produces
    RepairInstructions. It does NOT modify the PhaseContract directly —
    it produces a typed instruction that is executed by the
    generator (regeneration) or patcher (hot-fix) subsystem.

    This separation means:
    - RepairOrchestrator is a READER of ValidationReport, not a validator
    - Generators are CONSUMERS of RepairInstruction, not repair logic
    - Patchers are the only writers to live contracts

    The repair flow is:
    ValidationReport → RepairInstruction → (Generator | Patcher) → patched contract

    Compiler analogy:
    RepairInstruction ≈ a compiler fix-it note (structured diagnostic suggestion)
    RepairTarget      ≈ the source location + suggested replacement
    RepairResult      ≈ the compilation result after the fix is applied

Key design decisions:

    1. RepairTarget carries both the node_id AND the field_path.
       This enables field-level surgical repair: if only one field in
       an entity is invalid, the repair prompt includes ONLY that field —
       not the entire entity.

    2. RepairInstruction.strategy is chosen by the RepairOrchestrator
       based on the violation type and history:
       - First failure         → REPHRASE (inject error into prompt)
       - Repeated failure      → DECOMPOSE (break into smaller nodes)
       - Structural corruption → RETRY (different random seed)
       - Escalation needed     → ESCALATE (human review)

    3. RepairInstruction.scope controls how much of the graph is affected:
       - NODE:    only the specific node is regenerated
       - SUBTREE: node + all downstream dependents
       - PHASE:   the entire phase re-runs from scratch
       - FULL:    the entire 4-phase pipeline restarts

    4. RepairResult.preserved_node_ids records which nodes were NOT
       touched during repair, enabling the orchestrator to confirm that
       selective repair actually preserved the rest of the graph.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from .base import SynthesisNode
from .enums import RepairScope, RepairStrategy, ValidationSeverity


# ---------------------------------------------------------------------------
# Repair Target — what needs to be fixed and how
# ---------------------------------------------------------------------------

class RepairTarget(SynthesisNode):
    """
    A single node (or field within a node) targeted for repair.

    Compiler analogy: a specific source location with a structured fix-it note.

    node_id:          the SynthesisNode to repair
    field_path:       JSONPath to the specific field if field-level repair
                      is possible (None = the entire node must be regenerated)
    current_value:    the invalid value (injected into repair prompt for context)
    expected_value:   what the validator expected (injected into repair prompt)
    violation_ids:    which violations from ValidationReport triggered this target
    repair_context:   additional context for the repair prompt (e.g. related nodes)
    """
    node_id:         UUID
    node_type:       str                      = ""    # "entity" | "workflow" | "endpoint" | ...
    field_path:      Optional[str]            = None
    current_value:   Optional[Any]            = None
    expected_value:  Optional[Any]            = None
    violation_ids:   List[str]                = Field(default_factory=list)
    repair_context:  Dict[str, Any]           = Field(default_factory=dict)
    priority:        int                      = Field(default=0, ge=0)


# ---------------------------------------------------------------------------
# RepairInstruction — the typed instruction for a single repair operation
# ---------------------------------------------------------------------------

class RepairInstruction(SynthesisNode):
    """
    A complete, typed instruction for a single repair operation.

    Produced by: RepairOrchestrator (reads ValidationReport)
    Consumed by: Phase generators (for REPHRASE / DECOMPOSE / RETRY)
                 HotPatcher (for in-place RUNTIME repairs)

    The RepairInstruction is designed so that the generator receiving it
    does NOT need to read the original ValidationReport. All necessary
    context is embedded in the instruction itself:
    - targets:          which nodes to fix
    - strategy:         how to fix them
    - scope:            how wide the fix is
    - repair_prompt_hints: natural language guidance for the LLM
    - preserved_context:   nodes/values that must NOT change during repair
    - max_attempts:     prevent infinite repair loops

    Design invariant:
        A RepairInstruction NEVER asks a generator to regenerate more
        than the minimum necessary subgraph. The SubgraphIsolator
        (core.repair.isolator) computes this minimum before the
        RepairOrchestrator produces the instruction.
    """
    # Lineage
    run_id:             UUID
    phase:              str                      = ""
    contract_id:        UUID
    validation_run_id:  Optional[UUID]           = None    # which ValidationReport triggered this

    # What to fix
    targets:            List[RepairTarget]        = Field(default_factory=list)
    scope:              RepairScope               = RepairScope.NODE
    strategy:           RepairStrategy            = RepairStrategy.REPHRASE

    # Repair context — injected into the repair prompt
    repair_prompt_hints: List[str]               = Field(
        default_factory=list,
        description="Natural language hints for the repair LLM prompt. "
                    "E.g. 'The workflow must have at least one terminal state.'",
    )
    violation_summary:  str                      = ""    # brief human-readable summary of what failed
    preserved_context:  Dict[str, Any]           = Field(
        default_factory=dict,
        description="Values from sibling nodes that the repair MUST NOT change. "
                    "E.g. entity names that other nodes already reference.",
    )

    # Repair control
    max_attempts:       int                      = Field(default=3, ge=1)
    attempt_number:     int                      = Field(default=1, ge=1)
    escalate_after:     int                      = Field(
        default=3, ge=1,
        description="After this many failed attempts, switch strategy to ESCALATE.",
    )
    created_at:         datetime                 = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Convenience
    def is_final_attempt(self) -> bool:
        return self.attempt_number >= self.max_attempts

    def should_escalate(self) -> bool:
        return self.attempt_number >= self.escalate_after

    def next_attempt(self) -> "RepairInstruction":
        """Return a copy of this instruction with attempt_number incremented."""
        return self.model_copy(update={"attempt_number": self.attempt_number + 1})

    def target_node_ids(self) -> List[UUID]:
        return [t.node_id for t in self.targets]


# ---------------------------------------------------------------------------
# RepairResult — the typed output of a repair operation
# ---------------------------------------------------------------------------

class RepairResult(SynthesisNode):
    """
    The typed result of executing a RepairInstruction.

    Produced by: the generator or patcher that executed the repair
    Consumed by: ValidationReport (re-runs validation on repaired nodes)
                 RepairOrchestrator (decides next action)

    Key fields:

    is_successful:
        True if the repaired nodes passed validation.
        False triggers another repair cycle with attempt_number incremented.

    repaired_node_ids:
        The node_ids that were actually changed. Should match
        RepairInstruction.target_node_ids() for NODE-scope repairs,
        but may be wider for SUBTREE-scope repairs.

    preserved_node_ids:
        The node_ids that were explicitly NOT changed.
        The RepairOrchestrator verifies this list to confirm that
        selective repair preserved the rest of the graph.

    patched_values:
        Maps str(node_id) → the new value that was applied.
        Used by the HotPatcher to apply the change without
        a full phase re-run.

    new_validation_report:
        The ValidationReport produced AFTER repair.
        If is_successful is True, this report should have zero blocking errors.
    """
    # Lineage
    instruction_id:     UUID
    run_id:             UUID
    phase:              str

    # Outcome
    is_successful:      bool                     = False
    error:              Optional[str]            = None
    repaired_node_ids:  List[UUID]               = Field(default_factory=list)
    preserved_node_ids: List[UUID]               = Field(default_factory=list)
    patched_values:     Dict[str, Any]           = Field(
        default_factory=dict,
        description="str(node_id) → new value applied by the patcher.",
    )

    # Post-repair validation result
    new_validation_report: Optional[str]         = None    # serialized ValidationReport (avoid circular import)

    # Metrics
    duration_ms:        Optional[float]          = None
    token_usage:        int                      = Field(default=0, ge=0)
    strategy_used:      RepairStrategy           = RepairStrategy.REPHRASE
    attempt_number:     int                      = Field(default=1, ge=1)
    completed_at:       datetime                 = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# RepairHistory — audit trail for a repair cycle
# ---------------------------------------------------------------------------

class RepairHistory(SynthesisNode):
    """
    Complete audit trail of all repair attempts for a single synthesis run.

    The RepairOrchestrator maintains one RepairHistory per run_id.
    It is used by:
    - Observability endpoint: to report repair success rates
    - Escalation logic:       to detect repair loops
    - Post-mortem debugging:  to understand what went wrong
    """
    run_id:              UUID
    phase:               str
    total_instructions:  int                     = Field(default=0, ge=0)
    successful_repairs:  int                     = Field(default=0, ge=0)
    failed_repairs:      int                     = Field(default=0, ge=0)
    escalated_repairs:   int                     = Field(default=0, ge=0)
    instructions:        List[RepairInstruction] = Field(default_factory=list)
    results:             List[RepairResult]      = Field(default_factory=list)
    total_token_usage:   int                     = Field(default=0, ge=0)
    total_duration_ms:   float                   = 0.0

    def success_rate(self) -> float:
        if self.total_instructions == 0:
            return 0.0
        return self.successful_repairs / self.total_instructions

    def is_in_repair_loop(self, node_id: UUID, threshold: int = 3) -> bool:
        """
        Detect if the same node has been repaired more than `threshold` times
        without success. Used to trigger ESCALATE strategy.
        """
        failures = sum(
            1 for r in self.results
            if node_id in r.repaired_node_ids and not r.is_successful
        )
        return failures >= threshold
