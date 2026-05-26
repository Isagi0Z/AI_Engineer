"""
orchestration.interfaces
=========================
Abstract lifecycle interfaces for the synthesis orchestration engine.

Design philosophy:
    Every pluggable component in the orchestrator implements one of
    these abstract interfaces. This enables:

    1. Future phase plugins — new phases implement IPhaseExecutor
       and register with the PhaseRegistry without touching the engine.

    2. Future validator plugins — new validators implement IValidator
       and register with the ValidatorRouter.

    3. Future repair agent plugins — new repair agents implement IRepairAgent
       and register with the RepairRouter.

    4. Future MCP integration — external tools implement IOrchestrationHook
       and inject themselves into the lifecycle event stream.

    5. Testability — every interface can be mocked independently.

    Compiler analogy:
        IPhaseExecutor   ≈ compiler pass interface (LLVM Pass)
        IValidator       ≈ static analysis pass (linter/type-checker pass)
        IRepairAgent     ≈ fix-it suggestion provider
        IOrchestrationHook ≈ compiler diagnostic subscriber
        ICheckpointStore ≈ incremental compilation cache
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from core.contracts.base import PhaseContract, UserPrompt
    from core.contracts.validation_contracts import ValidationReport
    from core.contracts.repair_contracts import RepairInstruction, RepairResult
    from .models import NodeRecord, PhaseRecord, RunRecord
    from .enums import OrchestrationEvent


# ---------------------------------------------------------------------------
# Phase Executor Interface
# ---------------------------------------------------------------------------

class IPhaseExecutor(ABC):
    """
    Interface every phase executor must implement.

    A phase executor is a compiler pass: it consumes a typed input
    contract and produces a typed output contract. It does NOT perform
    validation or repair — those are separate passes.

    The orchestrator calls execute() and receives a PhaseContract.
    It then routes the contract to the ValidatorRouter separately.

    Implementing classes:
        Phase1Pipeline  (phase1/pipeline.py)
        Phase2Pipeline  (phase2/pipeline.py)
        Phase3Pipeline  (phase3/pipeline.py)
        Phase4Pipeline  (phase4/pipeline.py)
    """

    @property
    @abstractmethod
    def phase_id(self) -> str:
        """Unique phase identifier: 'phase1', 'phase2', etc."""
        ...

    @property
    @abstractmethod
    def input_contract_type(self) -> type:
        """The Pydantic type this phase expects as input."""
        ...

    @property
    @abstractmethod
    def output_contract_type(self) -> type:
        """The Pydantic type this phase produces as output."""
        ...

    @abstractmethod
    async def execute(
        self,
        input_contract: "PhaseContract",
        context: "OrchestrationContext",          # type: ignore[name-defined]
    ) -> "PhaseContract":
        """
        Execute this phase.

        Must:
        - Consume input_contract (typed to input_contract_type)
        - Produce a PhaseContract (typed to output_contract_type)
        - NOT perform validation (the orchestrator does that separately)
        - NOT perform repair (the orchestrator does that separately)
        - Populate context.metrics with token usage and LLM calls
        - Emit OrchestrationEvents via context.event_bus
        """
        ...

    @abstractmethod
    async def execute_partial(
        self,
        input_contract: "PhaseContract",
        dirty_node_ids: List[UUID],
        context: "OrchestrationContext",          # type: ignore[name-defined]
    ) -> "PhaseContract":
        """
        Re-execute ONLY the nodes in dirty_node_ids.

        This is the selective recompilation entry point:
        the orchestrator calls this instead of execute() when only
        a subset of nodes need to be regenerated after repair.
        """
        ...

    def describe(self) -> Dict[str, Any]:
        """Return human-readable phase metadata."""
        return {
            "phase_id": self.phase_id,
            "input_type": self.input_contract_type.__name__,
            "output_type": self.output_contract_type.__name__,
        }


# ---------------------------------------------------------------------------
# Validator Interface
# ---------------------------------------------------------------------------

class IValidator(ABC):
    """
    Interface every validator must implement.

    A validator is a pure function: it reads a PhaseContract and
    produces a ValidationReport. It NEVER modifies the contract.

    Validator implementations are registered with the ValidatorRouter
    by phase and validator category (structural, semantic, dependency, etc.).

    Compiler analogy: a linter or type-checker pass.

    Implementing classes:
        phase1/validators/ir_validator.py
        phase1/validators/semantic_validator.py
        phase2/validators/blueprint_validator.py
        etc.
    """

    @property
    @abstractmethod
    def validator_id(self) -> str:
        """Unique validator identifier, e.g. 'phase1.ir_validator'."""
        ...

    @property
    @abstractmethod
    def phase_id(self) -> str:
        """Which phase this validator operates on."""
        ...

    @property
    @abstractmethod
    def category(self) -> str:
        """ValidatorCategory value: 'structural', 'semantic', etc."""
        ...

    @abstractmethod
    async def validate(
        self,
        contract: "PhaseContract",
        context: "OrchestrationContext",          # type: ignore[name-defined]
    ) -> "ValidationReport":
        """
        Validate the contract and return a ValidationReport.

        Must:
        - Never modify the contract
        - Return a ValidationReport with all found violations
        - Populate ValidatorRunRecord with timing and node counts
        - Be idempotent: same contract → same report
        """
        ...

    def describe(self) -> Dict[str, Any]:
        return {
            "validator_id": self.validator_id,
            "phase_id": self.phase_id,
            "category": self.category,
        }


# ---------------------------------------------------------------------------
# Repair Agent Interface
# ---------------------------------------------------------------------------

class IRepairAgent(ABC):
    """
    Interface every repair agent must implement.

    A repair agent reads a RepairInstruction and produces a RepairResult.
    It may call LLMs to regenerate failing nodes, but it NEVER modifies
    the PhaseContract directly — it returns a RepairResult containing
    the patched values, and the Patcher applies them.

    Compiler analogy: a fix-it suggestion engine.

    Implementing classes:
        phase1/repair/semantic_repair.py
        phase2/repair/replanner.py
        phase3/repair/contract_repair.py
        phase4/repair/runtime_repair.py
    """

    @property
    @abstractmethod
    def agent_id(self) -> str:
        """Unique agent identifier, e.g. 'phase1.semantic_repair'."""
        ...

    @property
    @abstractmethod
    def phase_id(self) -> str:
        """Which phase this repair agent operates on."""
        ...

    @property
    @abstractmethod
    def handles_categories(self) -> List[str]:
        """Which ValidatorCategory values this agent can repair."""
        ...

    @abstractmethod
    async def repair(
        self,
        instruction: "RepairInstruction",
        contract: "PhaseContract",
        context: "OrchestrationContext",          # type: ignore[name-defined]
    ) -> "RepairResult":
        """
        Execute the repair and return a RepairResult.

        Must:
        - Only touch nodes listed in instruction.targets
        - Respect instruction.preserved_context
        - Populate result.repaired_node_ids and result.preserved_node_ids
        - Populate result.patched_values for the Patcher to apply
        - NOT modify the contract directly
        """
        ...

    def describe(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "phase_id": self.phase_id,
            "handles_categories": self.handles_categories,
        }


# ---------------------------------------------------------------------------
# Orchestration Hook Interface (Lifecycle Observer)
# ---------------------------------------------------------------------------

class IOrchestrationHook(ABC):
    """
    Lifecycle observer interface — receives OrchestrationEvents.

    Hooks are registered with the OrchestrationContext and called
    automatically at each lifecycle event. They cannot block execution
    (they are fire-and-forget notifications).

    Use cases:
    - Observability: emit metrics, logs, traces
    - MCP integration: notify external tools
    - UI: push real-time status updates via WebSocket
    - Testing: capture events for assertions

    Compiler analogy: a compiler diagnostic subscriber / plugin hook.

    Implementing classes:
        core/observability/metrics.py    → MetricsBus
        core/observability/logger.py     → StructuredLogger
        core/observability/tracer.py     → ExecutionTracer
    """

    @property
    @abstractmethod
    def hook_id(self) -> str:
        """Unique hook identifier."""
        ...

    @abstractmethod
    async def on_event(
        self,
        event: "OrchestrationEvent",
        context: "OrchestrationContext",          # type: ignore[name-defined]
        payload: Dict[str, Any],
    ) -> None:
        """
        Handle a lifecycle event. Must not raise exceptions —
        hook failures must be caught internally to prevent
        observability from breaking the pipeline.
        """
        ...


# ---------------------------------------------------------------------------
# Checkpoint Store Interface
# ---------------------------------------------------------------------------

class ICheckpointStore(ABC):
    """
    Interface for saving and restoring execution checkpoints.

    A checkpoint captures the full state of a synthesis run at a
    specific point, enabling:
    - Crash recovery: resume from the last checkpoint
    - Partial re-synthesis: replay only failed phases
    - Audit: replay any historical run

    Compiler analogy: incremental compilation cache (ccache, sccache).

    Implementing classes:
        core/dag/checkpoint.py → FileCheckpointStore (SQLite-backed)
    """

    @abstractmethod
    async def save(
        self,
        run_record: "RunRecord",
        contracts: Dict[str, Any],
    ) -> UUID:
        """
        Save a checkpoint and return its checkpoint_id.

        contracts maps phase_id → serialized PhaseContract.
        """
        ...

    @abstractmethod
    async def load(self, checkpoint_id: UUID) -> tuple["RunRecord", Dict[str, Any]]:
        """
        Load a checkpoint by ID.

        Returns (RunRecord, contracts_dict).
        """
        ...

    @abstractmethod
    async def list_checkpoints(self, run_id: UUID) -> List[UUID]:
        """Return all checkpoint IDs for a given run_id, newest first."""
        ...

    @abstractmethod
    async def delete(self, checkpoint_id: UUID) -> None:
        """Delete a checkpoint (for cleanup after successful completion)."""
        ...


# ---------------------------------------------------------------------------
# Contract Propagator Interface
# ---------------------------------------------------------------------------

class IContractPropagator(ABC):
    """
    Interface for propagating contract changes through the dependency graph.

    When a node's contract changes (after repair), the propagator:
    1. Identifies all downstream nodes (via the dependency graph)
    2. Marks them dirty (adds their IDs to PhaseContract.dirty_node_ids)
    3. Returns the list of newly-dirty node IDs for the orchestrator

    Compiler analogy: the incremental compiler's dependency tracker —
    when foo.h changes, the propagator marks all .c files that include it
    as needing recompilation.

    Implementing classes:
        core/dag/graph.py → ExecutionGraph (includes propagation logic)
    """

    @abstractmethod
    async def propagate(
        self,
        changed_node_ids: List[UUID],
        contract: "PhaseContract",
    ) -> List[UUID]:
        """
        Propagate changes from changed_node_ids through the dependency graph.

        Returns the list of newly-dirtied downstream node IDs.
        """
        ...
