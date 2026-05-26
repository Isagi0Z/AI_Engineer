"""
phase1.graph.dependency_graph
=============================
SemanticDependencyGraphBuilder — entity/workflow/RBAC dependency graph.
"""

from __future__ import annotations

from typing import List
from uuid import UUID

from core.contracts.base import DependencyEdge, DependencyGraph
from core.contracts.enums import EdgeType
from core.contracts.phase1_contracts import ValidatedSemanticIR
from core.contracts.primitives import (
    EntityDefinition,
    FeatureDefinition,
    RoleDefinition,
    WorkflowDefinition,
)


class SemanticDependencyGraphBuilder:
    """Build semantic dependency graph from reconciled IR components."""

    def build(
        self,
        entities: List[EntityDefinition],
        features: List[FeatureDefinition],
        workflows: List[WorkflowDefinition],
        roles: List[RoleDefinition],
    ) -> DependencyGraph:
        graph = DependencyGraph()
        name_to_id: dict[str, UUID] = {}

        for ent in entities:
            graph.nodes[ent.name] = ent.node_id
            name_to_id[ent.name] = ent.node_id

        def link_nodes(source_id: UUID, target_id: UUID, edge_type: EdgeType, label: str) -> None:
            if source_id != target_id:
                graph.edges.append(
                    DependencyEdge(
                        source_id=source_id,
                        target_id=target_id,
                        edge_type=edge_type,
                        label=label,
                    )
                )

        for feat in features:
            graph.nodes[f"feature:{feat.name}"] = feat.node_id
            for ctx in feat.entity_contexts:
                if ctx in name_to_id:
                    link_nodes(feat.node_id, name_to_id[ctx], EdgeType.DEPENDS_ON, "feature_entity")
                    if name_to_id[ctx] not in feat.depends_on:
                        feat.depends_on.append(name_to_id[ctx])

        for wf in workflows:
            graph.nodes[f"workflow:{wf.name}"] = wf.node_id
            if wf.entity_context and wf.entity_context in name_to_id:
                link_nodes(
                    wf.node_id,
                    name_to_id[wf.entity_context],
                    EdgeType.DEPENDS_ON,
                    "workflow_entity",
                )
                if name_to_id[wf.entity_context] not in wf.depends_on:
                    wf.depends_on.append(name_to_id[wf.entity_context])

        for role in roles:
            graph.nodes[f"role:{role.name}"] = role.node_id
            for feat in features:
                if role.name in feat.required_roles:
                    link_nodes(role.node_id, feat.node_id, EdgeType.DEPENDS_ON, "rbac_feature")
                    if feat.node_id not in role.depends_on:
                        role.depends_on.append(feat.node_id)

        # Topological order (Kahn) over UUIDs
        graph.topological_order = self._topological_sort(graph)
        return graph

    @staticmethod
    def _topological_sort(graph: DependencyGraph) -> List[UUID]:
        ids = list({e.source_id for e in graph.edges} | {e.target_id for e in graph.edges})
        if not ids:
            return list(graph.nodes.values())
        in_deg = {i: 0 for i in ids}
        adj: dict[UUID, List[UUID]] = {i: [] for i in ids}
        for edge in graph.edges:
            if edge.source_id in in_deg and edge.target_id in in_deg:
                adj[edge.source_id].append(edge.target_id)
                in_deg[edge.target_id] += 1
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
