"""
phase3.graph.contract_dependency_graph
========================================
Cross-contract dependency graph for type propagation.
"""

from __future__ import annotations

from typing import List
from uuid import UUID

from core.contracts.base import DependencyEdge, DependencyGraph
from core.contracts.enums import EdgeType
from phase3.state import Phase3ExecutionState


class ContractDependencyGraphBuilder:
    async def build(self, state: Phase3ExecutionState) -> Phase3ExecutionState:
        graph = DependencyGraph()
        g = graph

        if state.db_schema:
            g.nodes["contract:db"] = state.db_schema.node_id
        if state.api_contract:
            g.nodes["contract:api"] = state.api_contract.node_id
        if state.ui_schema:
            g.nodes["contract:ui"] = state.ui_schema.node_id
        if state.rbac_contract:
            g.nodes["contract:rbac"] = state.rbac_contract.node_id
        if state.workflow_contract:
            g.nodes["contract:workflow"] = state.workflow_contract.node_id

        def link(src: UUID, tgt: UUID, label: str) -> None:
            g.edges.append(
                DependencyEdge(source_id=src, target_id=tgt, edge_type=EdgeType.DEPENDS_ON, label=label)
            )

        # Per-entity bindings: table → API endpoints → UI components
        for ent in state.blueprint.data_relationships.entities:
            table = None
            if state.db_schema:
                table = next(
                    (t for t in state.db_schema.tables if t.source_entity_name == ent.name),
                    None,
                )
            if not table:
                continue
            g.nodes[f"table:{table.table_name}"] = table.node_id

            if state.api_contract:
                for ep in state.api_contract.endpoints:
                    if ep.entity_context == ent.name:
                        g.nodes[f"endpoint:{ep.endpoint_id}"] = ep.node_id
                        link(table.node_id, ep.node_id, "db_to_api")

            if state.ui_schema:
                for comp in state.ui_schema.components:
                    if comp.entity_context == ent.name:
                        g.nodes[f"ui:{comp.component_name}"] = comp.node_id
                        if state.api_contract:
                            for ep in state.api_contract.endpoints:
                                if ep.entity_context == ent.name:
                                    link(ep.node_id, comp.node_id, "api_to_ui_binding")

        # RBAC guards API
        if state.rbac_contract and state.api_contract:
            link(state.rbac_contract.node_id, state.api_contract.node_id, "rbac_guards_api")

        # Workflow binds to entity tables
        if state.workflow_contract and state.db_schema:
            for wf in state.workflow_contract.workflows:
                if wf.entity_context:
                    table = next(
                        (t for t in state.db_schema.tables if t.source_entity_name == wf.entity_context),
                        None,
                    )
                    if table:
                        link(table.node_id, wf.node_id, "workflow_entity_binding")

        graph.topological_order = _topo(g)
        state.cross_contract_graph = graph
        return state


def _topo(graph: DependencyGraph) -> List[UUID]:
    ids = list({e.source_id for e in graph.edges} | {e.target_id for e in graph.edges})
    if not ids:
        return list(graph.nodes.values())
    in_deg = {i: 0 for i in ids}
    adj: dict[UUID, list[UUID]] = {i: [] for i in ids}
    for e in graph.edges:
        if e.source_id in adj and e.target_id in in_deg:
            adj[e.source_id].append(e.target_id)
            in_deg[e.target_id] += 1
    q = [i for i, d in in_deg.items() if d == 0]
    order: List[UUID] = []
    while q:
        n = q.pop(0)
        order.append(n)
        for m in adj.get(n, []):
            in_deg[m] -= 1
            if in_deg[m] == 0:
                q.append(m)
    return order if len(order) == len(ids) else ids
