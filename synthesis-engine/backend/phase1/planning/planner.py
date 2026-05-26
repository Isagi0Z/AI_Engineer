"""
phase1.planning.planner
=======================
Hierarchical planner — decomposes intent for multi-agent dispatch.
"""

from __future__ import annotations

from phase1.extraction.heuristic_extractor import build_plan
from phase1.state import Phase1ExecutionState


class HierarchicalPlanner:
    async def plan(self, state: Phase1ExecutionState) -> Phase1ExecutionState:
        state.plan = build_plan(state.canonical_text())
        return state
