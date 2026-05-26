"""
core.contracts
==============
The typed contract system for the AI-Native Software Synthesis Engine.

Import hierarchy (dependency order — no circular imports):
    enums        ← no dependencies
    base         ← enums
    primitives   ← base, enums
    phase1       ← base, enums, primitives
    phase2       ← base, enums, primitives
    phase3       ← base, enums, primitives
    phase4       ← base, enums
    validation   ← base, enums
    repair       ← base, enums

Public surface — import from here, not from sub-modules:
    from core.contracts import (
        # Entry point
        UserPrompt,

        # Phase outputs (compiler IRs)
        ValidatedSemanticIR,
        ExecutableSystemBlueprint,
        ExecutableAppSpec,
        RuntimeGraph,

        # Cross-cutting
        ValidationReport,
        ValidationViolation,
        RepairInstruction,
        RepairTarget,
        RepairResult,
        RepairHistory,

        # Base abstractions
        SynthesisNode,
        PhaseContract,
        DependencyGraph,
        DependencyEdge,

        # Primitives
        EntityDefinition,
        FieldDefinition,
        WorkflowDefinition,
        RoleDefinition,
        PermissionDefinition,
        EventDefinition,
        FeatureDefinition,
        ConstraintDefinition,

        # Enums
        PhaseStatus, NodeStatus, FieldType, ...
    )
"""

# ── Enums (no dependencies) ────────────────────────────────────────────────
from .enums import (
    ArchitecturePattern,
    AuthStrategy,
    Cardinality,
    DomainType,
    EdgeType,
    FieldType,
    GenerationMode,
    HTTPMethod,
    NodeStatus,
    PhaseStatus,
    RepairScope,
    RepairStrategy,
    RuntimeNodeType,
    RuntimeStatus,
    ValidatorType,
    ValidationSeverity,
    WorkflowStateType,
)

# ── Base abstractions ──────────────────────────────────────────────────────
from .base import (
    DependencyEdge,
    DependencyGraph,
    PhaseContract,
    SynthesisMetadata,
    SynthesisNode,
    UserPrompt,
)

# ── Shared primitives ──────────────────────────────────────────────────────
from .primitives import (
    AmbiguityRecord,
    APIEndpointDefinition,
    AssumptionRecord,
    ConstraintDefinition,
    EntityDefinition,
    EventDefinition,
    FeatureDefinition,
    FieldConstraint,
    FieldDefinition,
    PermissionDefinition,
    RelationshipDefinition,
    RoleDefinition,
    WorkflowDefinition,
    WorkflowState,
    WorkflowTransition,
)

# ── Phase 1 contracts ──────────────────────────────────────────────────────
from .phase1_contracts import (
    AgentExtractionResult,
    ConstraintAgentOutput,
    EntityAgentOutput,
    FeatureAgentOutput,
    RBACAgentOutput,
    ReconciliationRecord,
    ValidatedSemanticIR,
    WorkflowAgentOutput,
)

# ── Phase 2 contracts ──────────────────────────────────────────────────────
from .phase2_contracts import (
    APIGroupDefinition,
    APITopologySpec,
    ArchitectureDecision,
    ConsistencyConstraint,
    DataRelationshipSpec,
    ExecutableSystemBlueprint,
    RBACArchitectureSpec,
    RuntimeComponentSpec,
    RuntimeCompositionPlan,
    ServiceDefinition,
    WorkflowArchitectureSpec,
)

# ── Phase 3 contracts ──────────────────────────────────────────────────────
from .phase3_contracts import (
    APIContract,
    APISchemaObject,
    APISchemaProperty,
    ColumnDefinition,
    CompiledEndpoint,
    DBSchemaContract,
    EventContract,
    ExecutableAppSpec,
    PolicyRule,
    RBACContract,
    RuntimeMetadata,
    RuntimeRegistration,
    TableDefinition,
    UIComponentSpec,
    UIFieldSpec,
    UISchemaContract,
    WorkflowContract,
)

# ── Phase 4 contracts ──────────────────────────────────────────────────────
from .phase4_contracts import (
    RuntimeEdge,
    RuntimeEvent,
    RuntimeGraph,
    RuntimeNode,
    RuntimeNodeConfig,
    RuntimeSnapshot,
)

# ── Validation contracts (cross-cutting) ───────────────────────────────────
from .validation_contracts import (
    ValidationReport,
    ValidationViolation,
    ValidatorRunRecord,
)

# ── Repair contracts (cross-cutting) ───────────────────────────────────────
from .repair_contracts import (
    RepairHistory,
    RepairInstruction,
    RepairResult,
    RepairTarget,
)

__all__ = [
    # Enums
    "ArchitecturePattern", "AuthStrategy", "Cardinality", "DomainType",
    "EdgeType", "FieldType", "GenerationMode", "HTTPMethod", "NodeStatus",
    "PhaseStatus", "RepairScope", "RepairStrategy", "RuntimeNodeType",
    "RuntimeStatus", "ValidatorType", "ValidationSeverity", "WorkflowStateType",

    # Base
    "DependencyEdge", "DependencyGraph", "PhaseContract",
    "SynthesisMetadata", "SynthesisNode", "UserPrompt",

    # Primitives
    "AmbiguityRecord", "APIEndpointDefinition", "AssumptionRecord",
    "ConstraintDefinition", "EntityDefinition", "EventDefinition",
    "FeatureDefinition", "FieldConstraint", "FieldDefinition",
    "PermissionDefinition", "RelationshipDefinition", "RoleDefinition",
    "WorkflowDefinition", "WorkflowState", "WorkflowTransition",

    # Phase 1
    "AgentExtractionResult", "ConstraintAgentOutput", "EntityAgentOutput",
    "FeatureAgentOutput", "RBACAgentOutput", "ReconciliationRecord",
    "ValidatedSemanticIR", "WorkflowAgentOutput",

    # Phase 2
    "APIGroupDefinition", "APITopologySpec", "ArchitectureDecision",
    "ConsistencyConstraint", "DataRelationshipSpec", "ExecutableSystemBlueprint",
    "RBACArchitectureSpec", "RuntimeComponentSpec", "RuntimeCompositionPlan",
    "ServiceDefinition", "WorkflowArchitectureSpec",

    # Phase 3
    "APIContract", "APISchemaObject", "APISchemaProperty", "ColumnDefinition",
    "CompiledEndpoint", "DBSchemaContract", "EventContract", "ExecutableAppSpec",
    "PolicyRule", "RBACContract", "RuntimeMetadata", "RuntimeRegistration",
    "TableDefinition", "UIComponentSpec", "UIFieldSpec", "UISchemaContract",
    "WorkflowContract",

    # Phase 4
    "RuntimeEdge", "RuntimeEvent", "RuntimeGraph", "RuntimeNode",
    "RuntimeNodeConfig", "RuntimeSnapshot",

    # Validation
    "ValidationReport", "ValidationViolation", "ValidatorRunRecord",

    # Repair
    "RepairHistory", "RepairInstruction", "RepairResult", "RepairTarget",
]
