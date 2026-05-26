"""
core.dag.scheduler
==================
DAGScheduler — computes execution order and manages the ready queue.

Design philosophy:
    The scheduler is a pure PLANNER — it never executes nodes.
    It takes the ExecutionGraph, applies topological ordering,
    groups nodes into parallel execution batches, and manages
    the ready queue as nodes complete.

    This separation of scheduling from execution enables:
    - Different execution backends (async, threaded, distributed)
    - Priority-based scheduling within topological constraints
    - Preemptive re-scheduling after repair (new nodes become ready)
    - Dry-run mode (plan without executing)

    Compiler analogy:
        DAGScheduler ≈ the build system's job scheduler (Ninja's job scheduler,
        Make's -j flag logic). It decides WHICH targets to build next
        and in what order, while the DAGExecutor actually builds them.
"""

from __future__ import annotations

import heapq
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple
from uuid import UUID

from pydantic import BaseModel, Field

from .graph import ExecutionGraph
from .node import DAGNode
from orchestration.enums import ExecutionMode, NodeExecutionState


# ---------------------------------------------------------------------------
# Priority Queue Entry
# ---------------------------------------------------------------------------

@dataclass(order=True)
class SchedulerEntry:
    """
    Priority queue entry for the ready queue.

    Ordered by:
    1. priority (descending — higher priority runs first)
    2. topological_index (ascending — earlier in topo order runs first)

    Using a dataclass with __lt__ enables heapq usage.
    """
    sort_key:        Tuple[int, int]    # (-priority, topo_index)
    node_id:         UUID               = field(compare=False)
    node_name:       str                = field(compare=False)


# ---------------------------------------------------------------------------
# Execution Plan
# ---------------------------------------------------------------------------

class ExecutionPlan(BaseModel):
    """
    The pre-computed execution plan for a DAG.

    Produced by DAGScheduler.plan() and consumed by DAGExecutor.
    Represents the complete, ordered schedule before execution begins.

    Compiler analogy: the build plan produced by Ninja's planning phase —
    all targets ordered, grouped, and ready for the build phase.
    """
    graph_id:          UUID
    mode:              ExecutionMode
    topological_order: List[UUID]         = Field(default_factory=list)
    parallel_groups:   List[List[UUID]]   = Field(default_factory=list)
    total_nodes:       int                = 0
    estimated_depth:   int                = 0    # number of sequential levels


# ---------------------------------------------------------------------------
# Scheduler State
# ---------------------------------------------------------------------------

class SchedulerState(BaseModel):
    """
    Mutable scheduler state during execution.

    Updated by the DAGExecutor as nodes complete.
    The scheduler reads this state to compute which nodes are next.
    """
    completed_ids:   Set[UUID]   = Field(default_factory=set)
    failed_ids:      Set[UUID]   = Field(default_factory=set)
    running_ids:     Set[UUID]   = Field(default_factory=set)
    skipped_ids:     Set[UUID]   = Field(default_factory=set)
    cancelled_ids:   Set[UUID]   = Field(default_factory=set)

    model_config = {"arbitrary_types_allowed": True}

    def mark_completed(self, node_id: UUID) -> None:
        self.completed_ids.add(node_id)
        self.running_ids.discard(node_id)

    def mark_failed(self, node_id: UUID) -> None:
        self.failed_ids.add(node_id)
        self.running_ids.discard(node_id)

    def mark_running(self, node_id: UUID) -> None:
        self.running_ids.add(node_id)

    def mark_skipped(self, node_id: UUID) -> None:
        self.skipped_ids.add(node_id)
        self.completed_ids.add(node_id)    # skipped counts as "done" for dep purposes

    def mark_cancelled(self, node_id: UUID) -> None:
        self.cancelled_ids.add(node_id)

    @property
    def satisfied_ids(self) -> Set[UUID]:
        """IDs that count as satisfied for dependency resolution."""
        return self.completed_ids | self.skipped_ids

    def is_complete(self, total_nodes: int) -> bool:
        terminal = (
            len(self.completed_ids) +
            len(self.failed_ids) +
            len(self.skipped_ids) +
            len(self.cancelled_ids)
        )
        return terminal >= total_nodes


# ---------------------------------------------------------------------------
# DAGScheduler
# ---------------------------------------------------------------------------

class DAGScheduler:
    """
    Computes execution order and manages the ready queue.

    The scheduler is stateless across runs — a new SchedulerState is
    created for each run. The scheduler itself is reusable across
    multiple runs of the same graph.

    Usage:
        scheduler = DAGScheduler(graph, mode=ExecutionMode.HYBRID)
        plan = scheduler.plan()
        state = SchedulerState()

        while not state.is_complete(graph.node_count()):
            ready = scheduler.next_ready(state)
            for node in ready:
                state.mark_running(node.node_id)
                # dispatch to executor...
    """

    def __init__(self, graph: ExecutionGraph, mode: ExecutionMode = ExecutionMode.HYBRID):
        self._graph = graph
        self._mode = mode
        self._topo_order: List[UUID] = []
        self._topo_index: Dict[UUID, int] = {}

    # ── Planning ──────────────────────────────────────────────────────────

    def plan(self) -> ExecutionPlan:
        """
        Pre-compute the full execution plan.

        Step 1: Topological sort (Kahn's algorithm via ExecutionGraph)
        Step 2: Group into parallel execution levels
        Step 3: Build priority-indexed ready queue mapping

        Returns an ExecutionPlan suitable for dry-run reporting
        and executor pre-loading.
        """
        self._topo_order = self._graph.topological_order()
        self._topo_index = {nid: i for i, nid in enumerate(self._topo_order)}

        parallel_groups = (
            self._graph.parallel_execution_groups()
            if self._mode in (ExecutionMode.PARALLEL, ExecutionMode.HYBRID)
            else [[nid] for nid in self._topo_order]
        )

        return ExecutionPlan(
            graph_id=self._graph.graph_id,
            mode=self._mode,
            topological_order=self._topo_order,
            parallel_groups=parallel_groups,
            total_nodes=self._graph.node_count(),
            estimated_depth=len(parallel_groups),
        )

    # ── Ready Queue Management ────────────────────────────────────────────

    def next_ready(self, state: SchedulerState) -> List[DAGNode]:
        """
        Return the next batch of nodes ready for execution.

        In SEQUENTIAL mode: returns at most one node (the highest-priority
        ready node in topological order).

        In PARALLEL / HYBRID mode: returns all nodes currently ready
        (respecting is_parallel_safe flag — non-parallel-safe nodes
        are issued alone even if other nodes are ready).

        A node is ready when:
        1. All upstream_ids are in state.satisfied_ids
        2. No upstream_ids are in state.failed_ids (unless is_optional)
        3. Node is in WAITING state
        """
        if not self._topo_index:
            self.plan()

        # Build the priority queue of currently ready nodes
        heap: List[SchedulerEntry] = []
        for node_id, node in self._graph.nodes.items():
            if node.state != NodeExecutionState.WAITING:
                continue
            if node.is_ready(state.satisfied_ids):
                if not self._is_blocked(node, state):
                    topo_idx = self._topo_index.get(node_id, 0)
                    entry = SchedulerEntry(
                        sort_key=(-node.priority, topo_idx),
                        node_id=node_id,
                        node_name=node.name,
                    )
                    heapq.heappush(heap, entry)

        if not heap:
            return []

        if self._mode == ExecutionMode.SEQUENTIAL:
            best = heapq.heappop(heap)
            return [self._graph.nodes[best.node_id]]

        # PARALLEL / HYBRID: return all ready nodes in priority order
        ready_nodes: List[DAGNode] = []
        has_non_parallel = False

        while heap:
            entry = heapq.heappop(heap)
            node = self._graph.nodes[entry.node_id]
            if not node.is_parallel_safe:
                if ready_nodes:
                    break    # issue non-parallel-safe node alone in next batch
                has_non_parallel = True
                ready_nodes.append(node)
                break
            if has_non_parallel:
                break
            ready_nodes.append(node)

        return ready_nodes

    def _is_blocked(self, node: DAGNode, state: SchedulerState) -> bool:
        """
        A node is blocked if any CRITICAL upstream has failed.
        Optional upstreams (is_optional=True on the edge) don't block.
        """
        critical_upstream = {
            e.source_id for e in self._graph.edges
            if e.target_id == node.node_id and e.is_critical
        }
        return bool(critical_upstream & state.failed_ids)

    # ── Post-repair Reschedule ─────────────────────────────────────────────

    def reschedule_dirty(
        self,
        dirty_node_ids: List[UUID],
        state: SchedulerState,
    ) -> List[DAGNode]:
        """
        After repair, reset dirty nodes to WAITING and remove them
        from completed_ids so the executor picks them up again.

        Compiler analogy: after touching a header file, the build system
        removes all affected object files from its "done" set so they
        get rebuilt in the next invocation.
        """
        rescheduled = []
        for node_id in dirty_node_ids:
            node = self._graph.nodes.get(node_id)
            if node:
                state.completed_ids.discard(node_id)
                state.failed_ids.discard(node_id)
                node.reset_for_retry()
                rescheduled.append(node)
        return rescheduled

    def cancel_downstream(self, failed_node_ids: List[UUID], state: SchedulerState) -> List[UUID]:
        """
        Cancel all downstream nodes of failed critical nodes.
        Only cancels nodes not yet in a terminal state.

        Returns the list of newly-cancelled node_ids.
        """
        affected = self._graph.affected_subgraph(failed_node_ids)
        cancelled = []
        for node_id in affected:
            if node_id in failed_node_ids:
                continue
            node = self._graph.nodes.get(node_id)
            if node and not node.is_terminal():
                node.mark_cancelled(
                    f"Cancelled: upstream node(s) {failed_node_ids} failed."
                )
                state.mark_cancelled(node_id)
                cancelled.append(node_id)
        return cancelled
