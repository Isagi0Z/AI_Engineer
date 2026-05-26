"""
core.contracts.phase3_contracts
================================
Phase 3 output contract: ExecutableAppSpec

Compiler analogy: Code Generation pass — but generating SCHEMAS, not code.
  Input  → ExecutableSystemBlueprint
  Output → ExecutableAppSpec

What this contract represents:
    The ExecutableAppSpec is the machine-executable specification of the
    entire application. It is the output of the "compiler backend":

    - DBSchemaContract       ≈ compiled data segment layout
    - APIContract            ≈ exported interface (ABI)
    - UISchemaContract       ≈ presentation layer bytecode
    - RBACContract           ≈ access control list (ACL) table
    - WorkflowContract       ≈ executable control flow graph
    - EventContract          ≈ message bus schema
    - RuntimeMetadata        ≈ loader / linker metadata

    CRITICAL: The AppSpec drives runtime interpretation directly.
    Phase 4 does NOT generate any Python or React code from this.
    Instead, the runtimes READ this spec and execute it dynamically.
    This is the "runtime interpreter" model described in the architecture.

How it supports compiler-style orchestration:
    1. Each sub-contract (DB, API, UI, RBAC, Workflow) is a SynthesisNode
       with its own node_id. If DBSchemaContract fails validation, ONLY
       the DBSchemaSynthesizer re-runs — not API, UI, or RBAC.
    2. The cross_contract_dependency_graph ensures type consistency across
       all contracts: if a field type changes in DBSchemaContract, the
       APIContract and UISchemaContract are marked dirty automatically.
    3. RuntimeMetadata registers all components with the Phase 4 runtime
       so the assembly planner knows what to initialize and in what order.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from .base import DependencyGraph, PhaseContract, SynthesisNode
from .enums import AuthStrategy, GenerationMode, HTTPMethod
from .primitives import EventDefinition, RoleDefinition, WorkflowDefinition


# ---------------------------------------------------------------------------
# DB Schema Contract
# ---------------------------------------------------------------------------

class ColumnDefinition(SynthesisNode):
    """
    A single database column — the compiled form of a FieldDefinition.

    This is distinct from FieldDefinition: FieldDefinition is semantic
    (what the field means), ColumnDefinition is physical (how it is stored).
    The DBSchemaSynthesizer translates FieldDefinition → ColumnDefinition.
    """
    column_name:   str
    sql_type:      str              # e.g. "VARCHAR(255)", "INTEGER", "TIMESTAMPTZ"
    nullable:      bool             = False
    unique:        bool             = False
    indexed:       bool             = False
    primary_key:   bool             = False
    foreign_key:   Optional[str]    = None    # "table_name.column_name"
    default:       Optional[Any]    = None
    check_expr:    Optional[str]    = None    # SQL CHECK expression


class TableDefinition(SynthesisNode):
    """
    A complete database table — the compiled form of an EntityDefinition.

    source_entity_name links back to the originating EntityDefinition
    for dependency tracking: if the entity is marked dirty, this table
    is automatically added to dirty_node_ids in the AppSpec.
    """
    table_name:         str
    source_entity_name: str
    columns:            List[ColumnDefinition]  = Field(default_factory=list)
    indexes:            List[Dict[str, Any]]    = Field(default_factory=list)
    constraints:        List[Dict[str, Any]]    = Field(default_factory=list)
    comment:            Optional[str]           = None


class DBSchemaContract(SynthesisNode):
    """
    The complete database schema for the application.

    Consumed by:
    - Phase 4 DBRuntime → registers SQLAlchemy models dynamically
    - Phase 4 DBRuntime → runs Alembic-compatible migrations on startup

    migration_strategy controls how the DBRuntime applies schema changes:
    - "auto"   → automatically apply non-destructive changes
    - "manual" → emit migration scripts for human review
    - "none"   → no automatic migrations (production safety)
    """
    tables:             List[TableDefinition]   = Field(default_factory=list)
    db_engine:          str                     = "sqlite"    # "sqlite" | "postgresql"
    migration_strategy: str                     = "auto"
    schema_version:     str                     = "1.0.0"


# ---------------------------------------------------------------------------
# API Contract
# ---------------------------------------------------------------------------

class APISchemaProperty(SynthesisNode):
    """A single property in a JSON Schema object (request/response body)."""
    property_name: str
    json_type:     str                # JSON Schema type: "string", "integer", etc.
    format:        Optional[str]      = None    # "uuid", "date-time", "email", etc.
    required:      bool               = True
    nullable:      bool               = False
    description:   Optional[str]      = None
    enum_values:   List[Any]          = Field(default_factory=list)
    ref:           Optional[str]      = None    # $ref to a schema component


class APISchemaObject(SynthesisNode):
    """A complete JSON Schema object — used as request/response body definition."""
    schema_name:  str
    properties:   List[APISchemaProperty] = Field(default_factory=list)
    required_fields: List[str]            = Field(default_factory=list)
    description:  Optional[str]           = None


class CompiledEndpoint(SynthesisNode):
    """
    A compiled API endpoint — ready for Phase 4 dynamic route mounting.

    This differs from APIEndpointDefinition (which is architectural intent).
    CompiledEndpoint has resolved all references, filled all defaults,
    and is ready for the APIRuntime to mount as a FastAPI route.
    """
    endpoint_id:          str
    path:                 str
    method:               HTTPMethod
    summary:              str
    description:          Optional[str]       = None
    tags:                 List[str]           = Field(default_factory=list)
    auth_required:        bool                = True
    auth_strategy:        AuthStrategy        = AuthStrategy.BEARER
    required_permission_ids: List[str]        = Field(default_factory=list)
    request_schema_ref:   Optional[str]       = None    # APISchemaObject name
    response_schema_ref:  Optional[str]       = None
    query_params:         List[Dict[str, Any]] = Field(default_factory=list)
    path_params:          List[Dict[str, Any]] = Field(default_factory=list)
    entity_context:       Optional[str]       = None
    is_paginated:         bool                = False


class APIContract(SynthesisNode):
    """
    The complete OpenAPI-compatible API contract.

    Consumed by:
    - Phase 4 APIRuntime → dynamically mount all routes
    - API observability endpoint → serve live OpenAPI spec

    schema_components holds reusable JSON Schema objects referenced
    by $ref in endpoint schemas — the OpenAPI "components/schemas" section.
    """
    openapi_version: str                         = "3.1.0"
    title:           str                         = ""
    description:     Optional[str]               = None
    api_version:     str                         = "1.0.0"
    base_path:       str                         = "/api/v1"
    endpoints:       List[CompiledEndpoint]      = Field(default_factory=list)
    schema_components: Dict[str, APISchemaObject] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# UI Schema Contract
# ---------------------------------------------------------------------------

class UIFieldSpec(SynthesisNode):
    """
    A single field in a UI form or display component.

    The UISchemaSynthesizer derives UIFieldSpec from FieldDefinition,
    adding display hints that have no meaning in the data layer.
    """
    field_name:      str
    label:           str
    ui_type:         str                # "text" | "number" | "select" | "date" | "checkbox" | ...
    placeholder:     Optional[str]      = None
    help_text:       Optional[str]      = None
    required:        bool               = True
    read_only:       bool               = False
    display_order:   int                = 0
    validation_rules: Dict[str, Any]   = Field(default_factory=dict)
    options:         List[Dict[str, Any]] = Field(default_factory=list)   # for select fields


class UIComponentSpec(SynthesisNode):
    """
    A UI component — a form, table, detail view, or custom widget.

    component_type determines what the UI Runtime renders:
    - "list_view"    → paginated data table
    - "detail_view"  → single-record detail page
    - "form"         → create/edit form
    - "dashboard"    → summary/analytics card
    - "kanban"       → workflow state board
    """
    component_name:  str
    component_type:  str
    entity_context:  Optional[str]      = None
    title:           str                = ""
    description:     Optional[str]      = None
    fields:          List[UIFieldSpec]  = Field(default_factory=list)
    actions:         List[str]          = Field(default_factory=list)   # action names
    required_roles:  List[str]          = Field(default_factory=list)


class UISchemaContract(SynthesisNode):
    """
    The complete UI schema — a tree of components ready for dynamic rendering.

    The UI Runtime reads this contract and renders the application's
    interface dynamically. No React code is generated — the runtime
    interprets the component tree directly.
    """
    app_name:        str                     = ""
    theme:           Dict[str, Any]          = Field(default_factory=dict)
    components:      List[UIComponentSpec]   = Field(default_factory=list)
    navigation:      List[Dict[str, Any]]    = Field(default_factory=list)
    global_layout:   Optional[Dict[str, Any]] = None


# ---------------------------------------------------------------------------
# RBAC Contract
# ---------------------------------------------------------------------------

class PolicyRule(SynthesisNode):
    """
    A single compiled RBAC policy rule.

    Compiled from PermissionDefinition into a form the RBAC Runtime
    can evaluate at request time without further processing.
    """
    rule_id:        str
    role_name:      str
    resource:       str
    action:         str
    effect:         str             = "allow"    # "allow" | "deny"
    conditions:     Dict[str, Any]  = Field(default_factory=dict)
    priority:       int             = Field(default=0, ge=0)


class RBACContract(SynthesisNode):
    """
    The compiled RBAC policy — ready for runtime enforcement.

    The RBAC Runtime loads this contract at startup, builds an
    in-memory role graph, and evaluates policy_rules on every
    authenticated request.

    role_hierarchy is a pre-computed map of role_name → inherited
    permission IDs, so the Runtime doesn't walk the inheritance tree
    on every request.
    """
    roles:           List[RoleDefinition]   = Field(default_factory=list)
    policy_rules:    List[PolicyRule]       = Field(default_factory=list)
    role_hierarchy:  Dict[str, List[str]]  = Field(
        default_factory=dict,
        description="role_name → [inherited_permission_ids] (pre-computed)",
    )
    default_role:    Optional[str]          = None
    deny_by_default: bool                   = True    # if no rule matches: deny


# ---------------------------------------------------------------------------
# Workflow Contract
# ---------------------------------------------------------------------------

class WorkflowContract(SynthesisNode):
    """
    The compiled workflow contract — ready for FSM execution.

    The WorkflowRuntime loads all WorkflowContracts at startup,
    registers state machines, and executes transitions when
    events arrive on the EventBus.
    """
    workflows:     List[WorkflowDefinition] = Field(default_factory=list)
    action_registry: Dict[str, str]        = Field(
        default_factory=dict,
        description="action_id → handler_path. The Workflow Runtime "
                    "resolves handler_path to a callable at startup.",
    )


# ---------------------------------------------------------------------------
# Event Contract
# ---------------------------------------------------------------------------

class EventContract(SynthesisNode):
    """
    The compiled event bus schema.

    Defines the typed envelope for every event in the system.
    The EventBus validates all published events against this contract
    at runtime before routing them to subscribers.
    """
    events:       List[EventDefinition]     = Field(default_factory=list)
    routing_table: Dict[str, List[str]]    = Field(
        default_factory=dict,
        description="event_name → [subscriber_workflow_names]",
    )


# ---------------------------------------------------------------------------
# Runtime Metadata
# ---------------------------------------------------------------------------

class RuntimeRegistration(SynthesisNode):
    """
    Registration record for a single runtime component.

    The Phase 4 DynamicRuntimeAssemblyPlanner reads all RuntimeRegistrations
    to determine which runtimes to initialize and in what order.
    """
    component_type:  str               # "db" | "api" | "ui" | "workflow" | "rbac" | "event_bus"
    component_name:  str
    generation_mode: GenerationMode    = GenerationMode.INTERPRETED
    init_order:      int               = Field(default=0, ge=0)
    dependencies:    List[str]         = Field(default_factory=list)    # component_names
    config:          Dict[str, Any]    = Field(default_factory=dict)
    health_check:    Optional[str]     = None    # URL path for health check endpoint


class RuntimeMetadata(SynthesisNode):
    """
    The runtime registration manifest for the entire application.

    This is what Phase 4 reads first: it tells the assembly planner
    what to load, in what order, with what config.
    """
    app_id:          UUID
    app_name:        str
    app_version:     str                       = "1.0.0"
    registrations:   List[RuntimeRegistration] = Field(default_factory=list)
    startup_order:   List[str]                 = Field(default_factory=list)    # component names in init order
    shutdown_order:  List[str]                 = Field(default_factory=list)    # reverse of startup
    feature_flags:   Dict[str, bool]           = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# ExecutableAppSpec — Phase 3 Output Contract
# ---------------------------------------------------------------------------

class ExecutableAppSpec(PhaseContract):
    """
    The complete, compiled application specification.

    This is the ONLY output of Phase 3 and the ONLY input to Phase 4.
    Phase 4 DOES NOT call any LLMs — it reads this spec and executes it.
    This is the key separation between synthesis (Phases 1-3) and
    execution (Phase 4).

    Structure:

      db_schema        → database layout (tables, columns, constraints)
      api_contract     → REST API (routes, schemas, auth)
      ui_schema        → UI component tree (forms, lists, navigation)
      rbac_contract    → access control policy (roles, rules, hierarchy)
      workflow_contract → state machines (states, transitions, actions)
      event_contract   → event bus schema (events, routing)
      runtime_metadata → runtime registration manifest (what to load, how)
      cross_contract_dependency_graph → type consistency graph across all contracts

    Compiler analogy:
      db_schema        ≈ .data / .bss segment
      api_contract     ≈ .dynsym (exported symbol table)
      ui_schema        ≈ resource bundle
      rbac_contract    ≈ permission table
      workflow_contract ≈ .text segment (executable logic)
      event_contract   ≈ interrupt vector table
      runtime_metadata ≈ ELF header / loader manifest
    """
    phase: str = "phase3"

    # The six compiled contracts
    db_schema:        DBSchemaContract          = Field(default_factory=DBSchemaContract)
    api_contract:     APIContract               = Field(default_factory=APIContract)
    ui_schema:        UISchemaContract          = Field(default_factory=UISchemaContract)
    rbac_contract:    RBACContract              = Field(default_factory=RBACContract)
    workflow_contract: WorkflowContract         = Field(default_factory=WorkflowContract)
    event_contract:   EventContract             = Field(default_factory=EventContract)

    # Runtime registration manifest
    runtime_metadata: RuntimeMetadata           = Field(
        default_factory=lambda: RuntimeMetadata(app_id=__import__('uuid').uuid4(), app_name="")
    )

    # Cross-contract consistency graph
    cross_contract_dependency_graph: DependencyGraph = Field(default_factory=DependencyGraph)

    # Quality metrics
    contract_completeness: float = Field(ge=0.0, le=1.0, default=0.0,
                                         description="Fraction of blueprint entities covered by contracts.")
    type_consistency:      float = Field(ge=0.0, le=1.0, default=0.0,
                                         description="Fraction of cross-contract type references that resolve.")

    # Convenience accessors
    def get_table_by_entity(self, entity_name: str) -> Optional[TableDefinition]:
        return next((t for t in self.db_schema.tables if t.source_entity_name == entity_name), None)

    def get_endpoints_for_entity(self, entity_name: str) -> List[CompiledEndpoint]:
        return [e for e in self.api_contract.endpoints if e.entity_context == entity_name]

    def get_components_for_entity(self, entity_name: str) -> List[UIComponentSpec]:
        return [c for c in self.ui_schema.components if c.entity_context == entity_name]

    def get_workflows_for_entity(self, entity_name: str) -> List[WorkflowDefinition]:
        return [w for w in self.workflow_contract.workflows if w.entity_context == entity_name]
