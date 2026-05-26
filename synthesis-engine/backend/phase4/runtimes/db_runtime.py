"""
phase4.runtimes.db_runtime
==========================
DBRuntime — facade over contract-driven SQLite interpreter.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.contracts.phase3_contracts import DBSchemaContract, TableDefinition

from runtime.db.sqlite_runtime import SqliteRuntime


class DBRuntime:
    """Interpret DBSchemaContract as live SQLite tables + CRUD."""

    def __init__(self, database_id: Optional[str] = None) -> None:
        self._sqlite = SqliteRuntime(database_id=database_id)

    @property
    def sqlite(self) -> SqliteRuntime:
        return self._sqlite

    @property
    def database_id(self) -> Optional[str]:
        return self._sqlite.database_id

    def load(self, contract: DBSchemaContract) -> None:
        self._sqlite.load(contract)
        if contract.migration_strategy != "none":
            self._sqlite.create_all_tables()

    def create_all_tables(self) -> bool:
        result = self._sqlite.create_all_tables()
        return result.passed

    def validate_schema(self):
        return self._sqlite.validate_schema()

    def hot_reload_schema(
        self,
        contract: Optional[DBSchemaContract] = None,
        *,
        rebuild_tables: Optional[List[str]] = None,
    ):
        return self._sqlite.hot_reload_schema(
            contract, rebuild_tables=rebuild_tables
        )

    def rebuild_tables(self, table_names: List[str]):
        return self._sqlite.rebuild_tables(table_names)

    def get_table(self, name: str) -> Optional[TableDefinition]:
        return self._sqlite.get_table(name)

    def get_table_for_entity(self, entity: str) -> Optional[TableDefinition]:
        return self._sqlite.get_table_for_entity(entity)

    def list_tables(self) -> List[str]:
        return self._sqlite.list_tables()

    def validate_record(
        self,
        entity: str,
        record: Dict[str, Any],
        *,
        partial: bool = False,
    ) -> List[str]:
        return self._sqlite.validate_record(entity, record, partial=partial)

    def insert_record(
        self,
        table: str,
        record: Dict[str, Any],
        *,
        entity: Optional[str] = None,
    ):
        return self._sqlite.insert_record(table, record, entity=entity)

    def fetch_records(
        self,
        table: str,
        *,
        entity: Optional[str] = None,
        where: Optional[Dict[str, Any]] = None,
        limit: Optional[int] = None,
    ):
        return self._sqlite.fetch_records(
            table, entity=entity, where=where, limit=limit
        )

    def update_record(
        self,
        table: str,
        where: Dict[str, Any],
        patch: Dict[str, Any],
        *,
        entity: Optional[str] = None,
    ):
        return self._sqlite.update_record(
            table, where, patch, entity=entity
        )

    def delete_record(
        self,
        table: str,
        where: Dict[str, Any],
        *,
        entity: Optional[str] = None,
    ):
        return self._sqlite.delete_record(table, where, entity=entity)
