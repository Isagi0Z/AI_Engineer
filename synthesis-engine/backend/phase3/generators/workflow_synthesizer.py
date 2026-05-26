"""
phase3.generators.workflow_synthesizer
======================================
Workflow + event contract synthesis.
"""

from __future__ import annotations

from core.contracts.phase3_contracts import EventContract, WorkflowContract
from phase3.state import Phase3ExecutionState


class WorkflowContractSynthesizer:
    async def synthesize(self, state: Phase3ExecutionState) -> Phase3ExecutionState:
        bp = state.blueprint
        wf_arch = bp.workflow_architecture

        action_registry: dict[str, str] = {}
        for wf in wf_arch.workflows:
            for t in wf.transitions:
                for action_id in t.actions:
                    action_registry[action_id] = f"workflow.{wf.name}.{action_id}"

        state.workflow_contract = WorkflowContract(
            workflows=list(wf_arch.workflows),
            action_registry=action_registry,
        )
        state.event_contract = EventContract(
            events=list(wf_arch.events),
            routing_table=dict(wf_arch.event_routing),
        )
        return state
