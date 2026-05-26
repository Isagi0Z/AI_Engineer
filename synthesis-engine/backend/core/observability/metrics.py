"""
core.observability.metrics
===========================
MetricsBus — typed observability metrics for the synthesis engine.

Design: push-based, typed event → metric transformation.
Every OrchestrationEvent maps to one or more metric updates.
The MetricsBus is an IOrchestrationHook — it subscribes to all
lifecycle events and maintains running counters and histograms.

Metrics are structured as plain Pydantic models so they can be:
- Serialized to JSON for the /metrics API endpoint
- Streamed to an external metrics backend (Prometheus, DataDog)
- Queried in-memory during a run for adaptive scheduling decisions
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Metric Models
# ---------------------------------------------------------------------------

class PhaseMetrics(BaseModel):
    """Accumulated metrics for a single phase."""
    phase_id:          str
    token_usage:       int   = 0
    llm_calls:         int   = 0
    nodes_executed:    int   = 0
    nodes_succeeded:   int   = 0
    nodes_failed:      int   = 0
    nodes_skipped:     int   = 0
    validation_runs:   int   = 0
    validation_passes: int   = 0
    validation_fails:  int   = 0
    repair_attempts:   int   = 0
    repair_successes:  int   = 0
    repair_escalations: int  = 0
    total_duration_ms: float = 0.0
    started_at:        Optional[datetime] = None
    completed_at:      Optional[datetime] = None


class RunMetrics(BaseModel):
    """Accumulated metrics for a complete synthesis run."""
    run_id:              UUID
    total_token_usage:   int                        = 0
    total_llm_calls:     int                        = 0
    total_nodes:         int                        = 0
    total_repair_attempts: int                      = 0
    total_escalations:   int                        = 0
    total_duration_ms:   float                      = 0.0
    phases:              Dict[str, PhaseMetrics]    = Field(default_factory=dict)
    started_at:          datetime                   = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at:        Optional[datetime]         = None

    def phase(self, phase_id: str) -> PhaseMetrics:
        if phase_id not in self.phases:
            self.phases[phase_id] = PhaseMetrics(phase_id=phase_id)
        return self.phases[phase_id]

    def repair_success_rate(self) -> float:
        if self.total_repair_attempts == 0:
            return 0.0
        successes = sum(p.repair_successes for p in self.phases.values())
        return successes / self.total_repair_attempts

    def validation_pass_rate(self) -> float:
        total_runs = sum(p.validation_runs for p in self.phases.values())
        total_pass = sum(p.validation_passes for p in self.phases.values())
        if total_runs == 0:
            return 0.0
        return total_pass / total_runs


# ---------------------------------------------------------------------------
# MetricsBus — IOrchestrationHook implementation
# ---------------------------------------------------------------------------

class MetricsBus:
    """
    Collects and aggregates observability metrics across a synthesis run.

    Implements IOrchestrationHook — subscribes to all OrchestrationEvents
    and translates them into metric updates.

    Usage:
        bus = MetricsBus(run_id)
        context.register_hook(bus)

        # After the run:
        metrics = bus.get_run_metrics()
    """

    def __init__(self, run_id: UUID) -> None:
        self._metrics = RunMetrics(run_id=run_id)
        self._node_start_times: Dict[str, datetime] = {}
        self._phase_start_times: Dict[str, datetime] = {}

    @property
    def hook_id(self) -> str:
        return "core.metrics_bus"

    async def on_event(self, event: Any, context: Any, payload: Dict[str, Any]) -> None:
        """
        Handle an OrchestrationEvent and update metrics.
        All exceptions are swallowed — observability must never break the pipeline.
        """
        try:
            from orchestration.enums import OrchestrationEvent as OE
            event_str = event.value if hasattr(event, "value") else str(event)
            phase_id = payload.get("phase_id") or getattr(context, "phase_id", None) or "unknown"

            # ── Run lifecycle ─────────────────────────────────────────────
            if event_str == OE.RUN_STARTED.value:
                self._metrics.started_at = datetime.now(timezone.utc)
                self._metrics.total_nodes = payload.get("total_nodes", 0)

            elif event_str == OE.RUN_COMPLETED.value:
                self._metrics.completed_at = datetime.now(timezone.utc)
                elapsed = (self._metrics.completed_at - self._metrics.started_at).total_seconds()
                self._metrics.total_duration_ms = elapsed * 1000

            # ── Phase lifecycle ───────────────────────────────────────────
            elif event_str == OE.PHASE_STARTED.value:
                pm = self._metrics.phase(phase_id)
                pm.started_at = datetime.now(timezone.utc)
                self._phase_start_times[phase_id] = pm.started_at

            elif event_str == OE.PHASE_COMPLETED.value:
                pm = self._metrics.phase(phase_id)
                pm.completed_at = datetime.now(timezone.utc)
                if phase_id in self._phase_start_times:
                    elapsed = (pm.completed_at - self._phase_start_times[phase_id]).total_seconds()
                    pm.total_duration_ms = elapsed * 1000

            # ── Node lifecycle ────────────────────────────────────────────
            elif event_str == OE.NODE_STARTED.value:
                node_id = payload.get("node_id", "")
                self._node_start_times[node_id] = datetime.now(timezone.utc)
                self._metrics.phase(phase_id).nodes_executed += 1

            elif event_str == OE.NODE_SUCCEEDED.value:
                self._metrics.phase(phase_id).nodes_succeeded += 1
                tokens = payload.get("token_usage", 0)
                self._metrics.total_token_usage += tokens
                self._metrics.phase(phase_id).token_usage += tokens

            elif event_str == OE.NODE_FAILED.value:
                self._metrics.phase(phase_id).nodes_failed += 1

            elif event_str == OE.NODE_SKIPPED.value:
                self._metrics.phase(phase_id).nodes_skipped += 1

            # ── Validation lifecycle ──────────────────────────────────────
            elif event_str == OE.VALIDATION_STARTED.value:
                self._metrics.phase(phase_id).validation_runs += 1

            elif event_str == OE.VALIDATION_PASSED.value:
                self._metrics.phase(phase_id).validation_passes += 1

            elif event_str == OE.VALIDATION_FAILED.value:
                self._metrics.phase(phase_id).validation_fails += 1

            # ── Repair lifecycle ──────────────────────────────────────────
            elif event_str == OE.REPAIR_STARTED.value:
                self._metrics.phase(phase_id).repair_attempts += 1
                self._metrics.total_repair_attempts += 1

            elif event_str == OE.REPAIR_SUCCEEDED.value:
                self._metrics.phase(phase_id).repair_successes += 1

            elif event_str == OE.REPAIR_ESCALATED.value:
                self._metrics.phase(phase_id).repair_escalations += 1
                self._metrics.total_escalations += 1

            # ── LLM calls ────────────────────────────────────────────────
            elif event_str == "llm.call_completed":
                tokens = payload.get("token_usage", 0)
                self._metrics.total_llm_calls += 1
                self._metrics.total_token_usage += tokens
                self._metrics.phase(phase_id).llm_calls += 1
                self._metrics.phase(phase_id).token_usage += tokens

        except Exception:
            pass    # metrics failures are silent

    def get_run_metrics(self) -> RunMetrics:
        return self._metrics

    def get_phase_metrics(self, phase_id: str) -> Optional[PhaseMetrics]:
        return self._metrics.phases.get(phase_id)

    def snapshot(self) -> Dict[str, Any]:
        """Return a lightweight snapshot suitable for API responses."""
        return {
            "run_id":             str(self._metrics.run_id),
            "total_token_usage":  self._metrics.total_token_usage,
            "total_llm_calls":    self._metrics.total_llm_calls,
            "total_repairs":      self._metrics.total_repair_attempts,
            "repair_success_rate": round(self._metrics.repair_success_rate(), 3),
            "validation_pass_rate": round(self._metrics.validation_pass_rate(), 3),
            "total_duration_ms":  self._metrics.total_duration_ms,
            "phases": {
                pid: {
                    "nodes_executed":  pm.nodes_executed,
                    "nodes_succeeded": pm.nodes_succeeded,
                    "nodes_failed":    pm.nodes_failed,
                    "token_usage":     pm.token_usage,
                    "repair_attempts": pm.repair_attempts,
                    "duration_ms":     pm.total_duration_ms,
                }
                for pid, pm in self._metrics.phases.items()
            },
        }
