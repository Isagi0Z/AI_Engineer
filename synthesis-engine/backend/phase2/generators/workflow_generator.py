"""
phase2.generators.workflow_generator
====================================
Workflow architecture + workflow-to-runtime component mapping.
"""

from __future__ import annotations

from uuid import UUID

from core.contracts.enums import GenerationMode
from core.contracts.phase2_contracts import (
    RuntimeComponentSpec,
    RuntimeCompositionPlan,
    WorkflowArchitectureSpec,
)

from phase2.state import Phase2ExecutionState


class WorkflowRuntimeMapper:
    """
    Maps Semantic IR workflows to WorkflowArchitectureSpec and
    registers workflow runtime components in RuntimeCompositionPlan.
    """

    async def map_workflows(self, state: Phase2ExecutionState) -> Phase2ExecutionState:
        ir = state.semantic_ir

        event_routing: dict[str, list[str]] = {}
        for evt in ir.events:
            event_routing.setdefault(evt.name, []).extend(evt.triggers_workflows)

        state.workflow_architecture = WorkflowArchitectureSpec(
            workflows=list(ir.workflows),
            events=list(ir.events),
            event_routing=event_routing,
        )

        components: list[RuntimeComponentSpec] = []
        if state.runtime_composition:
            components = list(state.runtime_composition.components)

        wf_component = RuntimeComponentSpec(
            component_type="workflow",
            component_name="workflow_runtime",
            generation_mode=GenerationMode.INTERPRETED,
            config={"workflow_count": len(ir.workflows)},
        )
        if ir.workflows:
            components.append(wf_component)

        # Build or extend runtime plan
        if state.runtime_composition is None:
            state.runtime_composition = RuntimeCompositionPlan(components=components)
        else:
            state.runtime_composition.components = components

        return state
