"""
core.contracts.enums
====================
All enumerated types shared across the synthesis engine.

Design principle:
    Enums are the compile-time constants of the type system.
    They constrain the value space of contract fields so that
    LLM outputs cannot produce unrecognized states. Every enum
    value is a valid symbol in the synthesis grammar.

    str-based enums are used so that all contracts serialize to
    JSON without custom encoders, satisfying deterministic output.
"""

from enum import Enum


# ---------------------------------------------------------------------------
# Execution / Node Lifecycle
# ---------------------------------------------------------------------------

class PhaseStatus(str, Enum):
    """Lifecycle status of a single compiler phase."""
    PENDING    = "pending"
    RUNNING    = "running"
    COMPLETED  = "completed"
    FAILED     = "failed"
    REPAIRING  = "repairing"
    SKIPPED    = "skipped"


class NodeStatus(str, Enum):
    """
    Lifecycle status of a single SynthesisNode.

    Nodes start UNRESOLVED and progress through RESOLVED.
    If validation fails they become INVALID and enter REPAIRING.
    After successful repair they become REPAIRED (not RESOLVED,
    so the audit trail is preserved).
    """
    UNRESOLVED = "unresolved"
    RESOLVED   = "resolved"
    INVALID    = "invalid"
    REPAIRING  = "repairing"
    REPAIRED   = "repaired"
    SKIPPED    = "skipped"


# ---------------------------------------------------------------------------
# Type System
# ---------------------------------------------------------------------------

class FieldType(str, Enum):
    """
    Canonical field types used across the entire type system.
    Every DB column, API field, and UI input resolves to one of these.
    This is the leaf node of the canonical type tree.
    """
    STRING    = "string"
    INTEGER   = "integer"
    FLOAT     = "float"
    BOOLEAN   = "boolean"
    DATETIME  = "datetime"
    DATE      = "date"
    UUID      = "uuid"
    EMAIL     = "email"
    URL       = "url"
    JSON      = "json"
    ENUM      = "enum"
    REFERENCE = "reference"   # foreign-key reference to another entity
    LIST      = "list"        # homogeneous list
    MAP       = "map"         # key-value map


class Cardinality(str, Enum):
    """Relationship cardinality between two entities."""
    ONE_TO_ONE   = "one_to_one"
    ONE_TO_MANY  = "one_to_many"
    MANY_TO_ONE  = "many_to_one"
    MANY_TO_MANY = "many_to_many"


# ---------------------------------------------------------------------------
# Architecture
# ---------------------------------------------------------------------------

class ArchitecturePattern(str, Enum):
    """
    High-level structural pattern chosen by the Architectural Reasoning Engine.
    Drives service decomposition and runtime composition planning.
    """
    MONOLITH         = "monolith"
    MODULAR_MONOLITH = "modular_monolith"
    MICROSERVICE     = "microservice"
    EVENT_DRIVEN     = "event_driven"
    SERVERLESS       = "serverless"
    HYBRID           = "hybrid"


class DomainType(str, Enum):
    """Application domain identified by the Intent Domain Classifier."""
    CRM         = "crm"
    ECOMMERCE   = "ecommerce"
    SAAS        = "saas"
    ANALYTICS   = "analytics"
    MARKETPLACE = "marketplace"
    HEALTHCARE  = "healthcare"
    FINTECH     = "fintech"
    LOGISTICS   = "logistics"
    EDUCATION   = "education"
    CUSTOM      = "custom"


class GenerationMode(str, Enum):
    """
    Execution mode for a system component.

    INTERPRETED: the runtime executes the contract spec directly —
                 no code is emitted. Preferred for maximum hot-reload.
    COMPILED:    static artefacts (SQL DDL, Python modules) are emitted
                 for performance-critical paths.
    HYBRID:      default — most logic interpreted, hot paths compiled.
    """
    INTERPRETED = "interpreted"
    COMPILED    = "compiled"
    HYBRID      = "hybrid"


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

class HTTPMethod(str, Enum):
    GET    = "GET"
    POST   = "POST"
    PUT    = "PUT"
    PATCH  = "PATCH"
    DELETE = "DELETE"


class AuthStrategy(str, Enum):
    NONE    = "none"
    BEARER  = "bearer"
    API_KEY = "api_key"
    OAUTH2  = "oauth2"
    SESSION = "session"


# ---------------------------------------------------------------------------
# Workflow / FSM
# ---------------------------------------------------------------------------

class WorkflowStateType(str, Enum):
    INITIAL      = "initial"
    INTERMEDIATE = "intermediate"
    FINAL        = "final"
    ERROR        = "error"


# ---------------------------------------------------------------------------
# Dependency Graph
# ---------------------------------------------------------------------------

class EdgeType(str, Enum):
    """
    Semantic type of an edge in any dependency graph.
    Edge type determines change propagation semantics:
    - DEPENDS_ON  → downstream must re-validate if upstream changes
    - PRODUCES    → upstream emits a contract consumed by downstream
    - VALIDATES   → validation node checks a target node
    - REPAIRS     → repair agent targets a node
    - TRIGGERS    → event drives a workflow transition
    """
    DEPENDS_ON = "depends_on"
    PRODUCES   = "produces"
    VALIDATES  = "validates"
    REPAIRS    = "repairs"
    TRIGGERS   = "triggers"


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

class ValidationSeverity(str, Enum):
    """Severity level of a validation violation."""
    ERROR   = "error"    # must be fixed before phase can advance
    WARNING = "warning"  # can advance but flagged for review
    INFO    = "info"     # informational — no action required


class ValidatorType(str, Enum):
    """Category of validator that produced a violation."""
    STRUCTURAL  = "structural"    # shape, required fields, types
    SEMANTIC    = "semantic"      # meaning, ontology alignment
    DEPENDENCY  = "dependency"    # cross-node, cross-contract deps
    RUNTIME     = "runtime"       # executability constraints
    RBAC        = "rbac"          # role/permission integrity
    WORKFLOW    = "workflow"      # FSM reachability, deadlock
    CONTRACT    = "contract"      # cross-contract compatibility


# ---------------------------------------------------------------------------
# Repair
# ---------------------------------------------------------------------------

class RepairStrategy(str, Enum):
    """
    Strategy selected by the Repair Orchestrator.

    RETRY:      re-run the same prompt with the same context.
    REPHRASE:   inject the validation error into the prompt and retry.
    DECOMPOSE:  break the failing node into smaller sub-nodes and
                regenerate each independently.
    FALLBACK:   use a safe default value for the broken field.
    ESCALATE:   mark the node as requiring human review.
    """
    RETRY     = "retry"
    REPHRASE  = "rephrase"
    DECOMPOSE = "decompose"
    FALLBACK  = "fallback"
    ESCALATE  = "escalate"


class RepairScope(str, Enum):
    """How much of the graph the repair touches."""
    NODE     = "node"       # single node only
    SUBTREE  = "subtree"    # node + all downstream dependents
    PHASE    = "phase"      # entire phase re-runs
    FULL     = "full"       # full pipeline restart (last resort)


# ---------------------------------------------------------------------------
# Runtime
# ---------------------------------------------------------------------------

class RuntimeStatus(str, Enum):
    """Live status of a runtime module inside the Runtime Execution Engine."""
    INITIALIZING = "initializing"
    READY        = "ready"
    RUNNING      = "running"
    DEGRADED     = "degraded"
    FAILED       = "failed"
    HEALING      = "healing"


class RuntimeNodeType(str, Enum):
    """Category of a runtime node in the unified execution graph."""
    DB_RUNTIME       = "db_runtime"
    API_RUNTIME      = "api_runtime"
    UI_RUNTIME       = "ui_runtime"
    WORKFLOW_RUNTIME = "workflow_runtime"
    RBAC_RUNTIME     = "rbac_runtime"
    EVENT_BUS        = "event_bus"
    ORCHESTRATOR     = "orchestrator"
