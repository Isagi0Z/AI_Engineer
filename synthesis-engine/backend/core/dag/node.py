"""
core.dag.node
=============
DAGNode — the typed execution unit of the synthesis pipeline.

Compiler analogy: a compilation task in a build system (like a Bazel target
or a Make rule). Each node has a defined set of inputs (upstream_ids),
a defined output type, and a defined executor (the callable that runs it).

A DAGNode is NOT the same as a SynthesisNode (core.contracts.base):
- SynthesisNode: a DATA artifact produced by a node (the output)
- DAGNode:       the EXECUTION UNIT that produces the artifact (the task)

The DAGNode wraps the executor callable, tracks execution state, and
participates in the dependency graph for topological ordering.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from orchestration.enums import NodeExecutionState


# ---------------------------------------------------------------------------
# Node Metadata
# ---------------------------------------------------------------------------

class NodeMetadata(BaseModel):
    """Static descriptive metadata for a DAGNode."""
    description:         Optional[str]    = None
    tags:                List[str]        = Field(default_factory=list)
    input_contract_type: Optional[str]   = None    # class name, for documentation
    output_contract_type: Optional[str]  = None
    created_at:          datetime         = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# DAGNode
# ---------------------------------------------------------------------------

class DAGNode(BaseModel):
    """
    A typed execution unit in the synthesis DAG.

    Each DAGNode represents one atomic compilation step:
    - a generator (produces a PhaseContract or sub-contract)
    - a validator (produces a ValidationReport)
    - a repair agent (produces a RepairResult)
    - an orchestrator step (routes, checkpoints, propagates)

    Lifecycle:
        WAITING  → upstream deps not yet complete
        READY    → all upstream_ids in completed_ids set
        RUNNING  → executor callable is active
        SUCCEEDED → output produced and validated
        FAILED   → executor raised, or output invalid
        RETRYING  → queued for retry by RetryManager
        REPAIRING → RepairAgent is working on this node's output
        SKIPPED  → is_optional=True and was bypassed
        CANCELLED → a critical upstream failed, this node cannot run

    Graph participation:
        upstream_ids:   nodes that must SUCCEED before this can run
        downstream_ids: nodes that become READY when this SUCCEEDS
                        (populated by ExecutionGraph, not set manually)
    """
    model_config = {"arbitrary_types_allowed": True}

    # Identity
    node_id:   UUID   = Field(default_factory=uuid4)
    name:      str
    phase:     str                           # "phase1" | "phase2" | ... | "core"
    node_type: str                           # "generator" | "validator" | "repair" | "control"

    # Execution state
    state:     NodeExecutionState            = NodeExecutionState.WAITING

    # Dependency graph
    upstream_ids:   List[UUID]               = Field(default_factory=list)
    downstream_ids: List[UUID]               = Field(default_factory=list)

    # Execution config
    max_retries:        int                  = Field(default=3, ge=0)
    timeout_seconds:    Optional[float]      = None
    is_optional:        bool                 = False   # failure won't cancel downstream
    is_parallel_safe:   bool                 = True    # safe to run with sibling nodes
    priority:           int                  = Field(default=0, ge=0)

    # Execution callable — not serialized (set at runtime by registry)
    # Type: async callable (context) → Any
    _executor: Optional[Any]                 = None

    # Execution history
    attempt_count:  int                      = Field(default=0, ge=0)
    last_error:     Optional[str]            = None
    started_at:     Optional[datetime]       = None
    completed_at:   Optional[datetime]       = None
    output_id:      Optional[UUID]           = None    # ID of the produced contract/result

    # Metadata
    metadata:   NodeMetadata                 = Field(default_factory=NodeMetadata)

    # ── Dependency checks ──────────────────────────────────────────────────

    def is_ready(self, completed_ids: Set[UUID]) -> bool:
        """
        A node is ready when ALL upstream dependencies have succeeded.
        Optional upstream nodes in SKIPPED state also count as satisfied.
        """
        return all(uid in completed_ids for uid in self.upstream_ids)

    def is_blocked_by_failure(self, failed_ids: Set[UUID]) -> bool:
        """
        A node is permanently blocked if any non-optional upstream has failed.
        Optional upstream failures do not block the node.
        """
        return any(uid in failed_ids for uid in self.upstream_ids)

    # ── State checks ───────────────────────────────────────────────────────

    def is_terminal(self) -> bool:
        return self.state in (
            NodeExecutionState.SUCCEEDED,
            NodeExecutionState.FAILED,
            NodeExecutionState.SKIPPED,
            NodeExecutionState.CANCELLED,
        )

    def can_retry(self) -> bool:
        return (
            self.state == NodeExecutionState.FAILED
            and self.attempt_count < self.max_retries
        )

    def can_repair(self) -> bool:
        """
        A node can enter repair if it has failed and its output can be
        surgically patched (vs. full regeneration via retry).
        """
        return self.state == NodeExecutionState.FAILED

    # ── State transitions ─────────────────────────────────────────────────

    def mark_ready(self) -> None:
        self.state = NodeExecutionState.READY
        self.attempt_count += 1

    def mark_running(self) -> None:
        self.state = NodeExecutionState.RUNNING
        self.started_at = datetime.now(timezone.utc)

    def mark_succeeded(self, output_id: Optional[UUID] = None) -> None:
        self.state = NodeExecutionState.SUCCEEDED
        self.completed_at = datetime.now(timezone.utc)
        self.output_id = output_id
        self.last_error = None

    def mark_failed(self, error: str) -> None:
        self.state = NodeExecutionState.FAILED
        self.completed_at = datetime.now(timezone.utc)
        self.last_error = error

    def mark_retrying(self) -> None:
        self.state = NodeExecutionState.RETRYING
        self.completed_at = None
        self.started_at = None

    def mark_repairing(self) -> None:
        self.state = NodeExecutionState.REPAIRING

    def mark_skipped(self) -> None:
        self.state = NodeExecutionState.SKIPPED
        self.completed_at = datetime.now(timezone.utc)

    def mark_cancelled(self, reason: str) -> None:
        self.state = NodeExecutionState.CANCELLED
        self.last_error = reason
        self.completed_at = datetime.now(timezone.utc)

    def reset_for_retry(self) -> None:
        """Reset execution state for a retry attempt."""
        self.state = NodeExecutionState.WAITING
        self.started_at = None
        self.completed_at = None
        self.output_id = None
        # last_error is preserved for repair prompt construction
