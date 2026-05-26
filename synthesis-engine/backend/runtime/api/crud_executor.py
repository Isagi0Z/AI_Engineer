"""
runtime.api.crud_executor
=========================
Runtime CRUD execution against SQLiteRuntime (contract-driven).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.contracts.phase3_contracts import CompiledEndpoint

from runtime.api.response_mapper import ResponseMapper


class CrudExecutor:
    """Execute CRUD operations via DBRuntime facade → SQLiteRuntime."""

    def __init__(self, db_runtime: Any, mapper: ResponseMapper) -> None:
        self._db = db_runtime
        self._mapper = mapper

    def list_records(
        self,
        endpoint: CompiledEndpoint,
        *,
        limit: int = 100,
        query: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        entity, table_name = self._resolve_entity(endpoint)
        where = self._query_to_where(query) if query else None
        result = self._db.fetch_records(
            table_name,
            entity=entity,
            where=where,
            limit=limit,
        )
        rows = result.rows or []
        return self._mapper.map_list(endpoint, rows, total=len(rows))

    def get_record(
        self,
        endpoint: CompiledEndpoint,
        record_id: str,
        *,
        pk: Optional[str] = None,
    ) -> Dict[str, Any]:
        entity, table_name = self._resolve_entity(endpoint)
        pk_col = pk or self._primary_key(entity)
        rows = self._db.fetch_records(
            table_name,
            entity=entity,
            where={pk_col: record_id},
        ).rows or []
        if not rows:
            raise KeyError(f"Record not found: {entity}/{record_id}")
        return self._mapper.map_mutation_result(endpoint, rows[0])

    def create_record(
        self,
        endpoint: CompiledEndpoint,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        entity, table_name = self._resolve_entity(endpoint)
        row = dict(payload)
        self._db.insert_record(table_name, row, entity=entity)
        return self._mapper.map_mutation_result(endpoint, row)

    def update_record(
        self,
        endpoint: CompiledEndpoint,
        record_id: str,
        patch: Dict[str, Any],
        *,
        pk: Optional[str] = None,
    ) -> Dict[str, Any]:
        entity, table_name = self._resolve_entity(endpoint)
        pk_col = pk or self._primary_key(entity)
        clean = {k: v for k, v in patch.items() if k != pk_col}
        self._db.update_record(table_name, {pk_col: record_id}, clean, entity=entity)
        rows = self._db.fetch_records(
            table_name, entity=entity, where={pk_col: record_id}
        ).rows or []
        row = rows[0] if rows else {pk_col: record_id, **clean}
        return self._mapper.map_mutation_result(endpoint, row)

    def delete_record(
        self,
        endpoint: CompiledEndpoint,
        record_id: str,
        *,
        pk: Optional[str] = None,
    ) -> Dict[str, Any]:
        entity, table_name = self._resolve_entity(endpoint)
        pk_col = pk or self._primary_key(entity)
        self._db.delete_record(table_name, {pk_col: record_id}, entity=entity)
        return self._mapper.map_mutation_result(
            endpoint, {pk_col: record_id, "deleted": True}
        )

    def primary_key(self, entity: str) -> str:
        return self._primary_key(entity)

    def list_tables(self) -> List[str]:
        return self._db.list_tables()

    def fetch_table_rows(
        self,
        table_name: str,
        *,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        result = self._db.fetch_records(table_name, limit=limit)
        return result.rows or []

    def _resolve_entity(self, endpoint: CompiledEndpoint) -> tuple[str, str]:
        if not endpoint.entity_context:
            raise ValueError(f"Endpoint '{endpoint.endpoint_id}' has no entity_context")
        entity = endpoint.entity_context
        table_def = self._db.get_table_for_entity(entity)
        if table_def is None:
            raise ValueError(f"No table for entity '{entity}'")
        return entity, table_def.table_name

    def _primary_key(self, entity: str) -> str:
        table_def = self._db.get_table_for_entity(entity)
        if table_def is None:
            return "id"
        for col in table_def.columns:
            if col.primary_key:
                return col.column_name
        return "id"

    @staticmethod
    def _query_to_where(query: Dict[str, Any]) -> Dict[str, Any]:
        skip = {"limit", "offset", "sort"}
        return {k: v for k, v in query.items() if k not in skip}
