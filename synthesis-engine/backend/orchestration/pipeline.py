"""
orchestration.pipeline
=======================
MasterPipeline — the 4-phase end-to-end synthesis pipeline runner.

The MasterPipeline is the topmost orchestration unit. It:
1. Accepts a UserPrompt
2. Runs phases 1 → 2 → 3 → 4 in sequence
3. After each phase: validates → repairs if needed → advances or fails
4. Supports checkpoint save/restore at each phase boundary
5. Supports PHASE_ONLY mode (run a single phase in isolation)
6. Supports REPAIR_ONLY mode (re-run validators + repair on existing contracts)
7. Returns a final RunRecord with full observability

This is the only place where all subsystems are wired together:
    PhaseRegistry → IPhaseExecutor → PhaseContract
    ValidatorRouter → ValidationReport
    RepairRouter → patched PhaseContract
    CheckpointManager → checkpoint at each phase boundary
    OrchestrationContext → event bus, metrics, run state

The MasterPipeline does NOT contain any generation logic.
It only ORCHESTRATES. Every generation happens inside IPhaseExecutor implementations.

Compiler analogy:
    MasterPipeline ≈ the compiler driver (clang, gcc) —
    the top-level program that invokes the frontend, optimizer,
    backend, and linker in sequence, handling errors at each stage.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from core.contracts.base import PhaseContract, UserPrompt
from core.contracts.phase1_contracts import ValidatedSemanticIR
from core.dag.checkpoint import CheckpointManager
from .context import OrchestrationContext
from .enums import OrchestrationEvent, PipelineMode, PhaseExecutionState, RunState
from .models import RunRecord
from .registry import PhaseRegistry
from .repair_router import RepairRouter
from .retry_manager import RetryManager
from .validator_router import ValidatorRouter


# Phase execution order for FULL mode
PHASE_SEQUENCE = ["phase1", "phase2", "phase3", "phase4"]

# Max repair cycles per phase before the pipeline fails the phase
MAX_REPAIR_CYCLES_PER_PHASE = 3


class MasterPipeline:
    """
    The 4-phase synthesis pipeline runner.

    One MasterPipeline instance per application lifecycle.
    One OrchestrationContext per synthesis run.

    Usage:
        pipeline = MasterPipeline(registry, checkpoint_manager)
        result = await pipeline.run(user_prompt, context)
    """

    def __init__(
        self,
        registry: PhaseRegistry,
        checkpoint_manager: Optional[CheckpointManager] = None,
    ) -> None:
        self._registry     = registry
        self._checkpoints  = checkpoint_manager or CheckpointManager()
        self._retry_mgr    = RetryManager()
        self._validator_router = ValidatorRouter(registry)
        self._repair_router    = RepairRouter(registry, self._retry_mgr)

    # ── Primary Entry Point ────────────────────────────────────────────────

    async def run(
        self,
        user_prompt: UserPrompt,
        context: OrchestrationContext,
    ) -> RunRecord:
        """
        Execute the full 4-phase synthesis pipeline.

        Returns the RunRecord with complete state and metrics.
        The phase outputs (contracts) are stored in context.phase_outputs.
        """
        context.user_prompt = user_prompt
        context.run_record.state = RunState.RUNNING

        await context.emit(OrchestrationEvent.RUN_STARTED, {
            "run_id":        str(context.run_id),
            "prompt_id":     str(user_prompt.prompt_id),
            "pipeline_mode": context.pipeline_mode.value,
        })

        try:
            phases_to_run = self._resolve_phase_sequence(context.pipeline_mode)
            current_input: Any = user_prompt

            for phase_id in phases_to_run:
                # Check if this phase can be skipped (checkpoint cache hit)
                checkpoint = await self._check_cache(phase_id, current_input)
                if checkpoint:
                    restored = await self._restore_from_checkpoint(
                        phase_id, checkpoint, context
                    )
                    if restored:
                        current_input = restored
                        continue

                # Execute the phase
                phase_output = await self._run_phase(
                    phase_id, current_input, context
                )

                if phase_output is None:
                    # Phase failed and could not be repaired
                    context.mark_phase_failed(phase_id)
                    context.run_record.state = RunState.FAILED
                    await context.emit(OrchestrationEvent.RUN_FAILED, {
                        "run_id":   str(context.run_id),
                        "phase_id": phase_id,
                        "reason":   "phase_failed",
                    })
                    return context.run_record

                # Save checkpoint at this phase boundary
                await self._save_checkpoint(phase_id, phase_output, context)
                current_input = phase_output

            # All phases completed
            context.mark_run_completed()
            await context.emit(OrchestrationEvent.RUN_COMPLETED, {
                "run_id": str(context.run_id),
                "total_token_usage": context.run_record.total_token_usage,
            })

        except Exception as exc:
            context.run_record.state = RunState.FAILED
            context.run_record.completed_at = datetime.now(timezone.utc)
            await context.emit(OrchestrationEvent.RUN_FAILED, {
                "run_id": str(context.run_id),
                "error":  str(exc),
            })
            raise

        return context.run_record

    # ── Phase Execution with Validate → Repair Loop ───────────────────────

    async def _run_phase(
        self,
        phase_id: str,
        input_contract: Any,
        context: OrchestrationContext,
    ) -> Optional[PhaseContract]:
        """
        Execute a single phase with its full validate → repair loop.

        Returns the validated PhaseContract, or None if the phase
        failed after all repair cycles were exhausted.

        This implements the inner compiler pass loop:
            generate → validate → (repair → validate)*N → advance or fail

        Compiler analogy:
            _run_phase ≈ running a single compiler pass with
            error recovery — try to compile, fix errors, try again,
            give up after max_retries.
        """
        executor = self._registry.get_phase(phase_id)
        if executor is None:
            # No executor registered — skip this phase (non-fatal for optional phases)
            context.run_record.add_phase(phase_id)
            context.mark_phase_failed(phase_id)
            return None

        context.mark_phase_started(phase_id)
        await context.emit(OrchestrationEvent.PHASE_STARTED, {
            "phase_id": phase_id,
        })

        # ── Step 1: Generate ──────────────────────────────────────────────
        try:
            output = await executor.execute(input_contract, context)
        except Exception as exc:
            await context.emit(OrchestrationEvent.PHASE_FAILED, {
                "phase_id": phase_id, "error": str(exc),
            })
            return None

        # ── Step 2: Validate → Repair Loop ────────────────────────────────
        repair_cycle = 0
        while repair_cycle <= MAX_REPAIR_CYCLES_PER_PHASE:
            report = await self._validator_router.validate(output, phase_id, context)

            if report.is_passing:
                # Phase passed — advance
                context.mark_phase_completed(phase_id, output)
                await context.emit(OrchestrationEvent.PHASE_COMPLETED, {
                    "phase_id":        phase_id,
                    "contract_id":     str(output.contract_id),
                    "repair_cycles":   repair_cycle,
                })
                return output

            if repair_cycle >= MAX_REPAIR_CYCLES_PER_PHASE:
                # Repair cycles exhausted
                await context.emit(OrchestrationEvent.PHASE_FAILED, {
                    "phase_id":    phase_id,
                    "reason":      "repair_cycles_exhausted",
                    "total_errors": report.total_errors,
                })
                return None

            # ── Step 3: Repair ────────────────────────────────────────────
            output, repaired_ids = await self._repair_router.repair(
                output, report, phase_id, context
            )

            if not repaired_ids:
                # Repair produced nothing — escalated or no agent registered
                await context.emit(OrchestrationEvent.PHASE_FAILED, {
                    "phase_id": phase_id,
                    "reason":   "repair_produced_no_changes",
                })
                return None

            # If partial repair: re-execute only dirty nodes
            if output.dirty_node_ids:
                try:
                    output = await executor.execute_partial(
                        input_contract, output.dirty_node_ids, context
                    )
                except Exception as exc:
                    await context.emit(OrchestrationEvent.PHASE_FAILED, {
                        "phase_id": phase_id, "error": str(exc),
                    })
                    return None

            repair_cycle += 1

        return None    # should not reach here

    # ── Phase Sequence Resolution ─────────────────────────────────────────

    def _resolve_phase_sequence(self, mode: PipelineMode) -> List[str]:
        """Determine which phases to run based on the pipeline mode."""
        if mode == PipelineMode.FULL:
            return PHASE_SEQUENCE
        elif mode == PipelineMode.PHASE_ONLY:
            # Single phase is specified in context.config["target_phase"]
            return []    # resolved by the calling code
        elif mode == PipelineMode.REPAIR_ONLY:
            return []    # repair router is called directly
        elif mode == PipelineMode.DRY_RUN:
            return PHASE_SEQUENCE    # all phases, but executors are no-ops
        return PHASE_SEQUENCE

    # ── Checkpoint Helpers ────────────────────────────────────────────────

    async def _check_cache(self, phase_id: str, input_contract: Any) -> Optional[Any]:
        """Check if a cached output exists for this phase + input combination."""
        # Placeholder: compute checksum of input and look up in checkpoint store
        # Production: hash(input_contract.model_dump_json()) → cache key
        return None

    async def _save_checkpoint(
        self,
        phase_id: str,
        contract: PhaseContract,
        context: OrchestrationContext,
    ) -> None:
        """Save a checkpoint for this phase's output."""
        try:
            cp_id = await self._checkpoints.save(
                run_id=context.run_id,
                phase_id=phase_id,
                contract=contract,
            )
            await context.emit(OrchestrationEvent.CHECKPOINT_SAVED, {
                "phase_id":      phase_id,
                "checkpoint_id": str(cp_id),
            })
        except Exception:
            pass    # checkpoint failures are non-fatal

    async def _restore_from_checkpoint(
        self,
        phase_id: str,
        checkpoint: Any,
        context: OrchestrationContext,
    ) -> Optional[PhaseContract]:
        """Restore a phase contract from a checkpoint entry."""
        await context.emit(OrchestrationEvent.CHECKPOINT_RESTORED, {
            "phase_id":      phase_id,
            "checkpoint_id": str(checkpoint.checkpoint_id),
        })
        return None    # deserialization implemented per-phase type
