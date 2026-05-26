"""
orchestration.context
======================
OrchestrationContext — the shared execution state for a synthesis run.

The OrchestrationContext is the single object that threads through the
entire 4-phase pipeline. It is the difference between:
- "global state" (bad — hidden coupling)
- "parameter passing everywhere" (bad — signature explosion)
- "typed context object" (good — explicit, inspectable, testable)

Every phase executor, validator, repair agent, and hook receives this
context. They write to it (metrics, events) and read from it (config,
phase outputs, run_id).

Compiler analogy:
    OrchestrationContext ≈ the compiler's CompilerInstance (Clang) or
    ModuleCompilationData — the object that carries all compiler-wide
    state through every pass without requiring each pass to know about
    the others.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from core.contracts.base import PhaseContract, UserPrompt
from core.observability.metrics import MetricsBus
from .enums import OrchestrationEvent, PipelineMode, RunState
from .models import RunRecord


class OrchestrationContext(BaseModel):
    """
    The single shared execution context for a synthesis run.

    Responsibilities:
    1. Identity:     run_id ties all contracts, reports, instructions,
                     results, and metrics for this run together.
    2. State:        run_record tracks the current phase, node states,
                     and overall run lifecycle.
    3. Contracts:    phase_outputs stores the PhaseContract produced by
                     each phase, making them available to downstream phases.
    4. Metrics:      metrics_bus accumulates all observability data.
    5. Events:       emit() broadcasts OrchestrationEvents to all hooks.
    6. Config:       config provides runtime settings to all executors.

    Thread safety:
        OrchestrationContext is designed for asyncio (single event loop).
        It is NOT thread-safe across OS threads.
        For distributed execution, serialize context to JSON and
        reconstruct on each worker.
    """
    model_config = {"arbitrary_types_allowed": True}

    # Identity
    context_id:     UUID            = Field(default_factory=uuid4)
    run_id:         UUID            = Field(default_factory=uuid4)
    pipeline_mode:  PipelineMode    = PipelineMode.FULL

    # Input
    user_prompt:    Optional[UserPrompt] = None

    # Run state
    run_record:     RunRecord       = Field(default=None)    # set in __init__

    # Phase outputs — populated as each phase completes
    phase_outputs:  Dict[str, PhaseContract] = Field(default_factory=dict)

    # Observability
    metrics_bus:    MetricsBus      = Field(default=None)    # set in __init__
    _hooks:         List[Any]       = []

    # Configuration
    config:         Dict[str, Any]  = Field(default_factory=dict)

    # Timing
    created_at:     datetime        = Field(default_factory=lambda: datetime.now(timezone.utc))

    def model_post_init(self, __context: Any) -> None:
        """Initialize dependent objects after Pydantic construction."""
        if self.run_record is None:
            self.run_record = RunRecord(run_id=self.run_id)
        if self.metrics_bus is None:
            self.metrics_bus = MetricsBus(run_id=self.run_id)

    # ── Phase Output Management ────────────────────────────────────────────

    def set_phase_output(self, phase_id: str, contract: PhaseContract) -> None:
        """Store the output contract produced by a phase."""
        self.phase_outputs[phase_id] = contract

    def get_phase_output(self, phase_id: str) -> Optional[PhaseContract]:
        """Retrieve the output contract of a completed phase."""
        return self.phase_outputs.get(phase_id)

    def get_latest_contract(self) -> Optional[PhaseContract]:
        """Return the most recently completed phase's output contract."""
        for phase_id in ["phase4", "phase3", "phase2", "phase1"]:
            if phase_id in self.phase_outputs:
                return self.phase_outputs[phase_id]
        return None

    # ── Hook Registration and Event Emission ──────────────────────────────

    def register_hook(self, hook: Any) -> None:
        """Register a lifecycle hook (IOrchestrationHook implementation)."""
        self._hooks.append(hook)

    async def emit(self, event: OrchestrationEvent, payload: Dict[str, Any]) -> None:
        """
        Broadcast a lifecycle event to all registered hooks.

        Hook failures are swallowed — observability must never break the pipeline.
        MetricsBus is always notified first (it's a pseudo-hook).
        """
        # Always notify metrics bus
        try:
            await self.metrics_bus.on_event(event, self, payload)
        except Exception:
            pass

        # Notify all registered hooks
        for hook in self._hooks:
            try:
                await hook.on_event(event, self, payload)
            except Exception:
                pass

    # ── State Management ──────────────────────────────────────────────────

    def mark_phase_started(self, phase_id: str) -> None:
        self.run_record.current_phase = phase_id
        pr = self.run_record.add_phase(phase_id)
        from .enums import PhaseExecutionState
        pr.state = PhaseExecutionState.RUNNING
        pr.started_at = datetime.now(timezone.utc)

    def mark_phase_completed(self, phase_id: str, output: PhaseContract) -> None:
        from .enums import PhaseExecutionState
        pr = self.run_record.phases.get(phase_id)
        if pr:
            pr.state = PhaseExecutionState.SUCCEEDED
            pr.completed_at = datetime.now(timezone.utc)
            pr.output_contract_id = output.contract_id
            pr.validation_passed = True
        self.set_phase_output(phase_id, output)
        if phase_id not in self.run_record.completed_phases:
            self.run_record.completed_phases.append(phase_id)

    def mark_phase_failed(self, phase_id: str) -> None:
        from .enums import PhaseExecutionState
        pr = self.run_record.phases.get(phase_id)
        if pr:
            pr.state = PhaseExecutionState.FAILED
            pr.completed_at = datetime.now(timezone.utc)

    def mark_run_completed(self) -> None:
        self.run_record.state = RunState.SUCCEEDED
        self.run_record.completed_at = datetime.now(timezone.utc)

    def mark_run_failed(self) -> None:
        self.run_record.state = RunState.FAILED
        self.run_record.completed_at = datetime.now(timezone.utc)

    # ── Config Access ─────────────────────────────────────────────────────

    def get_config(self, key: str, default: Any = None) -> Any:
        return self.config.get(key, default)

    # ── Metrics Shortcuts ─────────────────────────────────────────────────

    def record_tokens(self, count: int) -> None:
        self.run_record.total_token_usage += count

    def record_llm_call(self, tokens: int = 0) -> None:
        self.run_record.total_llm_calls += 1
        self.run_record.total_token_usage += tokens

    def record_repair(self) -> None:
        self.run_record.total_repair_attempts += 1

    def metrics_snapshot(self) -> Dict[str, Any]:
        return self.metrics_bus.snapshot()
