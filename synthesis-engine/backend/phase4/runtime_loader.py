"""
phase4.runtime_loader
=======================
Initialize, bind, and start runtime modules in dependency order.
"""

from __future__ import annotations

from core.contracts.enums import RuntimeStatus

from phase4.events.event_bus import EventBus
from phase4.events.event_orchestrator import EventOrchestrator
from phase4.runtimes.api_runtime import APIRuntime
from phase4.runtimes.db_runtime import DBRuntime
from phase4.runtimes.rbac_runtime import RBACRuntime
from phase4.runtimes.ui_runtime import UIRuntime
from phase4.runtimes.workflow_runtime import WorkflowRuntime
from phase4.state import Phase4ExecutionState


class RuntimeLoader:
    """Load runtime modules from compiled AppSpec (interpretation, not codegen)."""

    def __init__(self) -> None:
        self._orchestrator = EventOrchestrator()

    async def load_event_bus(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        bus = EventBus()
        bus.load(state.app_spec.event_contract)
        state.event_bus = bus
        return state

    async def load_db(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        db_id = str(state.app_spec.run_id) if state.app_spec.run_id else None
        rt = DBRuntime(database_id=db_id)
        rt.load(state.app_spec.db_schema)
        state.db_runtime = rt
        return state

    async def load_rbac(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        rt = RBACRuntime()
        rt.load(state.app_spec.rbac_contract)
        state.rbac_runtime = rt
        return state

    async def load_api(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        rt = APIRuntime()
        rt.load(
            state.app_spec.api_contract,
            rbac=state.rbac_runtime,
            db=state.db_runtime,
            workflow=state.workflow_runtime,
            event_bus=state.event_bus,
        )
        state.api_runtime = rt
        return state

    async def load_workflow(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        rt = WorkflowRuntime()
        rt.load(state.app_spec.workflow_contract)
        state.workflow_runtime = rt
        return state

    async def load_ui(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        rt = UIRuntime()
        rt.load(state.app_spec.ui_schema)
        state.ui_runtime = rt
        return state

    async def bind_runtimes(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        if state.api_runtime is not None:
            state.api_runtime.engine._injector.bind(
                workflow=state.workflow_runtime,
                event_bus=state.event_bus,
                db=state.db_runtime,
                rbac=state.rbac_runtime,
            )
        await self._orchestrator.wire(state)
        return state

    async def start_runtimes(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        name_to_node = {n.name: n for n in state.planned_nodes}
        for name in state.startup_order:
            node = name_to_node.get(name)
            if node is None:
                continue
            try:
                _ensure_loaded(state, name)
                node.status = RuntimeStatus.RUNNING
                node.record_event("started", f"Component '{name}' running")
            except Exception as exc:
                node.status = RuntimeStatus.FAILED
                node.last_error = str(exc)
                node.record_event("failed", str(exc))
        return state


def _ensure_loaded(state: Phase4ExecutionState, component_name: str) -> None:
    reg = next(
        (r for r in state.app_spec.runtime_metadata.registrations if r.component_name == component_name),
        None,
    )
    if reg is None:
        raise KeyError(f"Unknown component '{component_name}'")
    checks = {
        "event_bus": state.event_bus,
        "db": state.db_runtime,
        "rbac": state.rbac_runtime,
        "api": state.api_runtime,
        "workflow": state.workflow_runtime,
        "ui": state.ui_runtime,
    }
    if checks.get(reg.component_type) is None:
        raise RuntimeError(f"Runtime '{reg.component_type}' not loaded for '{component_name}'")
