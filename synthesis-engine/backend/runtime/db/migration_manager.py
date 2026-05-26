"""
runtime.db.migration_manager
============================
Compare live SQLite schema vs compiled contract; apply minimal ALTER ops.
"""

from __future__ import annotations

import sqlite3
from typing import Dict, List, Optional, Set

from runtime.db.models import (
    CompiledColumn,
    CompiledSchema,
    CompiledTable,
    LiveColumn,
    LiveSchema,
    LiveTable,
    MigrationOpType,
    MigrationOperation,
    MigrationPlan,
)
from runtime.db.schema_compiler import types_compatible


class MigrationManager:
    """Plan and apply in-place schema migrations without ORM migration files."""

    def introspect(self, conn: sqlite3.Connection) -> LiveSchema:
        live = LiveSchema()
        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
        for (name,) in cur.fetchall():
            table = LiveTable(name=name)
            info = conn.execute(f'PRAGMA table_info("{name}")').fetchall()
            for row in info:
                cid, col_name, col_type, notnull, default_val, pk = row
                table.columns[col_name] = LiveColumn(
                    name=col_name,
                    type_decl=col_type or "TEXT",
                    notnull=bool(notnull),
                    pk=bool(pk),
                    default_value=default_val,
                )
            live.tables[name] = table
        return live

    def plan(
        self,
        live: LiveSchema,
        target: CompiledSchema,
        *,
        rebuild_tables: Optional[Set[str]] = None,
    ) -> MigrationPlan:
        rebuild = set(rebuild_tables or ())
        ops: List[MigrationOperation] = []
        touched: List[str] = []
        preserved: List[str] = []

        ops.append(
            MigrationOperation(
                op_type=MigrationOpType.ENABLE_FOREIGN_KEYS,
                table_name="*",
                sql="PRAGMA foreign_keys = ON;",
                reason="ensure FK enforcement",
            )
        )

        target_names = set(target.table_by_name.keys())
        live_names = set(live.tables.keys())

        for name in sorted(target_names - live_names):
            table = target.table_by_name[name]
            ops.append(
                MigrationOperation(
                    op_type=MigrationOpType.CREATE_TABLE,
                    table_name=name,
                    sql=table.create_sql,
                    reason="new table from contract",
                )
            )
            for idx in table.index_sql:
                ops.append(
                    MigrationOperation(
                        op_type=MigrationOpType.CREATE_TABLE,
                        table_name=name,
                        sql=idx,
                        reason="index for new table",
                    )
                )
            touched.append(name)

        for name in sorted(live_names & target_names):
            if name in rebuild:
                ops.extend(self._rebuild_ops(name, target.table_by_name[name], live.tables[name]))
                touched.append(name)
                continue

            table = target.table_by_name[name]
            live_table = live.tables[name]
            table_ops, needs_rebuild = self._diff_table(name, table, live_table)

            if needs_rebuild or name in rebuild:
                ops.extend(self._rebuild_ops(name, table, live_table))
                touched.append(name)
            else:
                ops.extend(table_ops)
                if table_ops:
                    touched.append(name)
                else:
                    preserved.append(name)

        for name in sorted(live_names - target_names):
            preserved.append(name)

        return MigrationPlan(
            operations=ops,
            tables_touched=sorted(set(touched)),
            tables_preserved=sorted(set(preserved)),
        )

    def apply(self, conn: sqlite3.Connection, plan: MigrationPlan) -> None:
        for op in plan.operations:
            if op.op_type == MigrationOpType.REBUILD_TABLE:
                for stmt in op.sql.split(";\n"):
                    stmt = stmt.strip()
                    if stmt:
                        conn.execute(stmt)
            else:
                conn.execute(op.sql)
        conn.commit()

    def _diff_table(
        self,
        name: str,
        target: CompiledTable,
        live: LiveTable,
    ) -> tuple[List[MigrationOperation], bool]:
        ops: List[MigrationOperation] = []
        live_cols = set(live.columns.keys())
        target_cols = {c.name for c in target.columns}

        for col in target.columns:
            if col.name not in live_cols:
                if not col.nullable and col.default_sql is None and not col.primary_key:
                    return [], True
                alter = self._add_column_sql(name, col)
                ops.append(
                    MigrationOperation(
                        op_type=MigrationOpType.ADD_COLUMN,
                        table_name=name,
                        sql=alter,
                        reason=f"add column {col.name}",
                    )
                )
                continue

            live_col = live.columns[col.name]
            if not types_compatible(col, live_col.type_decl, live_col.notnull):
                return [], True
            if col.primary_key != live_col.pk:
                return [], True
            if not col.nullable and not live_col.notnull and not col.primary_key:
                return [], True

        if live_cols - target_cols:
            return [], True

        target_pk = set(target.primary_key_columns)
        live_pk = {c.name for c in live.columns.values() if c.pk}
        if target_pk != live_pk:
            return [], True

        return ops, False

    def _add_column_sql(self, table_name: str, col: CompiledColumn) -> str:
        parts = [f'"{col.name}"', col.sqlite_type]
        if not col.nullable:
            parts.append("NOT NULL")
        if col.unique:
            parts.append("UNIQUE")
        if col.default_sql is not None:
            parts.append(f"DEFAULT {col.default_sql}")
        return f'ALTER TABLE "{table_name}" ADD COLUMN {" ".join(parts)};'

    def _rebuild_ops(
        self,
        name: str,
        target: CompiledTable,
        live: LiveTable,
    ) -> List[MigrationOperation]:
        temp = f"__rebuild_{name}"
        common = sorted(set(live.columns.keys()) & {c.name for c in target.columns})
        col_list = ", ".join(f'"{c}"' for c in common)
        insert_cols = col_list if common else ""

        stmts = [
            f'DROP TABLE IF EXISTS "{temp}";',
            target.create_sql.replace(
                f'"{name}"',
                f'"{temp}"',
                1,
            ),
        ]
        if insert_cols:
            stmts.append(
                f'INSERT INTO "{temp}" ({insert_cols}) '
                f'SELECT {insert_cols} FROM "{name}";'
            )
        stmts.extend([
            f'DROP TABLE IF EXISTS "{name}";',
            f'ALTER TABLE "{temp}" RENAME TO "{name}";',
        ])
        for idx in target.index_sql:
            stmts.append(idx)

        return [
            MigrationOperation(
                op_type=MigrationOpType.REBUILD_TABLE,
                table_name=name,
                sql=";\n".join(stmts),
                reason="incompatible schema — selective rebuild",
                preserve_data=bool(insert_cols),
            )
        ]
