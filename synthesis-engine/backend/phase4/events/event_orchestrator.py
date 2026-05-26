"""
phase4.events.event_orchestrator
==================================
EventOrchestrator — wires EventBus to WorkflowRuntime triggers.
"""

from __future__ import annotations

from typing import Any, Dict

from phase4.events.event_bus import EventBus
from phase4.state import Phase4ExecutionState


class EventOrchestrator:
    """Connect workflow runtime as subscriber for routed events."""

    async def wire(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        bus: EventBus = state.event_bus
        wf_runtime = state.workflow_runtime
        if bus is None or wf_runtime is None:
            return state

        routing = state.app_spec.event_contract.routing_table
        for event_name, workflows in routing.items():
            for wf_name in workflows:

                def _handler(
                    payload: Dict[str, Any],
                    _wf: str = wf_name,
                    _ev: str = event_name,
                ) -> None:
                    entity_id = payload.get("entity_id", "default")
                    wf_runtime.fire_trigger(_wf, entity_id, _ev, payload)

                bus.subscribe(event_name, _handler)
        return state
