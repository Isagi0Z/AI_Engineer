"""
runtime.db.schema_compiler
==========================
Deterministic DBSchemaContract → SQLite DDL compilation.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from core.contracts.phase3_contracts import (
    ColumnDefinition,
    DBSchemaContract,
    TableDefinition,
)

from runtime.db.models import CompiledColumn, CompiledSchema, CompiledTable

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class SchemaCompiler:
    """Compile contracts to deterministic SQLite DDL (no ORM, no file emission)."""

    def compile(self, contract: DBSchemaContract) -> CompiledSchema:
        if contract.db_engine not in ("sqlite", ""):
            raise ValueError(
                f"runtime.db supports sqlite only, got '{contract.db_engine}'"
            )

        tables_raw = sorted(contract.tables, key=lambda t: t.table_name.lower())
        compiled: List[CompiledTable] = []
        entity_map: Dict[str, str] = {}

        for table in tables_raw:
            ct = self._compile_table(table)
            compiled.append(ct)
            entity_map[table.source_entity_name] = table.table_name

        table_by_name = {t.name: t for t in compiled}
        order = self._creation_order(compiled)

        return CompiledSchema(
            schema_version=contract.schema_version,
            db_engine="sqlite",
            tables=tuple(compiled),
            table_by_name=table_by_name,
            entity_to_table=entity_map,
            creation_order=order,
        )

    def _compile_table(self, table: TableDefinition) -> CompiledTable:
        _assert_identifier(table.table_name, "table_name")

        columns_sorted = self._stable_column_order(table.columns)
        compiled_cols: List[CompiledColumn] = []
        col_lines: List[str] = []
        index_sql: List[str] = []
        constraint_sql: List[str] = []
        pk_cols: List[str] = []

        for col in columns_sorted:
            cc = self._compile_column(col)
            compiled_cols.append(cc)
            col_lines.append(self._column_ddl(cc))
            if cc.primary_key:
                pk_cols.append(cc.name)
            if cc.indexed and not cc.primary_key:
                idx_name = f"idx_{table.table_name}_{cc.name}"
                index_sql.append(
                    f'CREATE INDEX IF NOT EXISTS "{idx_name}" '
                    f'ON "{table.table_name}" ("{cc.name}");'
                )

        if len(pk_cols) > 1:
            pk_expr = ", ".join(f'"{c}"' for c in sorted(pk_cols))
            col_lines.append(f"PRIMARY KEY ({pk_expr})")

        for col in compiled_cols:
            if col.foreign_key:
                ref_table, ref_col = col.foreign_key.split(".", 1)
                _assert_identifier(ref_table, "fk_table")
                _assert_identifier(ref_col, "fk_column")
                constraint_sql.append(
                    f'FOREIGN KEY ("{col.name}") REFERENCES "{ref_table}" ("{ref_col}")'
                )

        for raw in sorted(table.constraints or [], key=lambda c: json.dumps(c, sort_keys=True)):
            expr = self._constraint_to_sql(table.table_name, raw)
            if expr:
                constraint_sql.append(expr)

        inner = ",\n  ".join(col_lines + constraint_sql)
        create_sql = f'CREATE TABLE IF NOT EXISTS "{table.table_name}" (\n  {inner}\n);'

        return CompiledTable(
            name=table.table_name,
            source_entity=table.source_entity_name,
            columns=tuple(compiled_cols),
            primary_key_columns=tuple(sorted(pk_cols)),
            create_sql=create_sql,
            index_sql=tuple(sorted(index_sql)),
            constraint_sql=tuple(constraint_sql),
        )

    def _stable_column_order(self, columns: List[ColumnDefinition]) -> List[ColumnDefinition]:
        pks = [c for c in columns if c.primary_key]
        rest = [c for c in columns if not c.primary_key]
        pks.sort(key=lambda c: c.column_name.lower())
        rest.sort(key=lambda c: c.column_name.lower())
        return pks + rest

    def _compile_column(self, col: ColumnDefinition) -> CompiledColumn:
        _assert_identifier(col.column_name, "column_name")
        sqlite_type = normalize_sqlite_type(col.sql_type)
        default_sql = literal_default(col.default, sqlite_type)
        return CompiledColumn(
            name=col.column_name,
            sql_type=col.sql_type,
            sqlite_type=sqlite_type,
            nullable=col.nullable,
            primary_key=col.primary_key,
            unique=col.unique,
            indexed=col.indexed,
            foreign_key=col.foreign_key,
            default_sql=default_sql,
            check_expr=col.check_expr,
        )

    def _column_ddl(self, col: CompiledColumn) -> str:
        parts = [f'"{col.name}"', col.sqlite_type]
        if col.primary_key:
            parts.append("PRIMARY KEY")
        if not col.nullable and not col.primary_key:
            parts.append("NOT NULL")
        if col.unique and not col.primary_key:
            parts.append("UNIQUE")
        if col.default_sql is not None:
            parts.append(f"DEFAULT {col.default_sql}")
        if col.check_expr:
            parts.append(f"CHECK ({col.check_expr})")
        return " ".join(parts)

    def _constraint_to_sql(self, table_name: str, raw: Dict) -> Optional[str]:
        ctype = raw.get("type", "")
        if ctype != "unique":
            return None
        expr = (raw.get("expression") or "").strip()
        if not expr:
            return None
        match = re.match(r"unique\([A-Za-z_][\w]*\.(\w+)\)", expr, re.IGNORECASE)
        if match:
            col = match.group(1)
            _assert_identifier(col, "constraint_column")
            return f'UNIQUE ("{col}")'
        if re.match(r'^UNIQUE\s*\([^)]+\)\s*$', expr, re.IGNORECASE):
            return expr
        if re.match(r'^["\w][\w"]*(?:\s*,\s*["\w][\w"]*)+$', expr):
            return f"UNIQUE ({expr})"
        return None

    def _creation_order(self, tables: List[CompiledTable]) -> Tuple[str, ...]:
        names = {t.name for t in tables}
        deps: Dict[str, Set[str]] = {t.name: set() for t in tables}
        for t in tables:
            for col in t.columns:
                if col.foreign_key:
                    ref_table = col.foreign_key.split(".", 1)[0]
                    if ref_table in names and ref_table != t.name:
                        deps[t.name].add(ref_table)
        ordered: List[str] = []
        visiting: Set[str] = set()
        visited: Set[str] = set()

        def visit(name: str) -> None:
            if name in visited:
                return
            if name in visiting:
                return
            visiting.add(name)
            for dep in sorted(deps.get(name, ())):
                visit(dep)
            visiting.remove(name)
            visited.add(name)
            ordered.append(name)

        for name in sorted(names):
            visit(name)
        return tuple(ordered)


def normalize_sqlite_type(sql_type: str) -> str:
    """Map contract sql_type to deterministic SQLite storage class."""
    upper = sql_type.strip().upper()
    base = upper.split("(")[0].strip()
    mapping = {
        "VARCHAR": "TEXT",
        "CHAR": "TEXT",
        "TEXT": "TEXT",
        "STRING": "TEXT",
        "INTEGER": "INTEGER",
        "INT": "INTEGER",
        "BIGINT": "INTEGER",
        "SMALLINT": "INTEGER",
        "BOOLEAN": "INTEGER",
        "BOOL": "INTEGER",
        "REAL": "REAL",
        "FLOAT": "REAL",
        "DOUBLE": "REAL",
        "NUMERIC": "REAL",
        "DECIMAL": "REAL",
        "DATE": "TEXT",
        "DATETIME": "TEXT",
        "TIMESTAMP": "TEXT",
        "TIMESTAMPTZ": "TEXT",
        "TIME": "TEXT",
        "JSON": "TEXT",
        "UUID": "TEXT",
        "BLOB": "BLOB",
    }
    if base in mapping:
        return mapping[base]
    if "(" in upper and base in ("VARCHAR", "CHAR"):
        return "TEXT"
    return "TEXT"


def literal_default(value: Any, sqlite_type: str) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)) and sqlite_type in ("INTEGER", "REAL"):
        return str(value)
    if isinstance(value, (dict, list)):
        return "'" + json.dumps(value, sort_keys=True).replace("'", "''") + "'"
    escaped = str(value).replace("'", "''")
    return f"'{escaped}'"


def types_compatible(expected: CompiledColumn, actual_type: str, actual_notnull: bool) -> bool:
    exp = expected.sqlite_type.upper()
    act = normalize_sqlite_type(actual_type).upper()
    if exp == act:
        return True
    if exp in ("INTEGER", "REAL") and act in ("INTEGER", "REAL", "NUMERIC"):
        return True
    if exp == "TEXT" and act in ("TEXT", "VARCHAR", "CHAR", "DATE", "DATETIME"):
        return True
    return False


def _assert_identifier(name: str, label: str) -> None:
    if not _IDENTIFIER_RE.match(name):
        raise ValueError(f"Invalid SQL identifier for {label}: {name!r}")
