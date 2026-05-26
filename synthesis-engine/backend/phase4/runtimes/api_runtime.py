"""
phase4.runtimes.api_runtime
===========================
APIRuntime — facade over dynamic FastAPI contract interpreter.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from fastapi import FastAPI

from core.contracts.phase3_contracts import APIContract

from phase4.events.event_bus import EventBus
from phase4.runtimes.db_runtime import DBRuntime
from phase4.runtimes.rbac_runtime import RBACRuntime
from phase4.runtimes.workflow_runtime import WorkflowRuntime
from runtime.api.api_runtime import DynamicAPIRuntime
from runtime.api.dependency_injector import RuntimeDependencies
from runtime.api.models import APIValidationResult


class APIRuntime:
    """Interpret APIContract as FastAPI routes and programmatic dispatch."""

    def __init__(self) -> None:
        self._engine = DynamicAPIRuntime()
        self._contract: Optional[APIContract] = None

    @property
    def engine(self) -> DynamicAPIRuntime:
        return self._engine

    def load(
        self,
        contract: APIContract,
        rbac: Optional[RBACRuntime] = None,
        db: Optional[DBRuntime] = None,
        workflow: Optional[WorkflowRuntime] = None,
        event_bus: Optional[EventBus] = None,
    ) -> None:
        self._contract = contract
        deps = RuntimeDependencies(db=db, rbac=rbac, workflow=workflow, event_bus=event_bus)
        self._engine.load(contract, deps=deps)

    def attach(self, app: FastAPI, *, prefix: Optional[str] = None) -> None:
        self._engine.attach(app, prefix=prefix)

    def register_routes(self, endpoint_ids: Optional[Set[str]] = None) -> None:
        self._engine.register_routes(endpoint_ids)

    def hot_reload(
        self,
        contract: Optional[APIContract] = None,
        *,
        endpoint_ids: Optional[List[str]] = None,
    ) -> APIValidationResult:
        return self._engine.hot_reload(contract, endpoint_ids=endpoint_ids)

    def validate_contract(self, app_spec) -> APIValidationResult:
        return self._engine.validate_contract(app_spec)

    @property
    def registered_routes(self) -> List[Dict[str, str]]:
        return self._engine.registered_routes

    def reload(self, contract: APIContract) -> None:
        deps = self._engine._injector.deps
        self.load(
            contract,
            rbac=deps.rbac,
            db=deps.db,
            workflow=deps.workflow,
            event_bus=deps.event_bus,
        )

    def handle(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        role: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self._engine.handle(method, path, body, role)
