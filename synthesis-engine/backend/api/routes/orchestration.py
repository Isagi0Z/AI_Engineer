"""
Orchestration control plane endpoints.

POST /synthesize
POST /inject-failure
POST /trigger-repair
GET  /runtime-graph
GET  /metrics
GET  /health
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from api.orchestration_service import (
    get_stored_run,
    inject_failure,
    result_to_response,
    run_synthesis,
    trigger_repair,
)
from api.run_store import RUN_STORE
from api.runtime_dispatch import (
    build_runtime_config,
    fetch_table_data,
    invoke_runtime_api,
    list_runtime_routes,
    list_runtime_tables,
)
from api.schemas import (
    HealthResponse,
    InjectFailureRequest,
    MetricsSnapshot,
    OrchestrationRunResponse,
    RuntimeGraphState,
    RuntimeInvokeRequest,
    RuntimeInvokeResponse,
    SynthesizeRequest,
    TriggerRepairRequest,
)
from demos.failure_injection import get_injection
from demos.scenarios import load_scenarios

router = APIRouter(tags=["orchestration"])


@router.post("/synthesize", response_model=OrchestrationRunResponse)
async def synthesize(body: SynthesizeRequest) -> OrchestrationRunResponse:
    """Run phases 1→4 via DemoRunner with optional fault injection."""
    try:
        injection = get_injection(body.inject) if body.inject else None
        post_recovery = get_injection(body.post_recovery) if body.post_recovery else None
        return await run_synthesis(
            prompt=body.prompt,
            scenario_id=body.scenario_id,
            injection=injection,
            post_recovery=post_recovery,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/inject-failure", response_model=OrchestrationRunResponse)
async def inject_failure_endpoint(body: InjectFailureRequest) -> OrchestrationRunResponse:
    """Corrupt a phase contract to simulate validation/repair cycles."""
    try:
        return await inject_failure(body.run_id, body.injection, body.phase_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(400, f"Unknown injection: {body.injection}") from exc


@router.post("/trigger-repair", response_model=OrchestrationRunResponse)
async def trigger_repair_endpoint(body: TriggerRepairRequest) -> OrchestrationRunResponse:
    """Run ValidatorRouter + RepairRouter on an existing run."""
    try:
        return await trigger_repair(body.run_id, body.phase_id, body.revalidate)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/runtime-graph", response_model=RuntimeGraphState)
async def get_runtime_graph(
    run_id: Optional[str] = Query(None, description="Defaults to active run"),
) -> RuntimeGraphState:
    try:
        stored = get_stored_run(run_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc

    response = result_to_response(stored.result)
    if response.runtime_graph is None:
        raise HTTPException(404, "Runtime graph not available for this run")
    return response.runtime_graph


@router.get("/metrics", response_model=MetricsSnapshot)
async def get_metrics(
    run_id: Optional[str] = Query(None, description="Defaults to active run"),
) -> MetricsSnapshot:
    try:
        stored = get_stored_run(run_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    return result_to_response(stored.result).metrics_snapshot


@router.get("/runtime-config")
async def get_runtime_config(
    run_id: Optional[str] = Query(None, description="Defaults to active run"),
) -> dict:
    try:
        stored = get_stored_run(run_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    config = build_runtime_config(str(stored.result.run_id))
    if not config:
        raise HTTPException(404, "Runtime config not available for this run")
    return config


@router.get("/runtime-routes")
async def get_runtime_routes(
    run_id: Optional[str] = Query(None),
) -> dict:
    try:
        stored = get_stored_run(run_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"routes": list_runtime_routes(str(stored.result.run_id))}


@router.get("/runtime-tables")
async def get_runtime_tables(
    run_id: Optional[str] = Query(None),
) -> dict:
    try:
        stored = get_stored_run(run_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"tables": list_runtime_tables(str(stored.result.run_id))}


@router.get("/runtime-data")
async def get_runtime_data(
    table: str = Query(...),
    run_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
) -> dict:
    try:
        stored = get_stored_run(run_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    rows = fetch_table_data(str(stored.result.run_id), table, limit=limit)
    return {"table": table, "rows": rows, "count": len(rows)}


@router.post("/runtime-api/invoke", response_model=RuntimeInvokeResponse)
async def runtime_api_invoke(body: RuntimeInvokeRequest) -> RuntimeInvokeResponse:
    try:
        result = invoke_runtime_api(
            body.run_id,
            body.method,
            body.path,
            body.body,
            body.role,
        )
        return RuntimeInvokeResponse(status=result.get("status", "ok"), data=result)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except (ValueError, KeyError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        active_run_id=RUN_STORE.active_run_id,
        stored_runs=len(RUN_STORE.list_ids()),
    )


# Dashboard helpers (optional)
@router.get("/scenarios")
async def list_scenarios() -> dict:
    return {
        "scenarios": [
            {"id": s.id, "title": s.title, "domain": s.domain}
            for s in load_scenarios()
        ]
    }
