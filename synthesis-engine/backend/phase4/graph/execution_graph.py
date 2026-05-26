"""
phase4.graph.execution_graph
============================
UnifiedExecutionGraph — runtime component DAG from assembly plan.
"""

from __future__ import annotations

from uuid import UUID

from core.contracts.base import DependencyEdge, DependencyGraph
from core.contracts.enums import EdgeType, RuntimeStatus
from core.contracts.phase4_contracts import RuntimeEdge

from phase4.state import Phase4ExecutionState


class UnifiedExecutionGraphBuilder:
    """Build runtime dependency graph (nodes + edges) before load."""

    async def build(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        spec = state.app_spec
        meta = spec.runtime_metadata
        name_to_node = {n.name: n for n in state.planned_nodes}
        edges: list[RuntimeEdge] = []

        reg_by_name = {r.component_name: r for r in meta.registrations}
        for reg in meta.registrations:
            target = name_to_node.get(reg.component_name)
            if target is None:
                continue
            for dep_name in reg.dependencies:
                source = name_to_node.get(dep_name)
                if source is None:
                    continue
                edges.append(
                    RuntimeEdge(
                        source_node_id=source.node_id,
                        target_node_id=target.node_id,
                        is_critical=True,
                        label=f"{dep_name}->{reg.component_name}",
                    )
                )

        state.planned_edges = edges
        g = DependencyGraph()
        for node in state.planned_nodes:
            g.nodes[node.name] = node.node_id
        for edge in edges:
            g.edges.append(
                DependencyEdge(
                    source_id=edge.source_node_id,
                    target_id=edge.target_node_id,
                    edge_type=EdgeType.DEPENDS_ON,
                    label=edge.label,
                )
            )
        state.execution_graph = g
        return state

    def startup_groups(self, state: Phase4ExecutionState) -> list[list[str]]:
        """Return startup order as single-element groups (sequential waves)."""
        return [[name] for name in state.startup_order]
