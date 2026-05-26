"""
phase4.graph.dependency_resolver
==================================
Topological startup ordering from runtime registrations.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Dict, List, Set

from core.contracts.phase3_contracts import RuntimeRegistration


class RuntimeDependencyResolver:
    """Resolve component load order from registration dependencies."""

    def resolve(self, registrations: List[RuntimeRegistration]) -> List[str]:
        by_name: Dict[str, RuntimeRegistration] = {r.component_name: r for r in registrations}
        names = list(by_name.keys())
        if not names:
            return []

        in_degree: Dict[str, int] = {n: 0 for n in names}
        adj: Dict[str, List[str]] = defaultdict(list)

        for reg in registrations:
            for dep in reg.dependencies:
                if dep not in by_name:
                    continue
                adj[dep].append(reg.component_name)
                in_degree[reg.component_name] += 1

        queue = deque([n for n in names if in_degree[n] == 0])
        order: List[str] = []
        while queue:
            node = queue.popleft()
            order.append(node)
            for nxt in adj[node]:
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    queue.append(nxt)

        if len(order) != len(names):
            remaining = [n for n in names if n not in order]
            order.extend(remaining)
        return order

    def unresolved_dependencies(
        self, registrations: List[RuntimeRegistration]
    ) -> List[str]:
        known = {r.component_name for r in registrations}
        missing: Set[str] = set()
        for reg in registrations:
            for dep in reg.dependencies:
                if dep not in known:
                    missing.add(dep)
        return sorted(missing)
