"""
core.contracts.base
===================
Abstract base contracts for the synthesis engine.

Design philosophy:
    These abstractions mirror compiler IR (intermediate representation) design:

    SynthesisNode  ≈  AST node         — smallest independently re-generatable unit
    DependencyEdge ≈  CFG edge         — typed propagation link between nodes
    DependencyGraph ≈ dependency graph — topological execution order
    PhaseContract  ≈  compiler pass IR — typed boundary between compiler phases

    Every piece of data produced by LLM generation inherits from SynthesisNode
    so it carries:
      • a stable node_id for graph-based addressing
      • a status for lifecycle tracking
      • dependency links for selective propagation
      • a checksum for change detection (enables dirty-node repair targeting)

    PhaseContract is the ONLY thing allowed to cross a phase boundary.
    Nothing untyped, nothing unvalidated.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, model_validator

from .enums import EdgeType, NodeStatus, PhaseStatus


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------

class SynthesisMetadata(BaseModel):
    """
    Observability and versioning metadata attached to every synthesis artifact.

    checksum:     SHA-256 of the serialized node content.
                  Used by the repair orchestrator to detect whether a node
                  has changed between repair cycles.
    source_phase: which compiler phase produced this artifact.
    tags:         arbitrary key-value labels for filtering in the UI / API.
    extra:        escape hatch for future metadata fields without schema changes.
    """
    created_at:   datetime         = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at:   datetime         = Field(default_factory=lambda: datetime.now(timezone.utc))
    version:      int              = Field(default=1, ge=1)
    checksum:     Optional[str]    = None
    source_phase: Optional[str]    = None
    generator_id: Optional[str]    = None    # which generator/agent produced this
    tags:         Dict[str, str]   = Field(default_factory=dict)
    extra:        Dict[str, Any]   = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Core Node — smallest independently re-generatable unit
# ---------------------------------------------------------------------------

class SynthesisNode(BaseModel):
    """
    The fundamental unit of the synthesis graph.

    Every entity, field, workflow, role, endpoint, and contract
    produced during synthesis is a SynthesisNode. This enables:

    1. Graph-based addressing:
       Every node has a stable UUID that survives serialization,
       transport, and repair cycles.

    2. Selective regeneration:
       When a validator marks a node INVALID, the repair orchestrator
       uses node_id to locate it in the graph, isolate its subtree
       (via invalidates), and regenerate ONLY that subgraph.

    3. Dependency propagation:
       depends_on encodes upstream dependencies.
       When an upstream node changes its checksum, all nodes in
       depends_on are marked dirty and queued for re-validation.

    4. Audit trail:
       status transitions (UNRESOLVED → RESOLVED → INVALID → REPAIRED)
       are recorded in metadata.extra for observability.
    """
    model_config = {"arbitrary_types_allowed": True}

    node_id:    UUID             = Field(default_factory=uuid4)
    status:     NodeStatus       = NodeStatus.UNRESOLVED
    metadata:   SynthesisMetadata = Field(default_factory=SynthesisMetadata)

    # Dependency links — used by the DAG executor and repair isolator
    depends_on:  List[UUID] = Field(
        default_factory=list,
        description="UUIDs of nodes this node depends on. "
                    "If any upstream node is INVALID, this node must re-validate.",
    )
    invalidates: List[UUID] = Field(
        default_factory=list,
        description="UUIDs of nodes that become dirty if this node changes. "
                    "Populated by the DAG builder for downstream propagation.",
    )


# ---------------------------------------------------------------------------
# Dependency Graph
# ---------------------------------------------------------------------------

class DependencyEdge(BaseModel):
    """
    A typed, directed edge in a synthesis dependency graph.

    Edge semantics are determined by edge_type:
    - DEPENDS_ON  → downstream re-validates when upstream changes
    - PRODUCES    → upstream emits the contract consumed by downstream
    - VALIDATES   → a validator node checks a target node
    - REPAIRS     → a repair agent targets a specific node
    - TRIGGERS    → an event triggers a workflow transition

    weight controls priority in topological ordering when multiple
    paths lead to the same node.
    """
    edge_id:   UUID            = Field(default_factory=uuid4)
    source_id: UUID
    target_id: UUID
    edge_type: EdgeType
    weight:    float           = Field(default=1.0, ge=0.0)
    label:     Optional[str]   = None
    metadata:  Dict[str, Any]  = Field(default_factory=dict)


class DependencyGraph(BaseModel):
    """
    A typed DAG (Directed Acyclic Graph) of SynthesisNodes.

    Used by:
    - DAGScheduler:      topological_order drives node execution sequence
    - SubgraphIsolator:  edges drive which nodes are downstream of a failure
    - RepairOrchestrator: identifies the minimal repair scope

    nodes maps human-readable names to stable node_id UUIDs so the
    DAG can be addressed by either name (for readability) or UUID
    (for stability across renames).
    """
    graph_id:          UUID                  = Field(default_factory=uuid4)
    nodes:             Dict[str, UUID]       = Field(default_factory=dict)
    edges:             List[DependencyEdge]  = Field(default_factory=list)
    topological_order: List[UUID]            = Field(
        default_factory=list,
        description="Pre-computed topological ordering of node_ids. "
                    "Empty until the DAGScheduler computes it.",
    )


# ---------------------------------------------------------------------------
# Phase Contract — typed boundary between compiler phases
# ---------------------------------------------------------------------------

class PhaseContract(BaseModel):
    """
    The typed data contract that crosses a phase boundary.

    This is the compiler IR analogue: every phase consumes ONE
    PhaseContract and produces ONE PhaseContract. Nothing
    untyped or unvalidated crosses a phase boundary.

    Key fields for orchestration:

    run_id:
        Ties all phase outputs from a single synthesis run together.
        Allows the API layer to query the state of any phase in a run.

    dirty_node_ids:
        Nodes marked dirty by the validator or by upstream changes.
        The repair orchestrator reads this list to decide what to fix
        instead of regenerating the entire phase.

    contract_version:
        Semantic version of this contract schema. Future-proofs the
        system for contract evolution without breaking deployed runtimes.

    token_usage / llm_calls / repair_attempts:
        Observability counters for the Observability Bus.
    """
    model_config = {"arbitrary_types_allowed": True}

    contract_id:      UUID           = Field(default_factory=uuid4)
    run_id:           UUID
    phase:            str            = Field(description="Phase identifier e.g. 'phase1', 'phase2'")
    status:           PhaseStatus    = PhaseStatus.PENDING

    # Timing — populated by the DAGExecutor
    started_at:       Optional[datetime] = None
    completed_at:     Optional[datetime] = None

    # Selective repair support — dirty nodes only, not full regeneration
    dirty_node_ids:   List[UUID]     = Field(
        default_factory=list,
        description="Node IDs flagged for selective repair. "
                    "Empty means the entire phase output is clean.",
    )

    # Contract evolution
    contract_version: str            = Field(default="1.0.0")

    # Observability counters (accumulated by the LLM Gateway)
    token_usage:          int = 0
    llm_calls:            int = 0
    validation_attempts:  int = 0
    repair_attempts:      int = 0

    @model_validator(mode="after")
    def validate_timing(self) -> "PhaseContract":
        """Ensure completed_at is never before started_at."""
        if self.started_at and self.completed_at:
            if self.completed_at < self.started_at:
                raise ValueError("completed_at cannot be before started_at")
        return self


# ---------------------------------------------------------------------------
# User Prompt — the entry point into the entire pipeline
# ---------------------------------------------------------------------------

class UserPrompt(BaseModel):
    """
    The typed entry contract for the synthesis engine.

    This is NOT a raw string. It wraps the user's natural language
    intent with metadata needed by Phase 1 (the Semantic Understanding
    Engine) to start the pipeline.

    prompt_id is stable across retries — if the user re-submits the
    same request, the system can detect it and short-circuit Phase 1.
    """
    prompt_id:   UUID        = Field(default_factory=uuid4)
    run_id:      UUID        = Field(default_factory=uuid4)
    raw_text:    str         = Field(min_length=10, max_length=32_000)
    language:    str         = Field(default="en")
    submitted_at: datetime   = Field(default_factory=lambda: datetime.now(timezone.utc))
    hints:       Dict[str, Any] = Field(
        default_factory=dict,
        description="Optional user-provided hints: domain, tech stack preference, "
                    "scale requirements, etc. Injected into Phase 1 preprocessing.",
    )
