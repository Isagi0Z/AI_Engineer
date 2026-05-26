"""
runtime.assembly
================
RuntimeAssembly — load interpreters from ExecutableAppSpec and mount live routes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from fastapi import FastAPI

from core.contracts.phase3_contracts import ExecutableAppSpec
from phase4.events.event_bus import EventBus
from phase4.events.event_orchestrator import EventOrchestrator
from phase4.runtimes.api_runtime import APIRuntime
from phase4.runtimes.db_runtime import DBRuntime
from phase4.runtimes.rbac_runtime import RBACRuntime
from phase4.runtimes.ui_runtime import UIRuntime
from phase4.runtimes.workflow_runtime import WorkflowRuntime


@dataclass
class RuntimeAssembly:
    """Live runtime interpreters for one synthesis run."""

    run_id: str
    app_spec: ExecutableAppSpec
    db: DBRuntime
    api: APIRuntime
    rbac: RBACRuntime
    workflow: WorkflowRuntime
    event_bus: EventBus
    ui: UIRuntime
    mounted: bool = False
    route_ids: Set[str] = field(default_factory=set)

    def hot_reload_db(self, tables: Optional[List[str]] = None) -> None:
        self.db.hot_reload_schema(self.app_spec.db_schema, rebuild_tables=tables)

    def hot_reload_api(self, endpoint_ids: Optional[List[str]] = None) -> None:
        self.api.hot_reload(self.app_spec.api_contract, endpoint_ids=endpoint_ids)

    def hot_reload_ui(self) -> None:
        self.ui.reload(self.app_spec.ui_schema)

    def snapshot(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "routes": self.api.registered_routes,
            "tables": self.db.list_tables(),
            "pages": [p.model_dump(mode="json") for p in self.ui.pages],
        }


def build_assembly(spec: ExecutableAppSpec, *, run_id: Optional[str] = None) -> RuntimeAssembly:
    rid = run_id or str(spec.run_id)
    db = DBRuntime(database_id=rid)
    db.load(spec.db_schema)

    rbac = RBACRuntime()
    rbac.load(spec.rbac_contract)

    wf = WorkflowRuntime()
    wf.load(spec.workflow_contract)

    bus = EventBus()
    bus.load(spec.event_contract)

    api = APIRuntime()
    api.load(
        spec.api_contract,
        rbac=rbac,
        db=db,
        workflow=wf,
        event_bus=bus,
    )

    ui = UIRuntime()
    ui.load(spec.ui_schema)

    return RuntimeAssembly(
        run_id=rid,
        app_spec=spec,
        db=db,
        api=api,
        rbac=rbac,
        workflow=wf,
        event_bus=bus,
        ui=ui,
    )


async def wire_assembly(assembly: RuntimeAssembly) -> RuntimeAssembly:
    from phase4.state import Phase4ExecutionState

    state = Phase4ExecutionState(app_spec=assembly.app_spec)
    state.db_runtime = assembly.db
    state.api_runtime = assembly.api
    state.rbac_runtime = assembly.rbac
    state.workflow_runtime = assembly.workflow
    state.event_bus = assembly.event_bus
    state.ui_runtime = assembly.ui
    await EventOrchestrator().wire(state)
    return assembly


def mount_synthesis_routes(app: FastAPI, assembly: RuntimeAssembly) -> None:
    unmount_synthesis_routes(app)
    assembly.api.attach(app)
    assembly.mounted = True
    assembly.route_ids = {r["endpoint_id"] for r in assembly.api.registered_routes}


def unmount_synthesis_routes(app: FastAPI) -> None:
    app.router.routes = [
        r
        for r in app.router.routes
        if not getattr(r, "name", "") or not str(getattr(r, "name", "")).startswith("synthesis_")
    ]
