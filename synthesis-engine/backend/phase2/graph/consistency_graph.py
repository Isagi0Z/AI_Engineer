"""
phase2.graph.consistency_graph
==============================
Cross-system dependency graph for architectural components.
"""

from __future__ import annotations

from typing import List
from uuid import UUID

from core.contracts.base import DependencyEdge, DependencyGraph
from core.contracts.enums import EdgeType
from core.contracts.phase2_contracts import ConsistencyConstraint

from phase2.state import Phase2ExecutionState


class CrossSystemConsistencyGraphBuilder:
    """Link services, API groups, workflows, and RBAC into a global DAG."""

    async def build(self, state: Phase2ExecutionState) -> Phase2ExecutionState:
        graph = DependencyGraph()
        constraints: List[ConsistencyConstraint] = []

        # Register nodes
        for svc in state.services:
            graph.nodes[f"service:{svc.name}"] = svc.node_id
        if state.api_topology:
            for grp in state.api_topology.groups:
                graph.nodes[f"api:{grp.name}"] = grp.node_id
        if state.workflow_architecture:
            for wf in state.workflow_architecture.workflows:
                graph.nodes[f"workflow:{wf.name}"] = wf.node_id
        if state.rbac_architecture:
            graph.nodes["rbac:policy"] = state.rbac_architecture.node_id

        def edge(src: UUID, tgt: UUID, label: str) -> None:
            graph.edges.append(
                DependencyEdge(
                    source_id=src,
                    target_id=tgt,
                    edge_type=EdgeType.DEPENDS_ON,
                    label=label,
                )
            )

        # Service → API group (entity context)
        if state.api_topology:
            for grp in state.api_topology.groups:
                if grp.entity_context:
                    svc = next(
                        (s for s in state.services if grp.entity_context in s.entities),
                        state.services[0] if state.services else None,
                    )
                    if svc:
                        edge(svc.node_id, grp.node_id, "service_exposes_api")

        # Workflow → entity service
        if state.workflow_architecture:
            for wf in state.workflow_architecture.workflows:
                wf_nid = graph.nodes.get(f"workflow:{wf.name}")
                if wf.entity_context and wf_nid:
                    svc = next(
                        (s for s in state.services if wf.entity_context in s.entities),
                        None,
                    )
                    if svc:
                        edge(svc.node_id, wf_nid, "workflow_bound_to_entity")
                        constraints.append(
                            ConsistencyConstraint(
                                description=f"Workflow {wf.name} must stay consistent with {wf.entity_context}",
                                source_service=svc.name,
                                target_service=svc.name,
                                constraint_type="data_sync",
                                expression=f"workflow.{wf.name} -> entity.{wf.entity_context}",
                            )
                        )

        # RBAC → API (guards routes)
        if state.rbac_architecture and state.api_topology:
            rbac_id = graph.nodes.get("rbac:policy")
            if rbac_id:
                for grp in state.api_topology.groups:
                    edge(rbac_id, grp.node_id, "rbac_guards_api")

        graph.topological_order = _topo_sort(graph)
        state.consistency_graph = graph
        state.consistency_constraints = constraints
        return state


def _topo_sort(graph: DependencyGraph) -> List[UUID]:
    ids = list({e.source_id for e in graph.edges} | {e.target_id for e in graph.edges})
    if not ids:
        return list(graph.nodes.values())
    in_deg = {i: 0 for i in ids}
    adj: dict[UUID, List[UUID]] = {i: [] for i in ids}
    for e in graph.edges:
        if e.source_id in adj and e.target_id in in_deg:
            adj[e.source_id].append(e.target_id)
            in_deg[e.target_id] += 1
    queue = [i for i, d in in_deg.items() if d == 0]
    order: List[UUID] = []
    while queue:
        n = queue.pop(0)
        order.append(n)
        for m in adj.get(n, []):
            in_deg[m] -= 1
            if in_deg[m] == 0:
                queue.append(m)
    return order if len(order) == len(ids) else ids
