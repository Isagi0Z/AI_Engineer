"""Integration tests for FastAPI orchestration endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"


def _synthesize_crm_run_id() -> str:
    r = client.post(
        "/synthesize",
        json={"prompt": "CRM with customers and orders. Admin role.", "scenario_id": "crm"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["run_id"]
    assert len(data["phase_summaries"]) == 4
    assert data["metrics_snapshot"]["phases_passed"] == 4
    assert data["runtime_graph"] is not None
    return data["run_id"]


def test_synthesize_crm() -> None:
    _synthesize_crm_run_id()


def test_inject_failure_and_repair() -> None:
    run_id = _synthesize_crm_run_id()
    r = client.post(
        "/inject-failure",
        json={"run_id": run_id, "injection": "phase3:rbac"},
    )
    assert r.status_code == 200

    r2 = client.post(
        "/trigger-repair",
        json={"run_id": run_id, "phase_id": "phase3"},
    )
    assert r2.status_code == 200
    assert r2.json()["repair_events"] or r2.json()["validation_reports"]


def test_runtime_graph_and_metrics() -> None:
    run_id = _synthesize_crm_run_id()
    rg = client.get(f"/runtime-graph?run_id={run_id}")
    assert rg.status_code == 200
    assert "nodes" in rg.json()

    m = client.get(f"/metrics?run_id={run_id}")
    assert m.status_code == 200
    assert m.json()["run_id"] == run_id


def test_api_prefix_aliases() -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
