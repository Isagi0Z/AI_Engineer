"""
orchestration.models
=====================
Pydantic execution state models for the synthesis orchestrator.

These models track runtime orchestration state — what is happening NOW
during a synthesis run. They are distinct from the phase contracts
(which are the DATA being synthesized) and the observability records
(which are historical logs).

Think of these as the OS process control block:
  RunRecord        ≈ process descriptor
  PhaseRecord      ≈ thread descriptor per phase
  NodeRecord       ≈ stack frame / task descriptor
  RetryRecord      ≈ retry queue entry
  EscalationRecord ≈ interrupt request
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from .enums import (
    EscalationReason,
    NodeExecutionState,
    PhaseExecutionState,
    RetryPolicy,
    RunState,
)


# ---------------------------------------------------------------------------
# Node Execution Record
# ---------------------------------------------------------------------------

class NodeAttemptRecord(BaseModel):
    """
    Record of a single execution attempt of a DAGNode.

    One NodeAttemptRecord is appended per retry, preserving the full
    history of what was tried. The repair orchestrator reads this history
    to decide the next strategy (REPHRASE after first failure,
    DECOMPOSE after second, ESCALATE after third).
    """
    attempt_number: int               = Field(ge=1)
    started_at:     datetime          = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at:   Optional[datetime] = None
    state:          NodeExecutionState = NodeExecutionState.RUNNING
    error:          Optional[str]     = None
    token_usage:    int               = Field(default=0, ge=0)
    duration_ms:    Optional[float]   = None
    output_contract_id: Optional[UUID] = None   # ID of the PhaseContract produced


class NodeRecord(BaseModel):
    """
    Complete execution record for a single DAGNode within a run.

    Tracks the full lifecycle: WAITING → READY → RUNNING → SUCCEEDED
    (or → FAILED → RETRYING → REPAIRING → SUCCEEDED | ESCALATED).
    """
    node_id:       UUID
    node_name:     str
    phase:         str
    node_type:     str                  # "generator" | "validator" | "repair"
    state:         NodeExecutionState   = NodeExecutionState.WAITING
    attempts:      List[NodeAttemptRecord] = Field(default_factory=list)
    is_dirty:      bool                 = False    # flagged by upstream change
    is_optional:   bool                 = False
    queued_at:     Optional[datetime]   = None
    last_error:    Optional[str]        = None

    @property
    def attempt_count(self) -> int:
        return len(self.attempts)

    @property
    def total_token_usage(self) -> int:
        return sum(a.token_usage for a in self.attempts)

    @property
    def total_duration_ms(self) -> float:
        return sum(a.duration_ms or 0.0 for a in self.attempts)

    def is_terminal(self) -> bool:
        return self.state in (
            NodeExecutionState.SUCCEEDED,
            NodeExecutionState.FAILED,
            NodeExecutionState.SKIPPED,
            NodeExecutionState.CANCELLED,
        )


# ---------------------------------------------------------------------------
# Phase Execution Record
# ---------------------------------------------------------------------------

class PhaseRecord(BaseModel):
    """
    Execution record for a single phase within a run.

    A phase is a logical grouping of DAGNodes (generators + validators +
    repair agents). The PhaseRecord tracks the phase as a unit, while
    NodeRecords track individual steps within it.
    """
    phase_id:       str                  # "phase1" | "phase2" | "phase3" | "phase4"
    run_id:         UUID
    state:          PhaseExecutionState  = PhaseExecutionState.NOT_STARTED
    started_at:     Optional[datetime]   = None
    completed_at:   Optional[datetime]   = None

    # Contract tracking
    input_contract_id:  Optional[UUID]   = None
    output_contract_id: Optional[UUID]   = None

    # Node tracking
    node_records:   Dict[str, NodeRecord] = Field(
        default_factory=dict,
        description="node_name → NodeRecord",
    )

    # Validation summary
    validation_passed:      bool = False
    validation_attempts:    int  = Field(default=0, ge=0)
    repair_attempts:        int  = Field(default=0, ge=0)
    escalations:            int  = Field(default=0, ge=0)

    # Metrics
    total_token_usage:  int   = Field(default=0, ge=0)
    total_llm_calls:    int   = Field(default=0, ge=0)
    total_duration_ms:  float = 0.0

    def is_complete(self) -> bool:
        return self.state in (
            PhaseExecutionState.SUCCEEDED,
            PhaseExecutionState.FAILED,
            PhaseExecutionState.SKIPPED,
        )

    def succeeded_nodes(self) -> List[NodeRecord]:
        return [n for n in self.node_records.values()
                if n.state == NodeExecutionState.SUCCEEDED]

    def failed_nodes(self) -> List[NodeRecord]:
        return [n for n in self.node_records.values()
                if n.state == NodeExecutionState.FAILED]


# ---------------------------------------------------------------------------
# Retry Record
# ---------------------------------------------------------------------------

class RetryRecord(BaseModel):
    """
    Tracks the retry state for a single DAGNode.

    Created by the RetryManager when a node fails. Consumed by the
    DAGScheduler to requeue the node at the right time.
    """
    node_id:        UUID
    node_name:      str
    run_id:         UUID
    phase:          str
    policy:         RetryPolicy          = RetryPolicy.EXPONENTIAL
    max_attempts:   int                  = Field(default=3, ge=1)
    current_attempt: int                 = Field(default=1, ge=1)
    base_delay_ms:  float                = Field(default=2000.0, ge=0.0)
    next_retry_at:  Optional[datetime]   = None
    failure_reasons: List[str]           = Field(default_factory=list)

    def compute_delay_ms(self) -> float:
        """Compute next delay based on retry policy."""
        n = self.current_attempt
        if self.policy == RetryPolicy.EXPONENTIAL:
            return self.base_delay_ms * (2 ** (n - 1))
        elif self.policy == RetryPolicy.LINEAR:
            return self.base_delay_ms * n
        elif self.policy == RetryPolicy.FIXED:
            return self.base_delay_ms
        else:  # IMMEDIATE
            return 0.0

    def is_exhausted(self) -> bool:
        return self.current_attempt >= self.max_attempts


# ---------------------------------------------------------------------------
# Escalation Record
# ---------------------------------------------------------------------------

class EscalationRecord(BaseModel):
    """
    Records a node that has been escalated to human review.

    An escalation is created when:
    - max_retries exceeded without success
    - a repair loop is detected (same node failing repeatedly)
    - a critical violation cannot be auto-repaired
    - an unresolvable ambiguity is detected

    Escalations block further execution of downstream nodes
    until resolved (or explicitly bypassed).
    """
    escalation_id:     UUID              = Field(default_factory=uuid4)
    node_id:           UUID
    node_name:         str
    run_id:            UUID
    phase:             str
    reason:            EscalationReason
    description:       str
    context:           Dict[str, Any]    = Field(default_factory=dict)
    created_at:        datetime          = Field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at:       Optional[datetime] = None
    is_resolved:       bool              = False
    resolution_note:   Optional[str]     = None
    bypassed:          bool              = False    # human chose to continue despite failure


# ---------------------------------------------------------------------------
# Run Record
# ---------------------------------------------------------------------------

class RunRecord(BaseModel):
    """
    The top-level execution record for a complete synthesis run.

    This is the process control block of the synthesis engine.
    It tracks: current state, phase progress, active escalations,
    cumulative metrics, and checkpoint state.

    run_id links this record to all PhaseContracts, ValidationReports,
    RepairInstructions, and RepairResults produced during the run.
    """
    run_id:          UUID                 = Field(default_factory=uuid4)
    state:           RunState             = RunState.INITIALIZING
    pipeline_mode:   str                  = "full"

    # Input
    prompt_id:       Optional[UUID]       = None
    raw_prompt:      Optional[str]        = None

    # Phase tracking
    phases:          Dict[str, PhaseRecord] = Field(
        default_factory=dict,
        description="phase_id → PhaseRecord",
    )
    current_phase:   Optional[str]        = None
    completed_phases: List[str]           = Field(default_factory=list)

    # Timing
    started_at:      datetime             = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at:    Optional[datetime]   = None

    # Active escalations
    escalations:     List[EscalationRecord] = Field(default_factory=list)
    has_escalations: bool                 = False

    # Checkpoint
    checkpoint_id:   Optional[UUID]       = None
    resumed_from:    Optional[UUID]       = None    # checkpoint_id if this is a resume

    # Cumulative metrics
    total_token_usage:    int   = Field(default=0, ge=0)
    total_llm_calls:      int   = Field(default=0, ge=0)
    total_repair_attempts: int  = Field(default=0, ge=0)
    total_duration_ms:    float = 0.0

    def is_terminal(self) -> bool:
        return self.state in (
            RunState.SUCCEEDED,
            RunState.FAILED,
            RunState.CANCELLED,
            RunState.TIMED_OUT,
        )

    def phase_succeeded(self, phase_id: str) -> bool:
        pr = self.phases.get(phase_id)
        return pr is not None and pr.state == PhaseExecutionState.SUCCEEDED

    def all_phases_complete(self) -> bool:
        return all(pr.is_complete() for pr in self.phases.values())

    def active_escalations(self) -> List[EscalationRecord]:
        return [e for e in self.escalations if not e.is_resolved]

    def add_phase(self, phase_id: str) -> PhaseRecord:
        pr = PhaseRecord(phase_id=phase_id, run_id=self.run_id)
        self.phases[phase_id] = pr
        return pr
