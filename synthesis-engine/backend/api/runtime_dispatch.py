"""
api.runtime_dispatch
====================
Dispatch HTTP calls through cached RuntimeAssembly.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from api.run_store import RUN_STORE
from core.contracts.phase3_contracts import ExecutableAppSpec
from runtime.assembly import RuntimeAssembly, build_assembly, wire_assembly


def get_assembly(run_id: str) -> RuntimeAssembly:
    stored = RUN_STORE.get(run_id)
    if stored is None:
        raise LookupError(f"Run not found: {run_id}")
    if stored.assembly is not None:
        return stored.assembly
    spec = stored.result.context.get_phase_output("phase3")
    if not isinstance(spec, ExecutableAppSpec):
        raise ValueError("Phase 3 AppSpec not available for run")
    assembly = build_assembly(spec, run_id=run_id)
    stored.assembly = assembly
    return assembly


async def ensure_assembly(run_id: str, *, mount_app: Any = None) -> RuntimeAssembly:
    assembly = get_assembly(run_id)
    if mount_app is not None and not assembly.mounted:
        from runtime.assembly import mount_synthesis_routes

        mount_synthesis_routes(mount_app, assembly)
    await wire_assembly(assembly)
    return assembly


def build_runtime_config(run_id: str) -> Dict[str, Any]:
    stored = RUN_STORE.get(run_id)
    if stored is None:
        raise LookupError(f"Run not found: {run_id}")

    spec = stored.result.context.get_phase_output("phase3")
    graph = stored.result.context.get_phase_output("phase4")
    if not isinstance(spec, ExecutableAppSpec):
        return {}

    assembly = get_assembly(run_id)

    rg_summary = None
    if graph is not None:
        rg_summary = {
            "app_name": graph.app_name,
            "overall_status": graph.overall_status.value
            if hasattr(graph.overall_status, "value")
            else str(graph.overall_status),
            "nodes": [
                {
                    "name": n.name,
                    "type": n.node_type.value if hasattr(n.node_type, "value") else str(n.node_type),
                    "status": n.status.value if hasattr(n.status, "value") else str(n.status),
                }
                for n in graph.nodes
            ],
        }

    return {
        "ui_schema": spec.ui_schema.model_dump(mode="json"),
        "api_contract": spec.api_contract.model_dump(mode="json"),
        "rbac_contract": spec.rbac_contract.model_dump(mode="json"),
        "event_contract": spec.event_contract.model_dump(mode="json"),
        "runtime_graph": rg_summary,
        "live_routes": assembly.api.registered_routes,
        "live_tables": assembly.db.list_tables(),
    }


def invoke_runtime_api(
    run_id: str,
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    role: Optional[str] = None,
) -> Dict[str, Any]:
    assembly = get_assembly(run_id)
    spec = assembly.app_spec
    rel_path = path
    base = spec.api_contract.base_path.rstrip("/")
    if path.startswith(base):
        rel_path = path[len(base) :] or "/"

    return assembly.api.handle(method.upper(), rel_path, body or {}, role)


def list_runtime_tables(run_id: str) -> List[str]:
    return get_assembly(run_id).db.list_tables()


def fetch_table_data(run_id: str, table_name: str, *, limit: int = 50) -> List[Dict[str, Any]]:
    assembly = get_assembly(run_id)
    crud = assembly.api.engine._crud
    if crud is None:
        return []
    return crud.fetch_table_rows(table_name, limit=limit)


def list_runtime_routes(run_id: str) -> List[Dict[str, str]]:
    return get_assembly(run_id).api.registered_routes
