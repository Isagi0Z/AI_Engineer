"""
orchestration — public API surface.

External callers import from here only.
"""
from .engine import SynthesisEngine
from .context import OrchestrationContext
from .registry import PhaseRegistry
from .pipeline import MasterPipeline
from .validator_router import ValidatorRouter
from .repair_router import RepairRouter
from .retry_manager import RetryManager
from .interfaces import (
    IPhaseExecutor,
    IValidator,
    IRepairAgent,
    IOrchestrationHook,
    ICheckpointStore,
    IContractPropagator,
)
from .enums import (
    ExecutionMode, PipelineMode, NodeExecutionState,
    PhaseExecutionState, RunState, RetryPolicy,
    EscalationReason, OrchestrationEvent,
    ValidatorCategory, RepairRouteKey,
)
from .models import (
    NodeAttemptRecord, NodeRecord,
    PhaseRecord, RetryRecord,
    EscalationRecord, RunRecord,
)

__all__ = [
    "SynthesisEngine", "OrchestrationContext", "PhaseRegistry",
    "MasterPipeline", "ValidatorRouter", "RepairRouter", "RetryManager",
    "IPhaseExecutor", "IValidator", "IRepairAgent",
    "IOrchestrationHook", "ICheckpointStore", "IContractPropagator",
    "ExecutionMode", "PipelineMode", "NodeExecutionState",
    "PhaseExecutionState", "RunState", "RetryPolicy",
    "EscalationReason", "OrchestrationEvent", "ValidatorCategory", "RepairRouteKey",
    "NodeAttemptRecord", "NodeRecord", "PhaseRecord",
    "RetryRecord", "EscalationRecord", "RunRecord",
]
