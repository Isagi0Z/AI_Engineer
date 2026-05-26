"""
phase4.runtimes.workflow_runtime
==================================
WorkflowRuntime — FSM execution with transition validation.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.contracts.phase3_contracts import WorkflowContract
from core.contracts.primitives import WorkflowDefinition, WorkflowTransition


class WorkflowRuntime:
    """Event-driven workflow state machines."""

    def __init__(self) -> None:
        self._workflows: Dict[str, WorkflowDefinition] = {}
        self._instances: Dict[str, Dict[str, str]] = {}  # wf_name:entity_id -> state
        self._history: List[Dict[str, Any]] = []

    def load(self, contract: WorkflowContract) -> None:
        self._workflows = {w.name: w for w in contract.workflows}

    def get_state(self, workflow_name: str, entity_id: str) -> Optional[str]:
        return self._instances.get(workflow_name, {}).get(entity_id)

    def fire_trigger(
        self,
        workflow_name: str,
        entity_id: str,
        trigger: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> str:
        wf = self._workflows.get(workflow_name)
        if wf is None:
            raise KeyError(f"Unknown workflow '{workflow_name}'")

        current = self._instances.setdefault(workflow_name, {}).get(entity_id, wf.initial_state)
        transition = self._select_transition(wf, current, trigger)
        if transition is None:
            raise ValueError(
                f"No valid transition for workflow '{workflow_name}' "
                f"from '{current}' on trigger '{trigger}'"
            )

        if transition.to_state not in {s.state_id for s in wf.states}:
            raise ValueError(f"Invalid target state '{transition.to_state}'")

        self._instances.setdefault(workflow_name, {})[entity_id] = transition.to_state
        self._history.append({
            "workflow": workflow_name,
            "entity_id": entity_id,
            "from": current,
            "to": transition.to_state,
            "trigger": trigger,
            "context": context or {},
        })
        return transition.to_state

    def _select_transition(
        self,
        wf: WorkflowDefinition,
        current: str,
        trigger: str,
    ) -> Optional[WorkflowTransition]:
        candidates = [
            t
            for t in wf.transitions
            if t.from_state == current and t.trigger == trigger
        ]
        if not candidates:
            return None
        return sorted(candidates, key=lambda t: t.priority, reverse=True)[0]

    def reload(self, contract: WorkflowContract) -> None:
        self.load(contract)
