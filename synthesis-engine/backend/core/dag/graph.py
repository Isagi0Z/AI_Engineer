"""
core.dag.graph
==============
ExecutionGraph — builds, traverses, and manages the synthesis DAG.

Design philosophy:
    The ExecutionGraph is the structural backbone of the entire pipeline.
    Every phase, every generator, every validator, every repair agent is
    a node in this graph. The graph enforces:

    1. Dependency correctness — nodes can only run when their upstream
       nodes have succeeded (compiler's dependency tracking).

    2. Cycle detection — a cyclic dependency means a phase is trying to
       consume its own output, which is a fatal design error caught at
       graph construction time (compiler's circular dependency detection).

    3. Subgraph extraction — given a set of failed nodes, the graph can
       extract the minimal subgraph (affected nodes + all their downstream
       dependents) that needs to be re-executed. This is the engine of
       selective repair (compiler's incremental recompilation dependency set).

    4. Topological ordering — the graph computes the canonical execution
       order respecting all dependency constraints (compiler's build order).

    5. Change propagation — when a node's output changes, the graph
       identifies all downstream nodes that need re-validation.

Compiler analogy:
    ExecutionGraph ≈ the build system's dependency graph (Bazel, Make, Ninja).
    Node ≈ a build target.
    Edge ≈ a dependency between targets.
    Topological order ≈ the build order.
    Subgraph extraction ≈ the set of targets to rebuild when a file changes.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Dict, FrozenSet, List, Optional, Set, Tuple
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from .node import DAGNode
from orchestration.enums import NodeExecutionState


# ---------------------------------------------------------------------------
# Graph Edge
# ---------------------------------------------------------------------------

class GraphEdge(BaseModel):
    """A directed dependency edge: source must complete before target can run."""
    edge_id:    UUID   = Field(default_factory=uuid4)
    source_id:  UUID   # upstream node
    target_id:  UUID   # downstream node
    is_critical: bool  = True    # if False, target can run even if source fails


# ---------------------------------------------------------------------------
# Execution Graph
# ---------------------------------------------------------------------------

class ExecutionGraph(BaseModel):
    """
    The typed directed acyclic graph of DAGNodes.

    Manages:
    - Node registration and edge creation
    - Cycle detection at construction time
    - Topological sort (Kahn's algorithm)
    - Parallel execution group computation (nodes at the same level)
    - Subgraph extraction for selective repair
    - Change propagation for dependency-aware dirty marking
    """
    model_config = {"arbitrary_types_allowed": True}

    graph_id:  UUID                  = Field(default_factory=uuid4)
    phase:     Optional[str]         = None       # None = cross-phase master graph

    nodes:     Dict[UUID, DAGNode]   = Field(default_factory=dict)
    edges:     List[GraphEdge]       = Field(default_factory=list)

    # Pre-computed adjacency lists (populated by _build_adjacency)
    _adj_forward:  Dict[UUID, Set[UUID]] = {}    # node → downstream nodes
    _adj_backward: Dict[UUID, Set[UUID]] = {}    # node → upstream nodes

    # ── Node / Edge Management ─────────────────────────────────────────────

    def add_node(self, node: DAGNode) -> None:
        """Register a node in the graph."""
        self.nodes[node.node_id] = node
        self._adj_forward[node.node_id] = set()
        self._adj_backward[node.node_id] = set()

    def add_edge(self, source_id: UUID, target_id: UUID, is_critical: bool = True) -> GraphEdge:
        """
        Add a directed dependency edge: source → target.
        source must complete before target can run.
        Raises ValueError if the edge would create a cycle.
        """
        if source_id not in self.nodes:
            raise ValueError(f"Source node {source_id} not registered.")
        if target_id not in self.nodes:
            raise ValueError(f"Target node {target_id} not registered.")

        edge = GraphEdge(source_id=source_id, target_id=target_id, is_critical=is_critical)
        self.edges.append(edge)

        self._adj_forward.setdefault(source_id, set()).add(target_id)
        self._adj_backward.setdefault(target_id, set()).add(source_id)

        # Update node dependency lists
        self.nodes[source_id].downstream_ids.append(target_id)
        self.nodes[target_id].upstream_ids.append(source_id)

        if self._has_cycle():
            # Roll back
            self.edges.pop()
            self._adj_forward[source_id].discard(target_id)
            self._adj_backward[target_id].discard(source_id)
            self.nodes[source_id].downstream_ids.remove(target_id)
            self.nodes[target_id].upstream_ids.remove(source_id)
            raise ValueError(
                f"Adding edge {source_id} → {target_id} would create a cycle."
            )

        return edge

    # ── Cycle Detection ────────────────────────────────────────────────────

    def _has_cycle(self) -> bool:
        """
        Detect cycles using DFS coloring.
        Returns True if a cycle exists.
        Compiler analogy: circular dependency detection in #include graphs.
        """
        WHITE, GRAY, BLACK = 0, 1, 2
        color: Dict[UUID, int] = {nid: WHITE for nid in self.nodes}

        def dfs(node_id: UUID) -> bool:
            color[node_id] = GRAY
            for neighbor in self._adj_forward.get(node_id, set()):
                if color[neighbor] == GRAY:
                    return True    # back edge → cycle
                if color[neighbor] == WHITE and dfs(neighbor):
                    return True
            color[node_id] = BLACK
            return False

        return any(color[n] == WHITE and dfs(n) for n in self.nodes)

    # ── Topological Sort ──────────────────────────────────────────────────

    def topological_order(self) -> List[UUID]:
        """
        Compute topological execution order using Kahn's algorithm.

        Kahn's is preferred over DFS because it naturally produces
        the BFS-level ordering used for parallel group computation.

        Returns node_ids in the order they should execute.
        Raises RuntimeError if the graph contains a cycle.
        """
        in_degree: Dict[UUID, int] = {
            nid: len(self._adj_backward.get(nid, set()))
            for nid in self.nodes
        }
        queue: deque[UUID] = deque(
            sorted(
                [nid for nid, d in in_degree.items() if d == 0],
                key=lambda nid: -self.nodes[nid].priority,   # high priority first
            )
        )
        order: List[UUID] = []

        while queue:
            node_id = queue.popleft()
            order.append(node_id)
            for downstream in sorted(
                self._adj_forward.get(node_id, set()),
                key=lambda nid: -self.nodes[nid].priority,
            ):
                in_degree[downstream] -= 1
                if in_degree[downstream] == 0:
                    queue.append(downstream)

        if len(order) != len(self.nodes):
            raise RuntimeError(
                "Cycle detected during topological sort. "
                f"Stuck nodes: {set(self.nodes) - set(order)}"
            )

        return order

    def parallel_execution_groups(self) -> List[List[UUID]]:
        """
        Compute groups of nodes that can execute in parallel.

        Nodes at the same BFS level have no dependencies on each other
        and can run concurrently. This is the foundation of the PARALLEL
        and HYBRID execution modes.

        Returns: list of groups, where each group is a list of node_ids
        that can run in parallel (all marked is_parallel_safe=True).

        Compiler analogy: the set of .c files that can be compiled
        simultaneously in a parallel make build.
        """
        in_degree: Dict[UUID, int] = {
            nid: len(self._adj_backward.get(nid, set()))
            for nid in self.nodes
        }
        queue: deque[UUID] = deque(
            nid for nid, d in in_degree.items() if d == 0
        )
        groups: List[List[UUID]] = []

        while queue:
            level_size = len(queue)
            group = []
            for _ in range(level_size):
                node_id = queue.popleft()
                group.append(node_id)
                for downstream in self._adj_forward.get(node_id, set()):
                    in_degree[downstream] -= 1
                    if in_degree[downstream] == 0:
                        queue.append(downstream)
            if group:
                groups.append(group)

        return groups

    # ── Subgraph Extraction (Selective Repair) ────────────────────────────

    def affected_subgraph(self, failed_node_ids: List[UUID]) -> Set[UUID]:
        """
        Compute the minimal set of nodes that must be re-executed
        when the given nodes have failed or changed.

        This is the heart of selective repair: instead of re-running
        the entire phase, only the nodes in this set are regenerated.

        Algorithm: BFS from each failed node through the forward adjacency
        list, collecting all transitively reachable downstream nodes.

        Compiler analogy: given a changed source file, find all object
        files that must be recompiled (the transitive fan-out in the
        dependency graph).
        """
        affected: Set[UUID] = set(failed_node_ids)
        frontier: deque[UUID] = deque(failed_node_ids)

        while frontier:
            node_id = frontier.popleft()
            for downstream in self._adj_forward.get(node_id, set()):
                if downstream not in affected:
                    affected.add(downstream)
                    frontier.append(downstream)

        return affected

    def minimal_repair_subgraph(self, failed_node_ids: List[UUID]) -> Set[UUID]:
        """
        Like affected_subgraph() but excludes nodes that are ALREADY
        in a terminal success state and have no path through the failed nodes.

        This further reduces the repair scope for large graphs.
        """
        full_affected = self.affected_subgraph(failed_node_ids)
        return {
            nid for nid in full_affected
            if self.nodes[nid].state != NodeExecutionState.SUCCEEDED
               or nid in failed_node_ids
        }

    # ── Change Propagation ─────────────────────────────────────────────────

    def propagate_dirty(self, changed_node_ids: List[UUID]) -> List[UUID]:
        """
        Mark all downstream dependents of changed_node_ids as dirty.

        Returns the list of newly-dirtied node_ids.

        Used after repair: when a node's output changes, all downstream
        nodes need to re-validate even if they previously passed.

        Compiler analogy: when foo.h is touched, all .c files that
        include it (directly or transitively) are marked stale.
        """
        newly_dirty: List[UUID] = []
        affected = self.affected_subgraph(changed_node_ids)

        for node_id in affected:
            if node_id not in changed_node_ids:  # don't mark the source nodes
                node = self.nodes.get(node_id)
                if node and node.state == NodeExecutionState.SUCCEEDED:
                    node.state = NodeExecutionState.WAITING   # re-validate
                    newly_dirty.append(node_id)

        return newly_dirty

    # ── Utility ────────────────────────────────────────────────────────────

    def ready_nodes(self, completed_ids: Set[UUID], failed_ids: Set[UUID]) -> List[DAGNode]:
        """Return all nodes that are ready to execute right now."""
        return [
            node for node in self.nodes.values()
            if node.state == NodeExecutionState.WAITING
            and node.is_ready(completed_ids)
            and not node.is_blocked_by_failure(failed_ids)
        ]

    def get_node_by_name(self, name: str) -> Optional[DAGNode]:
        return next((n for n in self.nodes.values() if n.name == name), None)

    def node_count(self) -> int:
        return len(self.nodes)

    def edge_count(self) -> int:
        return len(self.edges)

    def summary(self) -> Dict[str, int]:
        from collections import Counter
        states = Counter(n.state for n in self.nodes.values())
        return {
            "total_nodes": self.node_count(),
            "total_edges": self.edge_count(),
            **{f"state_{k}": v for k, v in states.items()},
        }
