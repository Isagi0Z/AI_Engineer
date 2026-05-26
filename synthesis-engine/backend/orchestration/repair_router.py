"""
orchestration.repair_router
=============================
RepairRouter — routes ValidationReports to repair agents and applies patches.

The RepairRouter is the self-healing engine's dispatcher:
1. Reads a ValidationReport
2. Groups violations by category and phase
3. Finds the appropriate IRepairAgent for each group
4. Dispatches repair concurrently per category
5. Applies resulting patches to the PhaseContract
6. Returns the patched contract for re-validation

This is completely separate from:
- ValidatorRouter (which detects problems)
- RetryManager (which handles execution-level retries)
- IRepairAgent implementations (which do the actual LLM-based fix)

Compiler analogy:
    RepairRouter ≈ the compiler's rewrite pass manager —
    it applies structured transformations (fix-its) to the IR
    based on diagnostic output, then re-runs the type checker
    to verify the fix didn't introduce new errors.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4

from core.contracts.base import PhaseContract
from core.contracts.enums import RepairStrategy
from core.contracts.repair_contracts import (
    RepairHistory,
    RepairInstruction,
    RepairResult,
    RepairTarget,
)
from core.contracts.validation_contracts import ValidationReport, ValidationViolation
from .enums import EscalationReason, OrchestrationEvent, RepairRouteKey
from .interfaces import IRepairAgent
from .models import EscalationRecord
from .registry import PhaseRegistry
from .retry_manager import RetryManager


class RepairRouter:
    """
    Routes ValidationReports to repair agents and orchestrates the repair cycle.

    The repair cycle for a single failing phase:
        1. Group blocking violations by violation category
        2. For each category, get the registered IRepairAgent
        3. Build a RepairInstruction targeting only affected node_ids
        4. Dispatch repair agents concurrently
        5. Collect RepairResults and apply patches to the contract
        6. Return patched contract + list of repaired node_ids
           (for the ValidatorRouter to re-validate selectively)

    Usage:
        router = RepairRouter(registry, retry_manager)
        patched, repaired_ids = await router.repair(
            contract, report, "phase1", context
        )
        # Then re-validate only repaired_ids
    """

    MAX_REPAIR_CYCLES = 3    # per phase per run before escalating

    def __init__(self, registry: PhaseRegistry, retry_manager: RetryManager) -> None:
        self._registry      = registry
        self._retry_manager = retry_manager
        # run_id → phase_id → RepairHistory
        self._histories:    Dict[UUID, Dict[str, RepairHistory]] = {}

    # ── Primary Repair Entry Point ─────────────────────────────────────────

    async def repair(
        self,
        contract: PhaseContract,
        report: ValidationReport,
        phase_id: str,
        context: Any,
    ) -> Tuple[PhaseContract, List[UUID]]:
        """
        Execute one repair cycle on a failed phase contract.

        Returns:
            (patched_contract, repaired_node_ids)
            where repaired_node_ids are the nodes that were changed,
            so the ValidatorRouter can selectively re-validate them.
        """
        history = self._get_history(contract.run_id, phase_id)

        await context.emit(OrchestrationEvent.REPAIR_STARTED, {
            "phase_id":        phase_id,
            "contract_id":     str(contract.contract_id),
            "violations":      report.total_errors,
            "repair_attempt":  len(history.instructions) + 1,
        })

        # Check for repair loop
        if self._is_repair_loop(history):
            await context.emit(OrchestrationEvent.REPAIR_LOOP_DETECTED, {
                "phase_id": phase_id,
            })
            escalation = self._retry_manager.create_escalation(
                node_id=contract.contract_id,
                node_name=f"{phase_id}_contract",
                run_id=contract.run_id,
                phase=phase_id,
                reason=EscalationReason.REPAIR_LOOP_DETECTED,
                description=f"Phase '{phase_id}' has entered a repair loop after "
                            f"{len(history.instructions)} attempts.",
            )
            await context.emit(OrchestrationEvent.REPAIR_ESCALATED, {
                "phase_id":   phase_id,
                "reason":     escalation.reason.value,
            })
            return contract, []    # return unchanged contract

        # Build and dispatch repair instructions per violation category
        instructions = self._build_instructions(contract, report, phase_id)
        history.instructions.extend(instructions)
        history.total_instructions += len(instructions)

        # Dispatch concurrently
        repair_tasks = [
            self._dispatch_single_repair(instr, contract, context)
            for instr in instructions
        ]
        results: List[RepairResult] = await asyncio.gather(
            *repair_tasks, return_exceptions=False
        )

        # Apply all patches to the contract
        patched_contract, all_repaired_ids = self._apply_patches(contract, results)

        # Update history
        history.results.extend(results)
        history.successful_repairs += sum(1 for r in results if r.is_successful)
        history.failed_repairs     += sum(1 for r in results if not r.is_successful)
        history.total_token_usage  += sum(r.token_usage for r in results)

        event = (
            OrchestrationEvent.REPAIR_SUCCEEDED
            if all(r.is_successful for r in results)
            else OrchestrationEvent.REPAIR_FAILED
        )
        await context.emit(event, {
            "phase_id":        phase_id,
            "repaired_nodes":  len(all_repaired_ids),
            "success_rate":    history.success_rate(),
        })

        context.record_repair()
        return patched_contract, all_repaired_ids

    # ── Instruction Building ──────────────────────────────────────────────

    def _build_instructions(
        self,
        contract: PhaseContract,
        report: ValidationReport,
        phase_id: str,
    ) -> List[RepairInstruction]:
        """
        Group blocking violations by category and build one
        RepairInstruction per category group.

        This means a single repair cycle can dispatch multiple
        agents concurrently — one per violation category — rather
        than running them sequentially.
        """
        # Group violations by validator_type (category)
        by_category: Dict[str, List[ValidationViolation]] = defaultdict(list)
        for violation in report.blocking_violations():
            category = violation.validator_type.value if hasattr(violation.validator_type, "value") else str(violation.validator_type)
            by_category[category].append(violation)

        instructions = []
        for category, violations in by_category.items():
            # Collect unique affected node_ids across all violations in category
            all_node_ids = list({
                nid
                for v in violations
                for nid in v.affected_node_ids
            })

            targets = [
                RepairTarget(
                    node_id=nid,
                    violation_ids=[v.violation_id for v in violations
                                   if nid in v.affected_node_ids],
                    repair_context={"category": category},
                )
                for nid in all_node_ids
            ] or [
                RepairTarget(
                    node_id=contract.contract_id,
                    repair_context={"category": category, "scope": "contract"},
                )
            ]

            prompt_hints = [v.suggested_fix for v in violations if v.suggested_fix]
            violation_summary = "; ".join(v.message for v in violations[:3])

            instructions.append(RepairInstruction(
                run_id=contract.run_id,
                phase=phase_id,
                contract_id=contract.contract_id,
                validation_run_id=None,
                targets=targets,
                strategy=RepairStrategy.REPHRASE,
                repair_prompt_hints=prompt_hints,
                violation_summary=violation_summary,
            ))

        return instructions

    # ── Single Repair Dispatch ─────────────────────────────────────────────

    async def _dispatch_single_repair(
        self,
        instruction: RepairInstruction,
        contract: PhaseContract,
        context: Any,
    ) -> RepairResult:
        """Dispatch one RepairInstruction to the appropriate IRepairAgent."""
        # Determine the category from the first target's repair_context
        category = "semantic"    # default
        if instruction.targets:
            category = instruction.targets[0].repair_context.get("category", "semantic")

        agent = self._registry.get_repair_agent(instruction.phase, category)

        if agent is None:
            # No agent registered — return a failed result
            return RepairResult(
                instruction_id=instruction.node_id,
                run_id=instruction.run_id,
                phase=instruction.phase,
                is_successful=False,
                error=f"No repair agent registered for '{instruction.phase}.{category}'",
                strategy_used=instruction.strategy,
            )

        try:
            result = await agent.repair(instruction, contract, context)
            return result
        except Exception as exc:
            return RepairResult(
                instruction_id=instruction.node_id,
                run_id=instruction.run_id,
                phase=instruction.phase,
                is_successful=False,
                error=f"Repair agent '{agent.agent_id}' crashed: {exc}",
                strategy_used=instruction.strategy,
            )

    # ── Patch Application ─────────────────────────────────────────────────

    def _apply_patches(
        self,
        contract: PhaseContract,
        results: List[RepairResult],
    ) -> Tuple[PhaseContract, List[UUID]]:
        """
        Apply all RepairResult patches to the contract.

        Currently: returns the contract as-is (patching requires
        phase-specific logic implemented by phase repair modules).
        The repaired_node_ids are collected from all results and returned
        for the ValidatorRouter to use in selective re-validation.

        Production implementation: each phase's repair module applies
        field-level patches using result.patched_values.
        """
        all_repaired_ids: List[UUID] = []
        patched = contract
        for result in results:
            if result.is_successful:
                all_repaired_ids.extend(result.repaired_node_ids)
                if "__full_ir__" in result.patched_values:
                    from core.contracts.phase1_contracts import ValidatedSemanticIR

                    patched = ValidatedSemanticIR.model_validate(
                        result.patched_values["__full_ir__"]
                    )
                    patched.dirty_node_ids = list(
                        set(patched.dirty_node_ids + all_repaired_ids)
                    )
                    continue
                if "__full_blueprint__" in result.patched_values:
                    from core.contracts.phase2_contracts import ExecutableSystemBlueprint

                    patched = ExecutableSystemBlueprint.model_validate(
                        result.patched_values["__full_blueprint__"]
                    )
                    patched.dirty_node_ids = list(
                        set(patched.dirty_node_ids + all_repaired_ids)
                    )
                    continue
                if "__full_app_spec__" in result.patched_values:
                    from core.contracts.phase3_contracts import ExecutableAppSpec

                    patched = ExecutableAppSpec.model_validate(
                        result.patched_values["__full_app_spec__"]
                    )
                    patched.dirty_node_ids = list(
                        set(patched.dirty_node_ids + all_repaired_ids)
                    )
                    continue
                if "__full_runtime_graph__" in result.patched_values:
                    from core.contracts.phase4_contracts import RuntimeGraph

                    patched = RuntimeGraph.model_validate(
                        result.patched_values["__full_runtime_graph__"]
                    )
                    patched.dirty_node_ids = list(
                        set(patched.dirty_node_ids + all_repaired_ids)
                    )
                    continue

        if patched is contract:
            new_dirty = list(set(contract.dirty_node_ids + all_repaired_ids))
            patched = contract.model_copy(update={"dirty_node_ids": new_dirty})

        return patched, all_repaired_ids

    # ── History Management ─────────────────────────────────────────────────

    def _get_history(self, run_id: UUID, phase_id: str) -> RepairHistory:
        if run_id not in self._histories:
            self._histories[run_id] = {}
        if phase_id not in self._histories[run_id]:
            self._histories[run_id][phase_id] = RepairHistory(
                run_id=run_id, phase=phase_id
            )
        return self._histories[run_id][phase_id]

    def _is_repair_loop(self, history: RepairHistory) -> bool:
        return len(history.instructions) >= self.MAX_REPAIR_CYCLES

    def get_history(self, run_id: UUID, phase_id: str) -> Optional[RepairHistory]:
        return self._histories.get(run_id, {}).get(phase_id)
