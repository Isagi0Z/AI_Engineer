"""
phase4.repair.hot_patcher
=========================
HotPatcher — in-place reload of affected runtime subgraphs.
"""

from __future__ import annotations

from core.contracts.enums import RuntimeStatus
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.phase4_contracts import RuntimeGraph, RuntimeNode

from phase4.events.event_bus import EventBus
from phase4.events.event_orchestrator import EventOrchestrator
from phase4.runtimes.api_runtime import APIRuntime
from phase4.runtimes.db_runtime import DBRuntime
from phase4.runtimes.rbac_runtime import RBACRuntime
from phase4.runtimes.ui_runtime import UIRuntime
from phase4.runtimes.workflow_runtime import WorkflowRuntime
from phase4.state import Phase4ExecutionState


_COMPONENT_LOADERS = {
    "db": "_patch_db",
    "api": "_patch_api",
    "ui": "_patch_ui",
    "rbac": "_patch_rbac",
    "workflow": "_patch_workflow",
    "event_bus": "_patch_event_bus",
}


class HotPatcher:
    """Reload only runtime modules tied to repaired contract slices."""

    def __init__(self) -> None:
        self._orchestrator = EventOrchestrator()

    async def patch_nodes(
        self,
        state: Phase4ExecutionState,
        node_names: list[str],
    ) -> Phase4ExecutionState:
        reg_map = {
            r.component_name: r.component_type
            for r in state.app_spec.runtime_metadata.registrations
        }
        for name in node_names:
            comp_type = reg_map.get(name)
            if comp_type is None:
                continue
            loader_name = _COMPONENT_LOADERS.get(comp_type)
            if loader_name:
                getattr(self, loader_name)(state)
            self._mark_node_healed(state, name)
        await self._orchestrator.wire(state)
        return state

    async def patch_from_graph(
        self,
        graph: RuntimeGraph,
        app_spec: ExecutableAppSpec,
        target_node_ids: list,
    ) -> Phase4ExecutionState:
        from phase4.runtime_loader import RuntimeLoader

        loader = RuntimeLoader()
        state = Phase4ExecutionState(
            app_spec=app_spec,
            planned_nodes=list(graph.nodes),
            planned_edges=list(graph.edges),
            execution_graph=graph.execution_graph,
            startup_order=[n.name for n in graph.nodes],
        )
        await loader.load_event_bus(state)
        state.app_spec = app_spec
        await loader.load_db(state)
        await loader.load_rbac(state)
        await loader.load_api(state)
        await loader.load_workflow(state)
        await loader.load_ui(state)

        names = [
            n.name for n in graph.nodes if n.node_id in target_node_ids
        ] or [n.name for n in graph.nodes if n.status == RuntimeStatus.FAILED]
        return await self.patch_nodes(state, names)

    def _patch_db(self, state: Phase4ExecutionState) -> None:
        db_id = str(state.app_spec.run_id) if state.app_spec.run_id else None
        rt: DBRuntime = state.db_runtime or DBRuntime(database_id=db_id)
        rt.hot_reload_schema(state.app_spec.db_schema)
        state.db_runtime = rt
        _sync_assembly_db(db_id, rt)

    def _patch_rbac(self, state: Phase4ExecutionState) -> None:
        rt: RBACRuntime = state.rbac_runtime or RBACRuntime()
        rt.load(state.app_spec.rbac_contract)
        state.rbac_runtime = rt

    def _patch_api(self, state: Phase4ExecutionState) -> None:
        rt: APIRuntime = state.api_runtime or APIRuntime()
        rt.load(
            state.app_spec.api_contract,
            rbac=state.rbac_runtime,
            db=state.db_runtime,
            workflow=state.workflow_runtime,
            event_bus=state.event_bus,
        )
        target_ids = _api_endpoint_ids_for_patch(state)
        if target_ids:
            rt.hot_reload(endpoint_ids=target_ids)
        else:
            rt.hot_reload(state.app_spec.api_contract)
        state.api_runtime = rt
        _sync_assembly_api(state, rt, target_ids)

    def _patch_workflow(self, state: Phase4ExecutionState) -> None:
        rt: WorkflowRuntime = state.workflow_runtime or WorkflowRuntime()
        rt.load(state.app_spec.workflow_contract)
        state.workflow_runtime = rt

    def _patch_ui(self, state: Phase4ExecutionState) -> None:
        rt: UIRuntime = state.ui_runtime or UIRuntime()
        rt.load(state.app_spec.ui_schema)
        state.ui_runtime = rt
        if state.api_runtime is not None:
            state.api_runtime.engine._injector.bind(
                workflow=state.workflow_runtime,
                event_bus=state.event_bus,
            )

    def _patch_event_bus(self, state: Phase4ExecutionState) -> None:
        bus: EventBus = state.event_bus or EventBus()
        bus.load(state.app_spec.event_contract)
        state.event_bus = bus

    def _mark_node_healed(self, state: Phase4ExecutionState, name: str) -> None:
        for node in state.planned_nodes:
            if node.name == name:
                node.status = RuntimeStatus.RUNNING
                node.restart_count += 1
                node.last_error = None
                node.record_event("reloaded", f"Hot-patched runtime '{name}'")


def _sync_assembly_db(run_id: Optional[str], db: DBRuntime) -> None:
    from api.run_store import RUN_STORE

    if not run_id:
        return
    stored = RUN_STORE.get(str(run_id))
    if stored and stored.assembly:
        stored.assembly.db = db


def _sync_assembly_api(
    state: Phase4ExecutionState,
    rt: APIRuntime,
    endpoint_ids: list[str],
) -> None:
    from api.main import app
    from api.run_store import RUN_STORE
    from runtime.assembly import mount_synthesis_routes

    run_id = str(state.app_spec.run_id) if state.app_spec.run_id else None
    if not run_id:
        return
    stored = RUN_STORE.get(run_id)
    if stored is None:
        return
    if stored.assembly is None:
        from runtime.assembly import build_assembly

        stored.assembly = build_assembly(state.app_spec, run_id=run_id)
    stored.assembly.api = rt
    stored.assembly.db = state.db_runtime or stored.assembly.db
    if endpoint_ids:
        mount_synthesis_routes(app, stored.assembly)
        stored.assembly.api.hot_reload(endpoint_ids=endpoint_ids)
    else:
        mount_synthesis_routes(app, stored.assembly)


def _api_endpoint_ids_for_patch(state: Phase4ExecutionState) -> list[str]:
    """Selective endpoint recompilation when API registration metadata exists."""
    rt = state.api_runtime
    if rt is None:
        return []
    routes = rt.registered_routes
    if not routes:
        return []
    return [r["endpoint_id"] for r in routes if "endpoint_id" in r]

