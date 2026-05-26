"""
core.contracts.primitives
=========================
Shared atomic types used across ALL four synthesis phases.

Design philosophy:
    Primitives are the atoms of the synthesis type system.
    They are defined ONCE here and referenced by all phase contracts.
    This eliminates type drift — a FieldDefinition in Phase 1 is the
    same FieldDefinition in Phase 3's DB schema.

    All primitives inherit from SynthesisNode so they:
      • carry a stable node_id for graph addressing
      • can be individually targeted for selective repair
      • propagate dependency changes to downstream consumers

Primitive hierarchy:
    FieldDefinition          — leaf: a single typed field
    EntityDefinition         — a collection of fields (≈ table / class)
    RelationshipDefinition   — typed link between two entities
    WorkflowDefinition       — FSM: states + transitions
      └── WorkflowState
      └── WorkflowTransition
    RoleDefinition           — RBAC role with permissions
      └── PermissionDefinition
    EventDefinition          — event-bus event with payload schema
    APIEndpointDefinition    — a single REST endpoint
    FeatureDefinition        — user-facing capability
    ConstraintDefinition     — business rule or system invariant
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field, field_validator

from .base import SynthesisNode
from .enums import (
    AuthStrategy,
    Cardinality,
    FieldType,
    HTTPMethod,
    WorkflowStateType,
)


# ---------------------------------------------------------------------------
# Field System
# ---------------------------------------------------------------------------

class FieldConstraint(SynthesisNode):
    """
    Value-level constraints on a FieldDefinition.

    Inherited by DBSchemaSynthesizer (→ CHECK constraints / column options)
    and UISchemaSynthesizer (→ form validation rules).
    Having a single FieldConstraint definition prevents constraint drift
    between the DB and UI layers.
    """
    required:       bool              = True
    unique:         bool              = False
    indexed:        bool              = False
    min_length:     Optional[int]     = Field(default=None, ge=0)
    max_length:     Optional[int]     = Field(default=None, ge=1)
    min_value:      Optional[float]   = None
    max_value:      Optional[float]   = None
    pattern:        Optional[str]     = None     # regex pattern for string fields
    default_value:  Optional[Any]     = None
    allowed_values: List[Any]         = Field(
        default_factory=list,
        description="For ENUM fields: the permitted discrete values.",
    )

    @field_validator("max_length")
    @classmethod
    def max_ge_min(cls, v: Optional[int], info: Any) -> Optional[int]:
        min_l = info.data.get("min_length")
        if v is not None and min_l is not None and v < min_l:
            raise ValueError("max_length must be >= min_length")
        return v


class FieldDefinition(SynthesisNode):
    """
    The atom of the synthesis type system — a single typed field.

    FieldDefinition is consumed by:
    - Phase 2 EntitySynthesizer     → entity schema composition
    - Phase 3 DBSchemaSynthesizer   → column definition
    - Phase 3 APIContractSynthesizer → request/response property
    - Phase 3 UISchemaSynthesizer   → form input definition

    The same FieldDefinition node_id is referenced across all three
    Phase 3 generators, so a change in one field triggers re-validation
    in all three consumers via the dependency graph.
    """
    name:              str
    label:             str                  # human-readable display label
    field_type:        FieldType
    description:       Optional[str]        = None
    constraints:       FieldConstraint      = Field(default_factory=FieldConstraint)

    # For REFERENCE fields
    references_entity: Optional[str]        = None   # entity name the FK points to
    on_delete:         Optional[str]        = None   # "cascade" | "restrict" | "set_null"

    # For ENUM fields
    enum_values:       List[str]            = Field(default_factory=list)

    # For LIST / MAP fields
    item_type:         Optional[FieldType]  = None
    value_type:        Optional[FieldType]  = None   # MAP value type

    # Display / UI hints
    is_searchable:     bool                 = False
    is_filterable:     bool                 = False
    is_sortable:       bool                 = False
    display_order:     int                  = 0


# ---------------------------------------------------------------------------
# Entity System
# ---------------------------------------------------------------------------

class EntityDefinition(SynthesisNode):
    """
    A semantic entity — the core unit of the domain model.

    Equivalent to a database table, an ORM model class, and a UI
    resource simultaneously. One EntityDefinition drives all three.

    plural_name is used by the APITopologyConstructor to generate
    RESTful route paths (/orders, /customers, etc.)
    """
    name:          str
    label:         str
    plural_name:   str
    description:   Optional[str]         = None
    fields:        List[FieldDefinition] = Field(default_factory=list)

    # Table-level options
    soft_delete:   bool = False    # adds deleted_at column instead of hard delete
    has_timestamps: bool = True    # adds created_at, updated_at
    has_uuid_pk:   bool = True     # UUID primary key (vs. integer auto-increment)
    is_abstract:   bool = False    # abstract base entity — not directly instantiated

    # API surface control
    expose_via_api: bool = True
    searchable:     bool = False


class RelationshipDefinition(SynthesisNode):
    """
    A typed relationship between two EntityDefinitions.

    RelationshipDefinitions drive:
    - Phase 3 DBSchemaSynthesizer   → foreign key columns + join tables
    - Phase 3 APIContractSynthesizer → nested resource routes
    - Phase 3 UISchemaSynthesizer   → relationship pickers in forms
    - Phase 4 DBRuntime             → SQLAlchemy relationship() declarations
    """
    source_entity:     str
    target_entity:     str
    cardinality:       Cardinality
    relationship_name: str              # attribute name on source (e.g. "orders")
    inverse_name:      Optional[str]    = None   # attribute on target (e.g. "customer")
    description:       Optional[str]   = None
    cascade_delete:    bool            = False
    is_required:       bool            = False   # source must always have this relation


# ---------------------------------------------------------------------------
# Workflow / FSM System
# ---------------------------------------------------------------------------

class WorkflowState(SynthesisNode):
    """
    A single state in a workflow Finite State Machine.

    on_enter_actions / on_exit_actions reference ActionDefinition IDs
    that the Workflow Runtime executes as hooks. They are string IDs
    (not inlined objects) to avoid circular dependencies in the graph.
    """
    state_id:          str
    name:              str
    state_type:        WorkflowStateType
    description:       Optional[str]  = None
    on_enter_actions:  List[str]      = Field(default_factory=list)   # action IDs
    on_exit_actions:   List[str]      = Field(default_factory=list)


class WorkflowTransition(SynthesisNode):
    """
    A guarded transition between two WorkflowStates.

    trigger:   the event name that causes the transition.
    guard:     an expression that must evaluate to True for the
               transition to fire. Evaluated at runtime by the
               Workflow Runtime's condition engine.
    actions:   ordered list of action IDs executed atomically
               when the transition fires.
    """
    transition_id: str
    from_state:    str
    to_state:      str
    trigger:       str
    guard:         Optional[str]   = None
    actions:       List[str]       = Field(default_factory=list)
    priority:      int             = Field(default=0, ge=0)   # used when multiple transitions share a trigger


class WorkflowDefinition(SynthesisNode):
    """
    A complete FSM-based workflow for a feature or process.

    entity_context ties the workflow to a domain entity so the
    Workflow Runtime can bind state transitions to entity records.

    initial_state and terminal_states are validated by the
    WorkflowValidator for reachability and deadlock detection.
    """
    name:             str
    description:      Optional[str]          = None
    entity_context:   Optional[str]          = None     # entity this workflow operates on
    states:           List[WorkflowState]    = Field(default_factory=list)
    transitions:      List[WorkflowTransition] = Field(default_factory=list)
    initial_state:    str
    terminal_states:  List[str]              = Field(default_factory=list)
    is_async:         bool                   = False    # whether this workflow runs asynchronously


# ---------------------------------------------------------------------------
# RBAC System
# ---------------------------------------------------------------------------

class PermissionDefinition(SynthesisNode):
    """
    A single permission: a specific action on a specific resource.

    conditions encodes attribute-based access control (ABAC) rules,
    e.g. {"owner": True} means the actor must own the resource.
    This allows fine-grained policy without a separate ABAC system.
    """
    permission_id: str
    action:        str               # "create" | "read" | "update" | "delete" | custom
    resource:      str               # entity name, "*" for wildcard
    conditions:    Dict[str, Any]    = Field(default_factory=dict)
    description:   Optional[str]    = None


class RoleDefinition(SynthesisNode):
    """
    A role in the RBAC system — a named collection of permissions.

    inherits_from enables role hierarchies. The RBAC Runtime resolves
    inherited permissions at startup (not at every request) for performance.
    is_system_role flags roles that cannot be modified or deleted
    through the runtime API.
    """
    name:          str
    label:         str
    description:   Optional[str]             = None
    permissions:   List[PermissionDefinition] = Field(default_factory=list)
    inherits_from: List[str]                  = Field(default_factory=list)   # role names
    is_system_role: bool                      = False
    is_default:    bool                       = False   # assigned to new users automatically


# ---------------------------------------------------------------------------
# Event System
# ---------------------------------------------------------------------------

class EventDefinition(SynthesisNode):
    """
    A typed event in the system event bus.

    payload_schema is a JSON Schema fragment used by:
    - Phase 3 WorkflowContractSynthesizer → transition trigger validation
    - Phase 4 EventBus                     → runtime payload validation

    triggers_workflows lists WorkflowDefinition names that listen
    for this event as a trigger.
    """
    event_id:           str
    name:               str
    description:        Optional[str]   = None
    payload_schema:     Dict[str, Any]  = Field(default_factory=dict)
    source_entity:      Optional[str]   = None
    triggers_workflows: List[str]       = Field(default_factory=list)
    is_system_event:    bool            = False   # emitted by the platform, not user logic


# ---------------------------------------------------------------------------
# API System
# ---------------------------------------------------------------------------

class APIEndpointDefinition(SynthesisNode):
    """
    A single REST API endpoint.

    required_permissions is a list of PermissionDefinition IDs checked
    by the RBAC Runtime middleware on every request.
    The APIValidator checks that every required_permission ID exists
    in the RBAC contract to prevent broken permission references.
    """
    endpoint_id:           str
    path:                  str
    method:                HTTPMethod
    summary:               str
    description:           Optional[str]     = None
    entity_context:        Optional[str]     = None     # entity this endpoint operates on
    auth_required:         bool              = True
    auth_strategy:         AuthStrategy      = AuthStrategy.BEARER
    required_permissions:  List[str]         = Field(default_factory=list)
    request_body_schema:   Optional[Dict[str, Any]] = None
    response_schema:       Optional[Dict[str, Any]] = None
    query_params:          List[str]         = Field(default_factory=list)
    path_params:           List[str]         = Field(default_factory=list)
    is_paginated:          bool              = False
    rate_limit_per_minute: Optional[int]     = None


# ---------------------------------------------------------------------------
# Feature System
# ---------------------------------------------------------------------------

class FeatureDefinition(SynthesisNode):
    """
    A product feature — a user-facing capability of the application.

    Features are the semantic bridge between user intent (Phase 1)
    and architectural constructs (Phase 2). A feature owns:
    - entity_contexts → which entities it reads/writes
    - workflows       → the processes it orchestrates
    - events          → the events it emits or consumes
    - required_roles  → who can access it

    This ownership relationship is captured in the dependency graph
    so that modifying a feature's required_roles automatically
    propagates re-validation to the RBAC contract in Phase 3.
    """
    name:             str
    description:      Optional[str]  = None
    entity_contexts:  List[str]      = Field(default_factory=list)
    workflows:        List[str]      = Field(default_factory=list)
    events:           List[str]      = Field(default_factory=list)
    required_roles:   List[str]      = Field(default_factory=list)
    is_core:          bool           = False   # core features cannot be disabled at runtime
    priority:         int            = Field(default=0, ge=0)


# ---------------------------------------------------------------------------
# Constraint System
# ---------------------------------------------------------------------------

class ConstraintDefinition(SynthesisNode):
    """
    A business rule, system invariant, or SLA constraint.

    constraint_type categorizes the rule:
    - "uniqueness"       → composite unique constraint
    - "referential"      → foreign key integrity rule
    - "business_rule"    → domain-specific invariant (e.g. "order total > 0")
    - "sla"              → performance/availability requirement
    - "invariant"        → always-true system property

    expression is a human-readable form of the rule. The Constraint
    Synthesizer later translates this into a machine-checkable form.

    affected_entities drives dependency graph edges: if an entity in
    affected_entities changes, this constraint is re-validated.
    """
    constraint_id:     str
    name:              str
    description:       str
    constraint_type:   str
    expression:        Optional[str]   = None
    affected_entities: List[str]       = Field(default_factory=list)
    affected_features: List[str]       = Field(default_factory=list)
    is_hard:           bool            = True    # hard=must pass; soft=warn only
    enforcement_layer: str             = "db"    # "db" | "api" | "runtime" | "all"


# ---------------------------------------------------------------------------
# Assumption System
# ---------------------------------------------------------------------------

class AssumptionRecord(SynthesisNode):
    """
    A single assumption made by the Assumption Inference Layer.

    When Phase 1 encounters an ambiguous or underspecified requirement,
    it records the assumption it made so that:
    - The user can review and override assumptions
    - Downstream phases know which outputs are inferred vs. explicit
    - The repair system can target assumption-derived nodes first
      when a user correction arrives
    """
    assumption_id:    str
    field:            str             # the IR field that was inferred
    assumed_value:    Any
    confidence:       float           = Field(ge=0.0, le=1.0)
    rationale:        str
    overridable:      bool            = True
    affects_nodes:    List[UUID]      = Field(default_factory=list)


class AmbiguityRecord(SynthesisNode):
    """
    A detected ambiguity in the user's intent.

    When the Semantic Understanding Engine cannot resolve an ambiguity
    with sufficient confidence, it records it here so that:
    - The API layer can surface it to the user for clarification
    - The Phase 1 repair loop can re-run with the resolved input
    - Downstream phases know which outputs carry unresolved ambiguity
    """
    ambiguity_id:     str
    description:      str
    location:         str             # where in the input the ambiguity was found
    candidate_values: List[Any]       = Field(default_factory=list)
    chosen_value:     Optional[Any]   = None
    resolution_note:  Optional[str]   = None
    requires_human:   bool            = False
