"""
phase4.events.event_bus
=========================
EventBus — typed in-memory event dispatch (no external broker).
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable, Dict, List, Optional

from core.contracts.phase3_contracts import EventContract


class EventBus:
    """Validate and route events per EventContract routing_table."""

    def __init__(self) -> None:
        self._contract: Optional[EventContract] = None
        self._subscribers: Dict[str, List[Callable[[str, Dict[str, Any]], None]]] = defaultdict(list)
        self._history: List[Dict[str, Any]] = []

    def load(self, contract: EventContract) -> None:
        self._contract = contract
        for event in contract.events:
            for workflow in contract.routing_table.get(event.name, []):
                self._subscribers[event.name].append(
                    lambda payload, w=workflow: self._record_delivery(event.name, w, payload)
                )

    def publish(self, event_name: str, payload: Dict[str, Any]) -> List[str]:
        if self._contract is None:
            raise RuntimeError("EventBus not loaded")
        known = {e.name for e in self._contract.events}
        if event_name not in known:
            raise ValueError(f"Unknown event '{event_name}'")
        self._history.append({"event": event_name, "payload": payload})
        targets: List[str] = []
        for handler in self._subscribers.get(event_name, []):
            handler(payload)
            targets.append(event_name)
        return self._contract.routing_table.get(event_name, [])

    def subscribe(self, event_name: str, handler: Callable[[Dict[str, Any]], None]) -> None:
        self._subscribers[event_name].append(
            lambda payload, h=handler: h(payload)
        )

    @property
    def history(self) -> List[Dict[str, Any]]:
        return list(self._history)

    def _record_delivery(self, event_name: str, workflow: str, payload: Dict[str, Any]) -> None:
        self._history.append({"event": event_name, "workflow": workflow, "payload": payload})
