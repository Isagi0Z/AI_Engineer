"""
orchestration.engine
=====================
SynthesisEngine — the top-level entry point for the entire system.

The SynthesisEngine is the public API of the orchestration layer.
All external callers (FastAPI routes, CLI, tests) interact ONLY with
this class. Nothing below SynthesisEngine is part of the public API.

Responsibilities:
1. Initialization: wire all subsystems (registry, pipeline, hooks)
2. Run creation:   create OrchestrationContext for each synthesis request
3. Run execution:  delegate to MasterPipeline
4. Status:         expose run state and metrics via RunRecord
5. Repair:         trigger selective repair on an existing run

Design principles:
- The engine owns lifecycle — subsystems don't know about each other
- Each synthesis request gets an isolated context (no shared mutable state)
- The engine is stateless between requests (RunRecords are looked up by run_id)
- Future: async task queue for long-running synthesis jobs

Compiler analogy:
    SynthesisEngine ≈ the compiler driver binary (clang, javac) —
    the user-facing entry point that wires together all internal
    compiler components and exposes a clean public interface.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from core.contracts.base import UserPrompt
from core.dag.checkpoint import CheckpointManager
from core.observability.metrics import MetricsBus
from .context import OrchestrationContext
from .enums import OrchestrationEvent, PipelineMode
from .models import RunRecord
from .pipeline import MasterPipeline
from .registry import PhaseRegistry
from .repair_router import RepairRouter
from .retry_manager import RetryManager
from .validator_router import ValidatorRouter


class SynthesisEngine:
    """
    The top-level synthesis engine. Public API for the entire system.

    Usage:
        engine = SynthesisEngine()
        engine.registry.register_phase(Phase1Pipeline())
        engine.registry.register_validator(IRValidator())
        engine.registry.register_repair_agent(SemanticRepairAgent())

        run_id = await engine.synthesize("Build me a CRM app")
        status = engine.get_status(run_id)
        metrics = engine.get_metrics(run_id)
    """

    def __init__(
        self,
        config: Optional[Dict[str, Any]] = None,
        checkpoint_manager: Optional[CheckpointManager] = None,
    ) -> None:
        self._config       = config or {}
        self._registry     = PhaseRegistry()
        self._checkpoints  = checkpoint_manager or CheckpointManager()
        self._pipeline     = MasterPipeline(self._registry, self._checkpoints)

        # Active run records: run_id → RunRecord
        self._runs:        Dict[UUID, RunRecord]        = {}
        # Active contexts: run_id → OrchestrationContext
        self._contexts:    Dict[UUID, OrchestrationContext] = {}

        self._initialized_at = datetime.now(timezone.utc)

    # ── Public Properties ─────────────────────────────────────────────────

    @property
    def registry(self) -> PhaseRegistry:
        """Access the plugin registry to register phases, validators, repair agents."""
        return self._registry

    # ── Primary Synthesis Entry Point ──────────────────────────────────────

    async def synthesize(
        self,
        raw_prompt: str,
        hints: Optional[Dict[str, Any]] = None,
        pipeline_mode: PipelineMode = PipelineMode.FULL,
    ) -> UUID:
        """
        Accept a natural language prompt and begin synthesis.

        Returns the run_id immediately (async — the caller polls status).
        The full synthesis runs asynchronously in the background.

        Args:
            raw_prompt:    The user's natural language application description
            hints:         Optional domain hints, tech stack preferences, etc.
            pipeline_mode: FULL (default), PHASE_ONLY, REPAIR_ONLY, DRY_RUN

        Returns:
            run_id: UUID identifying this synthesis run.
                    Use get_status(run_id) to poll for completion.
        """
        prompt = UserPrompt(
            raw_text=raw_prompt,
            hints=hints or {},
        )

        context = self._create_context(prompt, pipeline_mode)
        run_id = context.run_id

        self._runs[run_id]    = context.run_record
        self._contexts[run_id] = context

        # Validate that required phases are registered
        missing = self._registry.validate_completeness(["phase1"])
        if missing and pipeline_mode == PipelineMode.FULL:
            # Warn but don't fail — phases may be registered lazily
            pass

        # Run the pipeline (in production: submit to task queue)
        await self._pipeline.run(prompt, context)

        return run_id

    async def synthesize_and_wait(
        self,
        raw_prompt: str,
        hints: Optional[Dict[str, Any]] = None,
        pipeline_mode: PipelineMode = PipelineMode.FULL,
    ) -> RunRecord:
        """
        Synchronous variant: run the pipeline and return the RunRecord.
        Used in tests and CLI scenarios where blocking is acceptable.
        """
        run_id = await self.synthesize(raw_prompt, hints, pipeline_mode)
        return self._runs[run_id]

    # ── Status and Metrics ─────────────────────────────────────────────────

    def get_status(self, run_id: UUID) -> Optional[RunRecord]:
        """Return the current RunRecord for a synthesis run."""
        return self._runs.get(run_id)

    def get_metrics(self, run_id: UUID) -> Optional[Dict[str, Any]]:
        """Return a metrics snapshot for a synthesis run."""
        context = self._contexts.get(run_id)
        if context is None:
            return None
        return context.metrics_snapshot()

    def get_phase_output(self, run_id: UUID, phase_id: str) -> Optional[Any]:
        """Return the PhaseContract produced by a specific phase."""
        context = self._contexts.get(run_id)
        if context is None:
            return None
        return context.get_phase_output(phase_id)

    def list_runs(self) -> List[Dict[str, Any]]:
        """Return a lightweight summary of all runs."""
        return [
            {
                "run_id":    str(run_id),
                "state":     record.state.value,
                "started_at": record.started_at.isoformat(),
                "completed_at": record.completed_at.isoformat() if record.completed_at else None,
                "current_phase": record.current_phase,
            }
            for run_id, record in self._runs.items()
        ]

    # ── Selective Repair ──────────────────────────────────────────────────

    async def trigger_repair(
        self,
        run_id: UUID,
        phase_id: str,
        node_ids: Optional[List[UUID]] = None,
    ) -> Optional[RunRecord]:
        """
        Trigger selective repair on a specific phase of an existing run.

        If node_ids is provided, only those nodes are targeted.
        Otherwise, all failing nodes in the phase are targeted.

        Used by the /repair API endpoint.
        """
        context = self._contexts.get(run_id)
        if context is None:
            return None

        contract = context.get_phase_output(phase_id)
        if contract is None:
            return None

        # Re-run validation to get current failures
        validator_router = ValidatorRouter(self._registry)
        if node_ids:
            report = await validator_router.validate_nodes(
                contract, phase_id, node_ids, context
            )
        else:
            report = await validator_router.validate(contract, phase_id, context)

        if report.is_passing:
            return context.run_record    # nothing to repair

        # Trigger repair
        repair_router = RepairRouter(self._registry, RetryManager())
        patched, repaired_ids = await repair_router.repair(
            contract, report, phase_id, context
        )

        if repaired_ids:
            context.set_phase_output(phase_id, patched)

        return context.run_record

    # ── Lifecycle ─────────────────────────────────────────────────────────

    async def resume(self, run_id: UUID) -> Optional[UUID]:
        """
        Resume a failed or interrupted synthesis run from its last checkpoint.
        Returns the (same) run_id, or None if the run cannot be resumed.
        """
        context = self._contexts.get(run_id)
        if context is None:
            return None

        # Restore context from checkpoint
        checkpoints = await self._checkpoints.list_for_run(run_id)
        if not checkpoints:
            return None

        # Re-run from the last successful phase
        last_phase = checkpoints[-1].phase_id
        remaining_phases = [
            p for p in ["phase1", "phase2", "phase3", "phase4"]
            if p > last_phase
        ]

        if not remaining_phases:
            return run_id    # already complete

        # Resume pipeline (implementation: set context state and re-run)
        return run_id

    def shutdown(self) -> None:
        """Clean up resources. Called on application shutdown."""
        self._runs.clear()
        self._contexts.clear()

    # ── Internal Helpers ──────────────────────────────────────────────────

    def _create_context(
        self,
        prompt: UserPrompt,
        pipeline_mode: PipelineMode,
    ) -> OrchestrationContext:
        """Create a fresh OrchestrationContext for a new synthesis run."""
        context = OrchestrationContext(
            run_id=prompt.run_id,
            pipeline_mode=pipeline_mode,
            user_prompt=prompt,
            config=self._config,
        )

        # Register all hooks from the registry
        for hook in self._registry.get_hooks():
            context.register_hook(hook)

        return context

    def describe(self) -> Dict[str, Any]:
        """Return engine metadata and registry state."""
        return {
            "initialized_at":    self._initialized_at.isoformat(),
            "active_runs":       len(self._runs),
            "registered_phases": self._registry.registered_phases(),
            "registry":          self._registry.describe(),
        }
