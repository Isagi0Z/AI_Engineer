"""
core.contracts.phase4_contracts
================================
Phase 4 output contract: RuntimeGraph

Compiler analogy: Linker + Loader + Process start.
  Input  → ExecutableAppSpec
  Output → RuntimeGraph (live process graph)

What this contract represents:
    The RuntimeGraph is the live execution model of the application.
    Unlike Phase 1-3 contracts (which are synthesis artifacts), the
    RuntimeGraph is a LIVE, MUTABLE contract that changes as the
    application runs.

    Think of it as the process descriptor maintained by an OS:
    - RuntimeNode    ≈ loaded module / shared library
    - RuntimeEdge    ≈ inter-module dependency (resolved at link time)
    - RuntimeGraph   ≈ process memory map
    - RuntimeSnapshot ≈ core dump / checkpoint

How it supports compiler-style orchestration:
    1. Each RuntimeNode has a status (READY, DEGRADED, FAILED, HEALING).
       When a node fails, the SelfHealingRuntimeEngine isolates its
       downstream dependents (via edges) and triggers hot-patch repair
       WITHOUT restarting unaffected nodes.
    2. The RuntimeGraph is the target of hot-reload: when a repaired
       AppSpec contract arrives, ONLY the RuntimeNodes that correspond
       to changed contracts are reloaded — not the entire application.
    3. execution_events provides an append-only log of all state
       transitions, enabling post-mortem debugging and observability.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import Field

from .base import DependencyGraph, PhaseContract, SynthesisNode
from .enums import RuntimeNodeType, RuntimeStatus


# ---------------------------------------------------------------------------
# Runtime Node
# ---------------------------------------------------------------------------

class RuntimeNodeConfig(SynthesisNode):
    """
    Configuration for a single runtime node.

    source_contract_id links back to the AppSpec sub-contract (e.g.
    DBSchemaContract.node_id) that this node was initialized from.
    This link enables hot-reload: when a contract is repaired, the
    RuntimeGraph uses source_contract_id to find the affected node.
    """
    source_contract_id: Optional[UUID]      = None
    config:             Dict[str, Any]      = Field(default_factory=dict)
    health_check_url:   Optional[str]       = None
    restart_policy:     str                 = "on_failure"    # "always" | "on_failure" | "never"
    max_restarts:       int                 = Field(default=3, ge=0)


class RuntimeEvent(SynthesisNode):
    """
    An event recorded in the RuntimeNode event log.

    The event log is append-only and provides a complete audit trail
    of every status transition a node goes through during its lifetime.
    This is the primary data source for the observability endpoint.
    """
    event_type:   str                # "started" | "failed" | "healed" | "reloaded" | custom
    timestamp:    datetime           = Field(default_factory=lambda: datetime.now(timezone.utc))
    description:  str                = ""
    payload:      Dict[str, Any]     = Field(default_factory=dict)


class RuntimeNode(SynthesisNode):
    """
    A live runtime module in the execution graph.

    Each RuntimeNode corresponds to one runtime component:
    DBRuntime, APIRuntime, UIRuntime, WorkflowRuntime, RBACRuntime,
    or EventBus. The UnifiedExecutionGraph holds all nodes and the
    edges between them.

    Key fields for self-healing:
    - status:          current lifecycle state
    - restart_count:   how many times this node has been auto-healed
    - last_error:      the most recent error (used to construct repair prompts)
    - is_hot_patchable: whether this node supports in-place reload
    """
    node_type:       RuntimeNodeType
    name:            str
    status:          RuntimeStatus            = RuntimeStatus.INITIALIZING
    config:          RuntimeNodeConfig        = Field(default_factory=RuntimeNodeConfig)
    started_at:      Optional[datetime]       = None
    last_healthy_at: Optional[datetime]       = None
    last_error:      Optional[str]            = None
    restart_count:   int                      = Field(default=0, ge=0)
    is_hot_patchable: bool                    = True
    event_log:       List[RuntimeEvent]       = Field(default_factory=list)

    def is_healthy(self) -> bool:
        return self.status == RuntimeStatus.READY or self.status == RuntimeStatus.RUNNING

    def is_repairable(self) -> bool:
        return self.status == RuntimeStatus.FAILED and self.is_hot_patchable

    def record_event(self, event_type: str, description: str, payload: Dict[str, Any] | None = None) -> None:
        """Append an event to the node's event log."""
        self.event_log.append(RuntimeEvent(
            event_type=event_type,
            description=description,
            payload=payload or {},
        ))


# ---------------------------------------------------------------------------
# Runtime Edge
# ---------------------------------------------------------------------------

class RuntimeEdge(SynthesisNode):
    """
    A dependency edge between two RuntimeNodes in the execution graph.

    Edges encode the initialization and failure propagation order:
    - If source_node fails, target_node is degraded (not failed).
    - If source_node is healing, target_node waits in DEGRADED state.
    - When source_node returns to READY, target_node re-initializes.

    is_critical controls failure propagation severity:
    - True:  target_node transitions to FAILED if source_node fails.
    - False: target_node transitions to DEGRADED (degraded mode continues).
    """
    source_node_id: UUID
    target_node_id: UUID
    is_critical:    bool           = True
    label:          Optional[str]  = None
    metadata:       Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Runtime Snapshot
# ---------------------------------------------------------------------------

class RuntimeSnapshot(SynthesisNode):
    """
    A point-in-time snapshot of the entire RuntimeGraph state.

    Snapshots are created:
    - At startup (initial healthy state)
    - Before any hot-patch operation (rollback baseline)
    - After successful healing (record the healed state)

    The SelfHealingRuntimeEngine uses snapshots to roll back to the
    last healthy state if a hot-patch fails.
    """
    snapshot_id:    UUID             = Field(default_factory=uuid4)
    taken_at:       datetime         = Field(default_factory=lambda: datetime.now(timezone.utc))
    trigger:        str              = ""    # "startup" | "pre_patch" | "post_heal"
    node_statuses:  Dict[str, str]  = Field(
        default_factory=dict,
        description="node_id (str) → RuntimeStatus value at snapshot time",
    )
    is_healthy:     bool             = False
    notes:          Optional[str]    = None


# ---------------------------------------------------------------------------
# RuntimeGraph — Phase 4 Output Contract
# ---------------------------------------------------------------------------

class RuntimeGraph(PhaseContract):
    """
    The live execution graph of the running application.

    Unlike all other PhaseContracts, the RuntimeGraph is MUTABLE —
    it changes as the application runs, nodes fail, and the self-healing
    engine repairs them. It is the single source of truth for the
    application's current execution state.

    Structure:

      nodes            → all live runtime modules and their current status
      edges            → dependency and failure propagation links
      execution_graph  → the typed DAG used for assembly and repair ordering
      snapshots        → ordered history of graph states (for rollback)
      execution_events → append-only event log across all nodes

    Self-healing operation:
      1. RuntimeValidator detects a node with status=FAILED.
      2. SelfHealingRuntimeEngine reads the node's last_error and the
         source_contract_id from its config.
      3. RepairOrchestrator generates a RepairInstruction targeting
         the contract at source_contract_id.
      4. The repaired contract is passed back to Phase 3 for selective
         re-synthesis of the broken sub-contract.
      5. The new contract is hot-patched into the affected RuntimeNode
         without restarting healthy nodes.
      6. A new snapshot is taken recording the healed state.

    Compiler analogy:
      nodes            ≈ loaded library instances in process memory
      edges            ≈ resolved symbol references (inter-module deps)
      execution_graph  ≈ process dependency graph (shared library load order)
      snapshots        ≈ process checkpoints (for rollback)
      execution_events ≈ kernel event log / audit trail
    """
    phase: str = "phase4"

    # Live runtime state
    app_id:           UUID                    = Field(default_factory=uuid4)
    app_name:         str                     = ""
    overall_status:   RuntimeStatus           = RuntimeStatus.INITIALIZING
    nodes:            List[RuntimeNode]       = Field(default_factory=list)
    edges:            List[RuntimeEdge]       = Field(default_factory=list)
    execution_graph:  DependencyGraph         = Field(default_factory=DependencyGraph)

    # History and rollback
    snapshots:        List[RuntimeSnapshot]   = Field(default_factory=list)
    execution_events: List[RuntimeEvent]      = Field(default_factory=list)

    # Self-healing state
    active_repairs:   List[UUID]              = Field(
        default_factory=list,
        description="node_ids of RuntimeNodes currently being repaired.",
    )
    heal_attempts:    int                     = Field(default=0, ge=0)
    last_healthy_snapshot_id: Optional[UUID]  = None

    # Metrics
    uptime_seconds:   float                   = 0.0
    total_failures:   int                     = Field(default=0, ge=0)
    total_heals:      int                     = Field(default=0, ge=0)

    # Convenience accessors
    def get_node_by_name(self, name: str) -> Optional[RuntimeNode]:
        return next((n for n in self.nodes if n.name == name), None)

    def get_node_by_id(self, node_id: UUID) -> Optional[RuntimeNode]:
        return next((n for n in self.nodes if n.node_id == node_id), None)

    def get_failed_nodes(self) -> List[RuntimeNode]:
        return [n for n in self.nodes if n.status == RuntimeStatus.FAILED]

    def get_healthy_nodes(self) -> List[RuntimeNode]:
        return [n for n in self.nodes if n.is_healthy()]

    def is_fully_healthy(self) -> bool:
        return all(n.is_healthy() for n in self.nodes)

    def get_downstream_nodes(self, node_id: UUID) -> List[UUID]:
        """Return all node_ids that depend on the given node_id."""
        return [e.target_node_id for e in self.edges if e.source_node_id == node_id]

    def get_upstream_nodes(self, node_id: UUID) -> List[UUID]:
        """Return all node_ids that the given node_id depends on."""
        return [e.source_node_id for e in self.edges if e.target_node_id == node_id]

    def add_event(self, event_type: str, description: str, payload: Dict[str, Any] | None = None) -> None:
        """Append a graph-level event to the execution event log."""
        self.execution_events.append(RuntimeEvent(
            event_type=event_type,
            description=description,
            payload=payload or {},
        ))
