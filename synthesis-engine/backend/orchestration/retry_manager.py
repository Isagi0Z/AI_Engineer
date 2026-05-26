"""
orchestration.retry_manager
=============================
RetryManager — manages retry policies, backoff, and escalation decisions.

Responsibilities:
- Compute next retry delay based on policy (exponential, linear, fixed)
- Track attempt history per node across a run
- Decide when to switch from RETRY → REPAIR → ESCALATE
- Prevent infinite retry loops via max_attempts + escalation threshold

Compiler analogy:
    RetryManager ≈ the build system's error recovery policy —
    how many times to retry a flaky compiler invocation before
    giving up and reporting the error to the user.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Dict, List, Optional
from uuid import UUID

from .enums import EscalationReason, RetryPolicy
from .models import EscalationRecord, RetryRecord


class RetryManager:
    """
    Manages retry policies and escalation decisions for DAGNode failures.

    One RetryManager instance per synthesis run.
    Maintains per-node RetryRecords across the entire run.

    Usage:
        manager = RetryManager()

        # On first failure:
        record = manager.record_failure(node_id, "phase1", error_msg)

        if manager.should_retry(node_id):
            delay = manager.get_delay_ms(node_id)
            await asyncio.sleep(delay / 1000)
            manager.increment(node_id)
        elif manager.should_escalate(node_id):
            escalation = manager.create_escalation(node_id, ...)
    """

    DEFAULT_POLICY       = RetryPolicy.EXPONENTIAL
    DEFAULT_MAX_ATTEMPTS = 3
    DEFAULT_BASE_DELAY   = 2000.0    # 2 seconds
    ESCALATE_AFTER       = 3         # escalate after this many total failures

    def __init__(self) -> None:
        self._records:     Dict[UUID, RetryRecord]      = {}
        self._escalations: Dict[UUID, EscalationRecord] = {}

    # ── Record Management ─────────────────────────────────────────────────

    def record_failure(
        self,
        node_id: UUID,
        node_name: str,
        run_id: UUID,
        phase: str,
        error: str,
        policy: RetryPolicy = DEFAULT_POLICY,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        base_delay_ms: float = DEFAULT_BASE_DELAY,
    ) -> RetryRecord:
        """
        Record a node failure and create/update its RetryRecord.
        Returns the updated RetryRecord.
        """
        if node_id not in self._records:
            self._records[node_id] = RetryRecord(
                node_id=node_id,
                node_name=node_name,
                run_id=run_id,
                phase=phase,
                policy=policy,
                max_attempts=max_attempts,
                base_delay_ms=base_delay_ms,
                current_attempt=1,
            )
        record = self._records[node_id]
        record.failure_reasons.append(error)
        return record

    def get_record(self, node_id: UUID) -> Optional[RetryRecord]:
        return self._records.get(node_id)

    # ── Retry Decisions ───────────────────────────────────────────────────

    def should_retry(self, node_id: UUID) -> bool:
        """Return True if the node should be retried (not yet exhausted)."""
        record = self._records.get(node_id)
        if record is None:
            return False
        return not record.is_exhausted()

    def get_delay_ms(self, node_id: UUID) -> float:
        """Return the computed backoff delay in milliseconds."""
        record = self._records.get(node_id)
        if record is None:
            return 0.0
        return record.compute_delay_ms()

    def increment(self, node_id: UUID) -> None:
        """Increment the attempt counter after a retry is dispatched."""
        record = self._records.get(node_id)
        if record:
            record.current_attempt += 1

    # ── Escalation Decisions ──────────────────────────────────────────────

    def should_escalate(self, node_id: UUID) -> bool:
        """
        Return True if this node should be escalated to human review.

        Escalation triggers:
        - Retry record exhausted (max_attempts reached)
        - Same node has failed more than ESCALATE_AFTER times total
        - Node is already in escalation state
        """
        if node_id in self._escalations:
            return False    # already escalated

        record = self._records.get(node_id)
        if record is None:
            return False

        return record.is_exhausted() or len(record.failure_reasons) >= self.ESCALATE_AFTER

    def create_escalation(
        self,
        node_id: UUID,
        node_name: str,
        run_id: UUID,
        phase: str,
        reason: EscalationReason = EscalationReason.MAX_RETRIES_EXCEEDED,
        description: str = "",
    ) -> EscalationRecord:
        """Create an escalation record for a node that cannot be auto-repaired."""
        escalation = EscalationRecord(
            node_id=node_id,
            node_name=node_name,
            run_id=run_id,
            phase=phase,
            reason=reason,
            description=description or f"Node '{node_name}' exhausted all retry attempts.",
        )
        self._escalations[node_id] = escalation
        return escalation

    def resolve_escalation(self, node_id: UUID, resolution_note: str) -> None:
        """Mark an escalation as resolved (human intervened)."""
        escalation = self._escalations.get(node_id)
        if escalation:
            escalation.is_resolved = True
            escalation.resolved_at = datetime.now(timezone.utc)
            escalation.resolution_note = resolution_note

    # ── Repair Loop Detection ─────────────────────────────────────────────

    def is_in_repair_loop(self, node_id: UUID, threshold: int = 3) -> bool:
        """
        Detect if the same node has been repaired repeatedly without success.
        A repair loop suggests the repair strategy needs to change or escalate.

        Compiler analogy: detecting an infinite loop in the fix-it suggestion
        cycle where the same fix keeps failing.
        """
        record = self._records.get(node_id)
        if record is None:
            return False
        return len(record.failure_reasons) >= threshold

    # ── Async Backoff Utility ─────────────────────────────────────────────

    async def wait_backoff(self, node_id: UUID) -> None:
        """Await the computed backoff delay for a node before retry."""
        delay_ms = self.get_delay_ms(node_id)
        if delay_ms > 0:
            await asyncio.sleep(delay_ms / 1000)

    # ── Introspection ──────────────────────────────────────────────────────

    def active_escalations(self) -> List[EscalationRecord]:
        return [e for e in self._escalations.values() if not e.is_resolved]

    def summary(self) -> Dict[str, int]:
        return {
            "total_nodes_with_failures": len(self._records),
            "total_escalations":         len(self._escalations),
            "active_escalations":        len(self.active_escalations()),
            "resolved_escalations":      sum(1 for e in self._escalations.values() if e.is_resolved),
        }
