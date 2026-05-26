"""
runtime.db.sqlite_runtime
=========================
Interpret DBSchemaContract → live SQLite tables at runtime.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set
from uuid import uuid4

from core.contracts.phase3_contracts import DBSchemaContract, TableDefinition

from runtime.db.engine import SqliteEngineManager, get_engine_manager
from runtime.db.migration_manager import MigrationManager
from runtime.db.models import (
    CompiledSchema,
    CrudResult,
    SchemaValidationIssue,
    SchemaValidationResult,
)
from runtime.db.schema_compiler import SchemaCompiler


class SqliteRuntime:
    """
    Contract-driven SQLite runtime.
    No ORM models, no migration files — DDL applied in-process.
    """

    def __init__(
        self,
        engine_manager: Optional[SqliteEngineManager] = None,
        database_id: Optional[str] = None,
    ) -> None:
        self._engine = engine_manager or get_engine_manager()
        self._compiler = SchemaCompiler()
        self._migrator = MigrationManager()
        self._contract: Optional[DBSchemaContract] = None
        self._compiled: Optional[CompiledSchema] = None
        self._tables: Dict[str, TableDefinition] = {}
        self._by_entity: Dict[str, str] = {}
        self._database_id = database_id

    @property
    def database_id(self) -> Optional[str]:
        return self._database_id

    @property
    def compiled_schema(self) -> Optional[CompiledSchema]:
        return self._compiled

    def load(self, contract: DBSchemaContract) -> None:
        self._contract = contract
        self._compiled = self._compiler.compile(contract)
        self._tables.clear()
        self._by_entity.clear()
        for table in contract.tables:
            self._tables[table.table_name] = table
            self._by_entity[table.source_entity_name] = table.table_name
        if self._database_id is None:
            handle = self._engine.create_database(schema_version=contract.schema_version)
            self._database_id = handle.database_id
        else:
            self._engine.create_database(
                database_id=self._database_id,
                schema_version=contract.schema_version,
            )

    def create_all_tables(self) -> SchemaValidationResult:
        if self._compiled is None:
            raise RuntimeError("SqliteRuntime.load() must be called first")
        with self._engine.connect(self._database_id) as conn:  # type: ignore[arg-type]
            live = self._migrator.introspect(conn)
            plan = self._migrator.plan(live, self._compiled)
            self._migrator.apply(conn, plan)
            for table_name in self._compiled.creation_order:
                table = self._compiled.table_by_name[table_name]
                for idx in table.index_sql:
                    conn.execute(idx)
            conn.commit()
        return self.validate_schema()

    def validate_schema(self) -> SchemaValidationResult:
        issues: List[SchemaValidationIssue] = []
        if self._compiled is None:
            issues.append(
                SchemaValidationIssue(
                    code="RT-DB-000",
                    message="No schema loaded",
                    blocking=True,
                )
            )
            return SchemaValidationResult(passed=False, issues=issues)

        with self._engine.connect(self._database_id) as conn:  # type: ignore[arg-type]
            live = self._migrator.introspect(conn)
            issues.extend(self._validate_tables(live))
            issues.extend(self._validate_columns(live))
            issues.extend(self._validate_foreign_keys(conn))

        blocking = [i for i in issues if i.blocking]
        return SchemaValidationResult(passed=len(blocking) == 0, issues=issues)

    def hot_reload_schema(
        self,
        contract: Optional[DBSchemaContract] = None,
        *,
        rebuild_tables: Optional[List[str]] = None,
    ) -> SchemaValidationResult:
        if contract is not None:
            self.load(contract)
        if self._compiled is None:
            raise RuntimeError("No schema to reload")

        rebuild_set: Optional[Set[str]] = set(rebuild_tables) if rebuild_tables else None
        with self._engine.connect(self._database_id) as conn:  # type: ignore[arg-type]
            live = self._migrator.introspect(conn)
            plan = self._migrator.plan(live, self._compiled, rebuild_tables=rebuild_set)
            self._migrator.apply(conn, plan)
        return self.validate_schema()

    def rebuild_tables(self, table_names: List[str]) -> SchemaValidationResult:
        return self.hot_reload_schema(rebuild_tables=table_names)

    def get_table(self, name: str) -> Optional[TableDefinition]:
        return self._tables.get(name)

    def get_table_for_entity(self, entity: str) -> Optional[TableDefinition]:
        tn = self._by_entity.get(entity)
        return self._tables.get(tn) if tn else None

    def list_tables(self) -> List[str]:
        return list(self._tables.keys())

    def insert_record(
        self,
        table: str,
        record: Dict[str, Any],
        *,
        entity: Optional[str] = None,
    ) -> CrudResult:
        table_name = self._resolve_table(table, entity)
        self._ensure_row_keys(table_name, record)
        cols = sorted(record.keys())
        placeholders = ", ".join("?" for _ in cols)
        col_sql = ", ".join(f'"{c}"' for c in cols)
        values = [self._serialize_value(table_name, c, record[c]) for c in cols]
        sql = f'INSERT INTO "{table_name}" ({col_sql}) VALUES ({placeholders})'
        with self._engine.connect(self._database_id) as conn:  # type: ignore[arg-type]
            cur = conn.execute(sql, values)
            conn.commit()
            return CrudResult(
                table=table_name,
                rowcount=cur.rowcount,
                lastrowid=cur.lastrowid,
            )

    def fetch_records(
        self,
        table: str,
        *,
        entity: Optional[str] = None,
        where: Optional[Dict[str, Any]] = None,
        limit: Optional[int] = None,
    ) -> CrudResult:
        table_name = self._resolve_table(table, entity)
        sql = f'SELECT * FROM "{table_name}"'
        params: List[Any] = []
        if where:
            clauses = []
            for k in sorted(where.keys()):
                clauses.append(f'"{k}" = ?')
                params.append(self._serialize_value(table_name, k, where[k]))
            sql += " WHERE " + " AND ".join(clauses)
        if limit is not None:
            sql += f" LIMIT {int(limit)}"
        with self._engine.connect(self._database_id) as conn:  # type: ignore[arg-type]
            cur = conn.execute(sql, params)
            rows = [dict(row) for row in cur.fetchall()]
            return CrudResult(table=table_name, rowcount=len(rows), rows=rows)

    def update_record(
        self,
        table: str,
        where: Dict[str, Any],
        patch: Dict[str, Any],
        *,
        entity: Optional[str] = None,
    ) -> CrudResult:
        table_name = self._resolve_table(table, entity)
        if not where:
            raise ValueError("update_record requires non-empty where")
        patch = dict(patch)
        if "updated_at" in {c.column_name for c in self._tables[table_name].columns}:
            patch.setdefault("updated_at", datetime.now(timezone.utc).isoformat())
        set_cols = sorted(patch.keys())
        set_sql = ", ".join(f'"{c}" = ?' for c in set_cols)
        where_cols = sorted(where.keys())
        where_sql = " AND ".join(f'"{c}" = ?' for c in where_cols)
        params = [
            self._serialize_value(table_name, c, patch[c]) for c in set_cols
        ] + [
            self._serialize_value(table_name, c, where[c]) for c in where_cols
        ]
        sql = f'UPDATE "{table_name}" SET {set_sql} WHERE {where_sql}'
        with self._engine.connect(self._database_id) as conn:  # type: ignore[arg-type]
            cur = conn.execute(sql, params)
            conn.commit()
            return CrudResult(table=table_name, rowcount=cur.rowcount)

    def delete_record(
        self,
        table: str,
        where: Dict[str, Any],
        *,
        entity: Optional[str] = None,
    ) -> CrudResult:
        table_name = self._resolve_table(table, entity)
        if not where:
            raise ValueError("delete_record requires non-empty where")
        where_cols = sorted(where.keys())
        where_sql = " AND ".join(f'"{c}" = ?' for c in where_cols)
        params = [self._serialize_value(table_name, c, where[c]) for c in where_cols]
        sql = f'DELETE FROM "{table_name}" WHERE {where_sql}'
        with self._engine.connect(self._database_id) as conn:  # type: ignore[arg-type]
            cur = conn.execute(sql, params)
            conn.commit()
            return CrudResult(table=table_name, rowcount=cur.rowcount)

    def validate_record(
        self,
        entity: str,
        record: Dict[str, Any],
        *,
        partial: bool = False,
    ) -> List[str]:
        table = self.get_table_for_entity(entity)
        if table is None:
            return [f"No table for entity '{entity}'"]
        errors: List[str] = []
        col_names = {c.column_name for c in table.columns}
        for col in table.columns:
            if partial and col.column_name not in record:
                continue
            if (
                not col.nullable
                and col.column_name not in record
                and not col.primary_key
                and col.column_name not in ("created_at", "updated_at")
            ):
                errors.append(f"Missing required column '{col.column_name}'")
        for key in record:
            if key not in col_names and key not in ("id",):
                errors.append(f"Unknown field '{key}' for entity '{entity}'")
        return errors

    def _resolve_table(self, table: str, entity: Optional[str]) -> str:
        if entity:
            resolved = self._by_entity.get(entity)
            if resolved:
                return resolved
        if table in self._tables:
            return table
        raise KeyError(f"Unknown table or entity: table={table!r} entity={entity!r}")

    def _ensure_row_keys(self, table_name: str, record: Dict[str, Any]) -> None:
        from runtime.db.schema_compiler import normalize_sqlite_type

        table = self._tables[table_name]
        now = datetime.now(timezone.utc).isoformat()
        col_names = {c.column_name for c in table.columns}
        if "created_at" in col_names and "created_at" not in record:
            record["created_at"] = now
        if "updated_at" in col_names and "updated_at" not in record:
            record["updated_at"] = now

        pk_cols = [c for c in table.columns if c.primary_key]
        if len(pk_cols) == 1 and pk_cols[0].column_name not in record:
            col = pk_cols[0]
            if normalize_sqlite_type(col.sql_type) == "TEXT":
                record.setdefault(col.column_name, str(uuid4()))

    def _serialize_value(self, table_name: str, column: str, value: Any) -> Any:
        if isinstance(value, (dict, list)):
            return json.dumps(value, sort_keys=True)
        return value

    def _validate_tables(self, live) -> List[SchemaValidationIssue]:
        issues: List[SchemaValidationIssue] = []
        assert self._compiled is not None
        for name in self._compiled.creation_order:
            if name not in live.tables:
                issues.append(
                    SchemaValidationIssue(
                        code="RT-DB-001",
                        message=f"Table '{name}' missing in database",
                        table_name=name,
                        blocking=True,
                    )
                )
        return issues

    def _validate_columns(self, live) -> List[SchemaValidationIssue]:
        issues: List[SchemaValidationIssue] = []
        assert self._compiled is not None
        for name, compiled in self._compiled.table_by_name.items():
            if name not in live.tables:
                continue
            live_cols = live.tables[name].columns
            for col in compiled.columns:
                if col.name not in live_cols:
                    issues.append(
                        SchemaValidationIssue(
                            code="RT-DB-002",
                            message=f"Column '{col.name}' missing on '{name}'",
                            table_name=name,
                            column_name=col.name,
                            blocking=True,
                        )
                    )
                    continue
                lc = live_cols[col.name]
                from runtime.db.schema_compiler import types_compatible

                if not types_compatible(col, lc.type_decl, lc.notnull):
                    issues.append(
                        SchemaValidationIssue(
                            code="RT-DB-003",
                            message=(
                                f"Column '{name}.{col.name}' type mismatch: "
                                f"expected {col.sqlite_type}, got {lc.type_decl}"
                            ),
                            table_name=name,
                            column_name=col.name,
                            blocking=True,
                        )
                    )
        return issues

    def _validate_foreign_keys(self, conn: sqlite3.Connection) -> List[SchemaValidationIssue]:
        issues: List[SchemaValidationIssue] = []
        assert self._compiled is not None
        cur = conn.execute("PRAGMA foreign_key_check;")
        for row in cur.fetchall():
            issues.append(
                SchemaValidationIssue(
                    code="RT-DB-004",
                    message=f"Foreign key violation: {row}",
                    table_name=str(row[0]) if row else None,
                    blocking=True,
                )
            )
        for table in self._compiled.tables:
            for col in table.columns:
                if not col.foreign_key:
                    continue
                ref_table, ref_col = col.foreign_key.split(".", 1)
                if ref_table not in self._compiled.table_by_name:
                    issues.append(
                        SchemaValidationIssue(
                            code="RT-DB-005",
                            message=(
                                f"FK {table.name}.{col.name} references "
                                f"unknown table '{ref_table}'"
                            ),
                            table_name=table.name,
                            column_name=col.name,
                            blocking=True,
                        )
                    )
                elif ref_col not in {
                    c.name for c in self._compiled.table_by_name[ref_table].columns
                }:
                    issues.append(
                        SchemaValidationIssue(
                            code="RT-DB-006",
                            message=(
                                f"FK {table.name}.{col.name} references "
                                f"unknown column '{ref_table}.{ref_col}'"
                            ),
                            table_name=table.name,
                            column_name=col.name,
                            blocking=True,
                        )
                    )
        return issues
