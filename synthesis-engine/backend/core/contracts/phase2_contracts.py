"""
core.contracts.phase2_contracts
================================
Phase 2 output contract: ExecutableSystemBlueprint

Compiler analogy: Semantic Analysis + IR Optimization + Code Layout pass.
  Input  → ValidatedSemanticIR
  Output → ExecutableSystemBlueprint

What this contract represents:
    The ExecutableSystemBlueprint is the system's architectural plan.
    It translates the WHAT (semantic IR) into the HOW (architecture).

    Think of it as the compiler's optimized IR after:
    - type checking     → data relationships resolved
    - scope analysis    → service boundaries determined
    - layout            → API topology planned, runtime composition decided

    Key insight: the blueprint is NOT code and NOT yet schemas.
    It is a typed, graph-linked architectural specification that
    Phase 3 generators consume to produce concrete schemas.

How it supports compiler-style orchestration:
    1. ServiceDefinition decomposes the monolithic IR into bounded contexts.
       Each service has its own dependency_graph, enabling Phase 3 to
       generate schemas per-service in parallel.
    2. consistency_graph is the global constraint graph: any change to
       an entity that affects multiple services gets propagated as
       dirty_node_ids to all affected service generators.
    3. runtime_composition_plan decides early what will be interpreted
       vs. compiled, so Phase 4 knows which runtimes to spin up.
    4. The Blueprint carries the full architecture rationale, making
       every decision explainable through dependency_reasoning.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from .base import DependencyGraph, PhaseContract, SynthesisNode
from .enums import ArchitecturePattern, DomainType, GenerationMode
from .primitives import (
    APIEndpointDefinition,
    ConstraintDefinition,
    EntityDefinition,
    EventDefinition,
    FeatureDefinition,
    PermissionDefinition,
    RelationshipDefinition,
    RoleDefinition,
    WorkflowDefinition,
)


# ---------------------------------------------------------------------------
# Service / Bounded Context
# ---------------------------------------------------------------------------

class ServiceDefinition(SynthesisNode):
    """
    A bounded context or service in the target architecture.

    For MONOLITH / MODULAR_MONOLITH: services are logical modules.
    For MICROSERVICE: services map to independently deployable units.
    For EVENT_DRIVEN: services communicate exclusively via events.

    Each service owns a slice of entities, features, and workflows.
    The System Boundary Decomposer ensures no entity is split
    across services — it always belongs to exactly one service
    (the aggregate root pattern).
    """
    name:              str
    description:       Optional[str]           = None
    entities:          List[str]               = Field(default_factory=list)   # entity names
    features:          List[str]               = Field(default_factory=list)   # feature names
    workflows:         List[str]               = Field(default_factory=list)   # workflow names
    exposes_api:       bool                    = True
    has_own_db:        bool                    = False    # True for MICROSERVICE pattern
    dependency_graph:  DependencyGraph         = Field(default_factory=DependencyGraph)
    generation_mode:   GenerationMode          = GenerationMode.HYBRID


# ---------------------------------------------------------------------------
# API Topology
# ---------------------------------------------------------------------------

class APIGroupDefinition(SynthesisNode):
    """
    A logical grouping of related API endpoints (≈ router/controller).

    Groups map to FastAPI routers. Each group owns a set of endpoints
    and is protected by a common authentication strategy.
    The API Topology Constructor ensures every entity has at least
    one CRUD group unless explicitly excluded.
    """
    name:             str
    prefix:           str             # URL prefix, e.g. "/api/v1/orders"
    description:      Optional[str]  = None
    entity_context:   Optional[str]  = None
    endpoints:        List[APIEndpointDefinition] = Field(default_factory=list)
    tags:             List[str]      = Field(default_factory=list)


class APITopologySpec(SynthesisNode):
    """
    The complete API surface plan for the application.

    Consumed by Phase 3 APIContractSynthesizer to produce an
    OpenAPI-compatible contract. Also consumed by Phase 4 APIRuntime
    to dynamically mount FastAPI routes.
    """
    api_version:    str                   = "v1"
    base_path:      str                   = "/api/v1"
    groups:         List[APIGroupDefinition] = Field(default_factory=list)
    global_auth:    bool                  = True
    cors_origins:   List[str]             = Field(default_factory=list)
    rate_limiting:  bool                  = False


# ---------------------------------------------------------------------------
# RBAC Architecture
# ---------------------------------------------------------------------------

class RBACArchitectureSpec(SynthesisNode):
    """
    The complete RBAC policy architecture.

    roles:              all roles with their permission sets
    resource_guards:    maps entity names to the roles that can access them
    feature_guards:     maps feature names to required roles
    permission_matrix:  role × resource × action matrix (for UI rendering)

    The RBACValidator checks this spec for:
    - privilege escalation paths (role A inherits from role B which has
      permissions that exceed role A's intended scope)
    - orphaned permissions (permissions referenced in feature_guards but
      not defined in any role)
    - missing default role (every system must have at least one default role)
    """
    roles:              List[RoleDefinition]       = Field(default_factory=list)
    resource_guards:    Dict[str, List[str]]       = Field(
        default_factory=dict,
        description="entity_name → [role_names_that_can_access]",
    )
    feature_guards:     Dict[str, List[str]]       = Field(
        default_factory=dict,
        description="feature_name → [required_role_names]",
    )
    permission_matrix:  Dict[str, Dict[str, List[str]]] = Field(
        default_factory=dict,
        description="role_name → resource_name → [allowed_actions]",
    )
    default_role:       Optional[str]              = None


# ---------------------------------------------------------------------------
# Data Relationship Architecture
# ---------------------------------------------------------------------------

class DataRelationshipSpec(SynthesisNode):
    """
    The complete data relationship architecture.

    Consumed by Phase 3 DBSchemaSynthesizer to generate:
    - foreign key columns
    - join tables (for M:M relationships)
    - SQLAlchemy relationship() declarations

    The DataRelationshipSynthesizer validates that every relationship
    references entities that exist in the IR, preventing dangling FKs.
    """
    entities:      List[EntityDefinition]       = Field(default_factory=list)
    relationships: List[RelationshipDefinition] = Field(default_factory=list)
    constraints:   List[ConstraintDefinition]   = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Workflow Architecture
# ---------------------------------------------------------------------------

class WorkflowArchitectureSpec(SynthesisNode):
    """
    The complete workflow architecture across all features.

    Includes the event topology that connects workflows to each other
    via the event bus: event_routing maps event names to the workflow
    names that listen for them.
    """
    workflows:     List[WorkflowDefinition] = Field(default_factory=list)
    events:        List[EventDefinition]    = Field(default_factory=list)
    event_routing: Dict[str, List[str]]    = Field(
        default_factory=dict,
        description="event_name → [workflow_names_that_listen]",
    )


# ---------------------------------------------------------------------------
# Runtime Composition Plan
# ---------------------------------------------------------------------------

class RuntimeComponentSpec(SynthesisNode):
    """
    Specification for a single runtime component in Phase 4.

    generation_mode decides whether this component runs interpreted
    (the runtime reads its contract spec directly) or compiled
    (static artefacts are generated for it).

    dependencies lists other RuntimeComponentSpec node_ids that must
    be initialized before this component starts.
    """
    component_type: str               # "db" | "api" | "ui" | "workflow" | "rbac"
    component_name: str
    generation_mode: GenerationMode   = GenerationMode.INTERPRETED
    dependencies:   List[UUID]        = Field(default_factory=list)
    config:         Dict[str, Any]    = Field(default_factory=dict)


class RuntimeCompositionPlan(SynthesisNode):
    """
    The complete plan for how Phase 4 assembles the live application.

    execution_order is the topologically sorted list of
    RuntimeComponentSpec node_ids. The DynamicRuntimeAssemblyPlanner
    initializes components in this exact order.
    """
    components:      List[RuntimeComponentSpec] = Field(default_factory=list)
    execution_order: List[UUID]                 = Field(default_factory=list)
    is_hot_reload:   bool                       = True    # allow runtime patching


# ---------------------------------------------------------------------------
# Consistency Graph
# ---------------------------------------------------------------------------

class ConsistencyConstraint(SynthesisNode):
    """
    A cross-system consistency rule that must hold across services.

    For example: "The 'status' field on Order must always have a
    corresponding WorkflowState in the OrderWorkflow."

    These are checked by the ArchitectureValidationLayer before
    the Blueprint is emitted.
    """
    description:      str
    source_service:   str
    target_service:   str
    constraint_type:  str               # "data_sync" | "event_contract" | "rbac_boundary"
    expression:       Optional[str]    = None


# ---------------------------------------------------------------------------
# Architecture Rationale
# ---------------------------------------------------------------------------

class ArchitectureDecision(SynthesisNode):
    """
    A single architectural decision with its reasoning.

    Captures WHY a decision was made (not just what), making the
    Blueprint self-documenting. Used by:
    - The API observability endpoint to explain the generated architecture
    - The repair system to understand which decisions are load-bearing
      (decisions marked is_load_bearing cannot be changed without
      full blueprint regeneration)
    """
    decision_id:      str
    title:            str
    description:      str
    rationale:        str
    alternatives:     List[str]     = Field(default_factory=list)
    is_load_bearing:  bool          = False
    affects_services: List[str]     = Field(default_factory=list)


# ---------------------------------------------------------------------------
# ExecutableSystemBlueprint — Phase 2 Output Contract
# ---------------------------------------------------------------------------

class ExecutableSystemBlueprint(PhaseContract):
    """
    The complete architectural plan for the application.

    This is the ONLY output of Phase 2 and the ONLY input to Phase 3.
    It is 'executable' in the sense that Phase 3 generators can
    mechanically produce schemas from it without further LLM calls
    (for well-formed blueprints).

    Structure:

      architecture_pattern  → what structural style to use
      services              → bounded context decomposition
      api_topology          → REST surface area plan
      rbac_architecture     → role/permission policy
      data_relationships    → entity relationship model
      workflow_architecture → FSM and event topology
      runtime_composition   → what runs where in Phase 4
      consistency_graph     → cross-service constraints
      decisions             → auditable architecture decisions

    Compiler analogy:
      services              ≈ compilation units / translation units
      api_topology          ≈ exported symbol table
      rbac_architecture     ≈ visibility / linkage specifications
      data_relationships    ≈ struct layout / memory model
      runtime_composition   ≈ linker script
      consistency_graph     ≈ link-time constraints
    """
    phase: str = "phase2"

    # Architecture selection
    architecture_pattern:   ArchitecturePattern  = ArchitecturePattern.MODULAR_MONOLITH
    domain:                 DomainType           = DomainType.CUSTOM
    architecture_rationale: Optional[str]        = None

    # Core architectural components
    services:               List[ServiceDefinition]      = Field(default_factory=list)
    api_topology:           APITopologySpec              = Field(default_factory=APITopologySpec)
    rbac_architecture:      RBACArchitectureSpec         = Field(default_factory=RBACArchitectureSpec)
    data_relationships:     DataRelationshipSpec         = Field(default_factory=DataRelationshipSpec)
    workflow_architecture:  WorkflowArchitectureSpec     = Field(default_factory=WorkflowArchitectureSpec)
    runtime_composition:    RuntimeCompositionPlan       = Field(default_factory=RuntimeCompositionPlan)

    # Cross-system consistency
    consistency_graph:      DependencyGraph              = Field(default_factory=DependencyGraph)
    consistency_constraints: List[ConsistencyConstraint] = Field(default_factory=list)

    # Audit trail
    decisions:              List[ArchitectureDecision]   = Field(default_factory=list)

    # Quality metrics
    decomposition_coverage: float = Field(ge=0.0, le=1.0, default=0.0,
                                          description="Fraction of IR entities covered by services.")
    rbac_coverage:          float = Field(ge=0.0, le=1.0, default=0.0,
                                          description="Fraction of features with RBAC guards.")
    api_coverage:           float = Field(ge=0.0, le=1.0, default=0.0,
                                          description="Fraction of entities with API endpoints.")

    # Convenience accessors
    def get_service_by_name(self, name: str) -> Optional[ServiceDefinition]:
        return next((s for s in self.services if s.name == name), None)

    def get_all_entities(self) -> List[EntityDefinition]:
        return self.data_relationships.entities

    def get_all_workflows(self) -> List[WorkflowDefinition]:
        return self.workflow_architecture.workflows

    def get_all_roles(self) -> List[RoleDefinition]:
        return self.rbac_architecture.roles

    def service_names(self) -> List[str]:
        return [s.name for s in self.services]
