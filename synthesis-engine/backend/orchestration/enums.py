"""
orchestration.enums
====================
Orchestration-specific enumerated types.

These enums govern the execution lifecycle of the synthesis engine —
distinct from the contract-level enums in core.contracts.enums which
govern the data lifecycle. This separation prevents coupling between
execution state and data state.
"""

from enum import Enum


# ---------------------------------------------------------------------------
# Execution Control
# ---------------------------------------------------------------------------

class ExecutionMode(str, Enum):
    """
    Controls how nodes within a phase are scheduled.

    SEQUENTIAL: nodes execute one at a time in topological order.
                Safest — easier to debug, lower token parallelism cost.
    PARALLEL:   nodes at the same topological level execute concurrently.
                Faster — used when agents are independent (Phase 1 agents).
    HYBRID:     default — sequential across phases, parallel within a phase
                for nodes explicitly marked is_parallel_safe=True.
    """
    SEQUENTIAL = "sequential"
    PARALLEL   = "parallel"
    HYBRID     = "hybrid"


class PipelineMode(str, Enum):
    """
    Controls which phases the MasterPipeline executes.

    FULL:         all four phases run in order (normal synthesis).
    PHASE_ONLY:   run a single specified phase (for targeted re-synthesis).
    REPAIR_ONLY:  skip generation — run only validators and repair on an
                  existing contract (for hot-repair without full re-synthesis).
    RESUME:       resume from a checkpoint (for crash recovery).
    DRY_RUN:      run all orchestration logic but skip LLM calls
                  (for testing the pipeline wiring).
    """
    FULL        = "full"
    PHASE_ONLY  = "phase_only"
    REPAIR_ONLY = "repair_only"
    RESUME      = "resume"
    DRY_RUN     = "dry_run"


class NodeExecutionState(str, Enum):
    """Fine-grained execution state of a DAGNode during a run."""
    WAITING     = "waiting"      # upstream deps not yet complete
    READY       = "ready"        # deps satisfied, queued for execution
    RUNNING     = "running"      # currently executing
    SUCCEEDED   = "succeeded"    # completed, output validated
    FAILED      = "failed"       # execution failed or validation blocked
    RETRYING    = "retrying"     # failed, waiting for retry backoff
    REPAIRING   = "repairing"    # repair agent is working on this node
    SKIPPED     = "skipped"      # optional node, bypassed
    CANCELLED   = "cancelled"    # cancelled due to upstream failure


class PhaseExecutionState(str, Enum):
    """High-level state of a complete phase run."""
    NOT_STARTED  = "not_started"
    RUNNING      = "running"
    VALIDATING   = "validating"
    REPAIRING    = "repairing"
    SUCCEEDED    = "succeeded"
    FAILED       = "failed"
    SKIPPED      = "skipped"


class RunState(str, Enum):
    """Global state of a complete synthesis run."""
    INITIALIZING   = "initializing"
    RUNNING        = "running"
    VALIDATING     = "validating"
    REPAIRING      = "repairing"
    SUCCEEDED      = "succeeded"
    FAILED         = "failed"
    PARTIALLY_DONE = "partially_done"   # some phases succeeded, run stopped mid-way
    CANCELLED      = "cancelled"
    TIMED_OUT      = "timed_out"


# ---------------------------------------------------------------------------
# Retry Control
# ---------------------------------------------------------------------------

class RetryPolicy(str, Enum):
    """
    Backoff strategy for failed node re-execution.

    EXPONENTIAL: delay doubles on each attempt (2s, 4s, 8s …).
                 Used for LLM API failures (rate limits, timeouts).
    FIXED:       constant delay between attempts.
                 Used for fast local validation failures.
    LINEAR:      delay grows linearly (2s, 4s, 6s …).
                 Used for repair attempts where each fix takes more thought.
    IMMEDIATE:   no delay — retry instantly.
                 Used for structural parse errors where retry is cheap.
    """
    EXPONENTIAL = "exponential"
    FIXED       = "fixed"
    LINEAR      = "linear"
    IMMEDIATE   = "immediate"


class EscalationReason(str, Enum):
    """Why a node was escalated to human review."""
    MAX_RETRIES_EXCEEDED   = "max_retries_exceeded"
    REPAIR_LOOP_DETECTED   = "repair_loop_detected"
    AMBIGUITY_UNRESOLVED   = "ambiguity_unresolved"
    SCHEMA_INCOMPATIBLE    = "schema_incompatible"
    CRITICAL_VIOLATION     = "critical_violation"
    TIMEOUT                = "timeout"


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------

class ValidatorCategory(str, Enum):
    """
    Which category of validator the ValidatorRouter should dispatch to.
    Maps to ValidatorType in contracts but lives here to avoid coupling
    the routing layer to the contract layer's enum definitions.
    """
    STRUCTURAL  = "structural"
    SEMANTIC    = "semantic"
    DEPENDENCY  = "dependency"
    RUNTIME     = "runtime"
    RBAC        = "rbac"
    WORKFLOW    = "workflow"
    CONTRACT    = "contract"


class RepairRouteKey(str, Enum):
    """
    Key used by the RepairRouter to select the correct repair agent.
    Composed of phase + violation category at dispatch time.
    """
    PHASE1_SEMANTIC    = "phase1_semantic"
    PHASE1_IR          = "phase1_ir"
    PHASE2_BLUEPRINT   = "phase2_blueprint"
    PHASE2_RBAC        = "phase2_rbac"
    PHASE2_WORKFLOW    = "phase2_workflow"
    PHASE3_CONTRACT    = "phase3_contract"
    PHASE3_CONSISTENCY = "phase3_consistency"
    PHASE4_RUNTIME     = "phase4_runtime"


# ---------------------------------------------------------------------------
# Observability
# ---------------------------------------------------------------------------

class OrchestrationEvent(str, Enum):
    """
    Lifecycle events emitted to the ObservabilityBus during execution.

    Every significant state transition emits one of these events.
    Consumers (metrics, logger, tracer) subscribe to specific events.
    This decouples the orchestrator from observability implementation.
    """
    # Run lifecycle
    RUN_STARTED            = "run.started"
    RUN_COMPLETED          = "run.completed"
    RUN_FAILED             = "run.failed"
    RUN_CANCELLED          = "run.cancelled"

    # Phase lifecycle
    PHASE_STARTED          = "phase.started"
    PHASE_COMPLETED        = "phase.completed"
    PHASE_FAILED           = "phase.failed"
    PHASE_SKIPPED          = "phase.skipped"

    # Node lifecycle
    NODE_READY             = "node.ready"
    NODE_STARTED           = "node.started"
    NODE_SUCCEEDED         = "node.succeeded"
    NODE_FAILED            = "node.failed"
    NODE_RETRYING          = "node.retrying"
    NODE_CANCELLED         = "node.cancelled"
    NODE_SKIPPED           = "node.skipped"

    # Validation lifecycle
    VALIDATION_STARTED     = "validation.started"
    VALIDATION_PASSED      = "validation.passed"
    VALIDATION_FAILED      = "validation.failed"

    # Repair lifecycle
    REPAIR_STARTED         = "repair.started"
    REPAIR_SUCCEEDED       = "repair.succeeded"
    REPAIR_FAILED          = "repair.failed"
    REPAIR_ESCALATED       = "repair.escalated"
    REPAIR_LOOP_DETECTED   = "repair.loop_detected"

    # Contract lifecycle
    CONTRACT_EMITTED       = "contract.emitted"
    CONTRACT_PROPAGATED    = "contract.propagated"
    CONTRACT_INVALIDATED   = "contract.invalidated"

    # Checkpoint
    CHECKPOINT_SAVED       = "checkpoint.saved"
    CHECKPOINT_RESTORED    = "checkpoint.restored"
