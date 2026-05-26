"""
phase2.generators.runtime_planner
=================================
Runtime composition plan — DB/API/RBAC/UI/workflow initialization order.
"""

from __future__ import annotations

from core.contracts.enums import GenerationMode
from core.contracts.phase2_contracts import RuntimeComponentSpec, RuntimeCompositionPlan

from phase2.state import Phase2ExecutionState


class RuntimeCompositionPlanner:
    """Plans Phase 4 component startup order (topology only, no runtime execution)."""

    async def plan(self, state: Phase2ExecutionState) -> Phase2ExecutionState:
        components: list[RuntimeComponentSpec] = [
            RuntimeComponentSpec(
                component_type="db",
                component_name="db_runtime",
                generation_mode=GenerationMode.INTERPRETED,
                config={"entity_count": len(state.semantic_ir.entities)},
            ),
            RuntimeComponentSpec(
                component_type="rbac",
                component_name="rbac_runtime",
                generation_mode=GenerationMode.INTERPRETED,
                dependencies=[],
            ),
            RuntimeComponentSpec(
                component_type="api",
                component_name="api_runtime",
                generation_mode=GenerationMode.INTERPRETED,
            ),
            RuntimeComponentSpec(
                component_type="ui",
                component_name="ui_runtime",
                generation_mode=GenerationMode.INTERPRETED,
            ),
        ]

        # Workflow component may already exist from WorkflowRuntimeMapper
        existing = (
            list(state.runtime_composition.components)
            if state.runtime_composition
            else []
        )
        wf = [c for c in existing if c.component_type == "workflow"]
        base = [c for c in components if c.component_type != "workflow"]
        all_components = base + wf

        # Link dependencies: api depends on db+rbac; ui depends on api
        by_type = {c.component_type: c for c in all_components}
        if "db" in by_type and "api" in by_type:
            by_type["api"].dependencies.append(by_type["db"].node_id)
        if "rbac" in by_type and "api" in by_type:
            by_type["api"].dependencies.append(by_type["rbac"].node_id)
        if "api" in by_type and "ui" in by_type:
            by_type["ui"].dependencies.append(by_type["api"].node_id)
        if "workflow" in by_type:
            if "db" in by_type:
                by_type["workflow"].dependencies.append(by_type["db"].node_id)
            if "api" in by_type:
                by_type["workflow"].dependencies.append(by_type["api"].node_id)

        order = [c.node_id for c in all_components]
        state.runtime_composition = RuntimeCompositionPlan(
            components=all_components,
            execution_order=order,
            is_hot_reload=True,
        )
        return state
