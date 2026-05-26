"""
api.run_store
=============
In-memory store of orchestration runs for the dashboard API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional
from uuid import UUID

from demos.demo_runner import DemoRunResult


@dataclass
class StoredRun:
    result: DemoRunResult
    payload: Dict[str, Any]
    assembly: Optional[Any] = None
    updated_at: float = field(default_factory=lambda: __import__("time").time())


class RunStore:
    def __init__(self) -> None:
        self._runs: Dict[str, StoredRun] = {}
        self._active_run_id: Optional[str] = None

    @property
    def active_run_id(self) -> Optional[str]:
        return self._active_run_id

    def set_active(self, run_id: str) -> None:
        self._active_run_id = run_id

    def put(self, run_id: UUID, stored: StoredRun) -> None:
        self._runs[str(run_id)] = stored

    def get(self, run_id: str) -> Optional[StoredRun]:
        return self._runs.get(run_id)

    def update_payload(self, run_id: str, payload: Dict[str, Any]) -> None:
        stored = self._runs.get(run_id)
        if stored:
            stored.payload = payload
            stored.updated_at = __import__("time").time()

    def update_from_result(self, result: DemoRunResult) -> None:
        from api.orchestration_service import result_to_response

        rid = str(result.run_id)
        payload = result_to_response(result).model_dump(mode="json")
        if rid in self._runs:
            self._runs[rid].payload = payload
            self._runs[rid].result = result
            self._runs[rid].updated_at = __import__("time").time()

    def list_ids(self) -> list[str]:
        return list(self._runs.keys())


RUN_STORE = RunStore()
