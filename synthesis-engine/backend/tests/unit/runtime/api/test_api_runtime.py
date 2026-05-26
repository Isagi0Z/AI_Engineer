"""Unit tests: dynamic FastAPI API runtime."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.contracts.enums import HTTPMethod
from core.contracts.phase3_contracts import (
    APIContract,
    APISchemaObject,
    APISchemaProperty,
    ColumnDefinition,
    CompiledEndpoint,
    DBSchemaContract,
    TableDefinition,
)
from runtime.api.api_runtime import DynamicAPIRuntime
from runtime.api.route_compiler import RouteCompiler
from runtime.db.engine import SqliteEngineManager
from phase4.runtimes.db_runtime import DBRuntime
from phase4.runtimes.rbac_runtime import RBACRuntime


@pytest.fixture
def engine_mgr(tmp_path: Path) -> SqliteEngineManager:
    SqliteEngineManager.reset_singleton()
    return SqliteEngineManager.instance(base_dir=tmp_path)


def _contract() -> APIContract:
    schema = APISchemaObject(
        schema_name="Customer",
        properties=[APISchemaProperty(property_name="name", json_type="string")],
        required_fields=["name"],
    )
    return APIContract(
        base_path="/api/v1",
        endpoints=[
            CompiledEndpoint(
                endpoint_id="list_customers",
                path="/customers",
                method=HTTPMethod.GET,
                summary="List",
                auth_required=False,
                entity_context="Customer",
                response_schema_ref="Customer",
            ),
            CompiledEndpoint(
                endpoint_id="create_customer",
                path="/customers",
                method=HTTPMethod.POST,
                summary="Create",
                auth_required=False,
                request_schema_ref="Customer",
                response_schema_ref="Customer",
                entity_context="Customer",
            ),
        ],
        schema_components={"Customer": schema},
    )


def test_route_compiler_deterministic() -> None:
    c = _contract()
    a = RouteCompiler().compile(c)
    b = RouteCompiler().compile(c)
    assert a.routes == b.routes


def test_dynamic_api_handle_crud(engine_mgr: SqliteEngineManager) -> None:
    SqliteEngineManager.reset_singleton()
    SqliteEngineManager.instance(base_dir=engine_mgr._base_dir)
    db = DBRuntime(database_id="test-crud")
    db.load(
        DBSchemaContract(
            tables=[
                TableDefinition(
                    table_name="customers",
                    source_entity_name="Customer",
                    columns=[
                        ColumnDefinition(
                            column_name="id",
                            sql_type="TEXT",
                            primary_key=True,
                            nullable=False,
                        ),
                        ColumnDefinition(column_name="name", sql_type="TEXT", nullable=False),
                    ],
                )
            ]
        )
    )
    api = DynamicAPIRuntime()
    api.load(_contract(), db=db)
    created = api.handle("POST", "/customers", {"name": "Acme"})
    assert created["status"] == "ok"
    assert created["data"]["name"] == "Acme"


def test_fastapi_route_registration(engine_mgr: SqliteEngineManager) -> None:
    SqliteEngineManager.reset_singleton()
    SqliteEngineManager.instance(base_dir=engine_mgr._base_dir)
    db = DBRuntime(database_id="test-fastapi")
    db.load(
        DBSchemaContract(
            tables=[
                TableDefinition(
                    table_name="customers",
                    source_entity_name="Customer",
                    columns=[
                        ColumnDefinition(
                            column_name="id",
                            sql_type="TEXT",
                            primary_key=True,
                            nullable=False,
                        ),
                        ColumnDefinition(column_name="name", sql_type="TEXT", nullable=False),
                    ],
                )
            ]
        )
    )
    app = FastAPI()
    api = DynamicAPIRuntime()
    api.load(_contract(), db=db)
    api.attach(app)
    client = TestClient(app)
    res = client.post("/api/v1/customers", json={"name": "Beta"})
    assert res.status_code == 200
    assert res.json()["data"]["name"] == "Beta"


def test_hot_reload_selective_endpoint(engine_mgr: SqliteEngineManager) -> None:
    SqliteEngineManager.reset_singleton()
    SqliteEngineManager.instance(base_dir=engine_mgr._base_dir)
    db = DBRuntime(database_id="test-reload")
    db.load(
        DBSchemaContract(
            tables=[
                TableDefinition(
                    table_name="customers",
                    source_entity_name="Customer",
                    columns=[
                        ColumnDefinition(column_name="name", sql_type="TEXT", nullable=False),
                    ],
                )
            ]
        )
    )
    api = DynamicAPIRuntime()
    contract = _contract()
    api.load(contract, db=db)
    api.hot_reload(endpoint_ids=["create_customer"])
    assert "create_customer" in api.compiled.route_by_id
