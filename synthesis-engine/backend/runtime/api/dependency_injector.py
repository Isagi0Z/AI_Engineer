"""
runtime.api.dependency_injector
===============================
Inject DB, RBAC, workflow, and event bus into API handlers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class RuntimeDependencies:
    db: Any = None
    rbac: Any = None
    workflow: Any = None
    event_bus: Any = None

    def require_db(self) -> Any:
        if self.db is None:
            raise RuntimeError("DB runtime not available")
        return self.db

    def require_rbac(self) -> Any:
        if self.rbac is None:
            raise RuntimeError("RBAC runtime not available")
        return self.rbac


class DependencyInjector:
    """Factory for per-request dependency resolution."""

    def __init__(self, deps: Optional[RuntimeDependencies] = None) -> None:
        self._deps = deps or RuntimeDependencies()

    @property
    def deps(self) -> RuntimeDependencies:
        return self._deps

    def bind(
        self,
        *,
        db: Any = None,
        rbac: Any = None,
        workflow: Any = None,
        event_bus: Any = None,
    ) -> "DependencyInjector":
        if db is not None:
            self._deps.db = db
        if rbac is not None:
            self._deps.rbac = rbac
        if workflow is not None:
            self._deps.workflow = workflow
        if event_bus is not None:
            self._deps.event_bus = event_bus
        return self

    def get_role(self, headers: dict[str, Any]) -> Optional[str]:
        for key in ("X-Role", "x-role", "X-User-Role", "x-user-role"):
            if key in headers:
                return str(headers[key])
        return None
