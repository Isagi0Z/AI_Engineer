"""Unit tests: SQLite contract runtime."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from core.contracts.phase3_contracts import (
    ColumnDefinition,
    DBSchemaContract,
    TableDefinition,
)
from runtime.db.engine import SqliteEngineManager
from runtime.db.schema_compiler import SchemaCompiler
from runtime.db.sqlite_runtime import SqliteRuntime


@pytest.fixture
def engine_mgr(tmp_path: Path) -> SqliteEngineManager:
    SqliteEngineManager.reset_singleton()
    return SqliteEngineManager.instance(base_dir=tmp_path)


def _customer_orders_schema() -> DBSchemaContract:
    return DBSchemaContract(
        schema_version="1.0.0",
        tables=[
            TableDefinition(
                table_name="customers",
                source_entity_name="Customer",
                columns=[
                    ColumnDefinition(
                        column_name="id",
                        sql_type="VARCHAR(36)",
                        primary_key=True,
                        nullable=False,
                    ),
                    ColumnDefinition(
                        column_name="name",
                        sql_type="TEXT",
                        nullable=False,
                    ),
                ],
            ),
            TableDefinition(
                table_name="orders",
                source_entity_name="Order",
                columns=[
                    ColumnDefinition(
                        column_name="id",
                        sql_type="VARCHAR(36)",
                        primary_key=True,
                        nullable=False,
                    ),
                    ColumnDefinition(
                        column_name="customer_id",
                        sql_type="VARCHAR(36)",
                        nullable=False,
                        foreign_key="customers.id",
                    ),
                    ColumnDefinition(
                        column_name="total",
                        sql_type="REAL",
                        nullable=False,
                        default=0.0,
                    ),
                ],
            ),
        ],
    )


def test_schema_compiler_deterministic() -> None:
    contract = _customer_orders_schema()
    a = SchemaCompiler().compile(contract)
    b = SchemaCompiler().compile(contract)
    assert a.creation_order == b.creation_order
    assert a.tables[0].create_sql == b.tables[0].create_sql


def test_sqlite_runtime_crud(engine_mgr: SqliteEngineManager) -> None:
    rt = SqliteRuntime(engine_manager=engine_mgr)
    rt.load(_customer_orders_schema())
    result = rt.create_all_tables()
    assert result.passed, result.issues

    ins = rt.insert_record(
        "customers",
        {"id": "c1", "name": "Acme"},
    )
    assert ins.rowcount == 1

    ins2 = rt.insert_record(
        "orders",
        {"id": "o1", "customer_id": "c1", "total": 99.5},
    )
    assert ins2.rowcount == 1

    fetched = rt.fetch_records("orders", where={"customer_id": "c1"})
    assert fetched.rows and fetched.rows[0]["total"] == 99.5

    upd = rt.update_record("customers", {"id": "c1"}, {"name": "Acme Corp"})
    assert upd.rowcount == 1

    deleted = rt.delete_record("orders", {"id": "o1"})
    assert deleted.rowcount == 1


def test_hot_reload_add_column(engine_mgr: SqliteEngineManager) -> None:
    rt = SqliteRuntime(engine_manager=engine_mgr)
    rt.load(_customer_orders_schema())
    rt.create_all_tables()
    rt.insert_record("customers", {"id": "c1", "name": "X"})

    contract = _customer_orders_schema()
    contract.tables[0].columns.append(
        ColumnDefinition(
            column_name="tier",
            sql_type="TEXT",
            nullable=True,
            default="free",
        )
    )
    validation = rt.hot_reload_schema(contract)
    assert validation.passed, validation.issues

    row = rt.fetch_records("customers", where={"id": "c1"})
    assert row.rows
    assert row.rows[0]["name"] == "X"


def test_rebuild_table(engine_mgr: SqliteEngineManager) -> None:
    rt = SqliteRuntime(engine_manager=engine_mgr)
    rt.load(_customer_orders_schema())
    rt.create_all_tables()
    rt.insert_record("customers", {"id": "c1", "name": "Keep"})

    validation = rt.rebuild_tables(["customers"])
    assert validation.passed

    row = rt.fetch_records("customers", where={"id": "c1"})
    assert row.rows and row.rows[0]["name"] == "Keep"


def test_validate_schema_detects_missing_table(engine_mgr: SqliteEngineManager) -> None:
    rt = SqliteRuntime(engine_manager=engine_mgr)
    rt.load(_customer_orders_schema())
    result = rt.validate_schema()
    assert not result.passed
    assert any(i.code == "RT-DB-001" for i in result.issues)
