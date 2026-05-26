"""
runtime.api.response_mapper
===========================
Map SQLite records to API response contract shapes.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.contracts.phase3_contracts import APISchemaObject, CompiledEndpoint


class ResponseMapper:
    """Project DB rows onto response schema property sets."""

    def __init__(self, schemas: Dict[str, APISchemaObject]) -> None:
        self._schemas = schemas

    def map_record(
        self,
        endpoint: CompiledEndpoint,
        row: Dict[str, Any],
    ) -> Dict[str, Any]:
        ref = endpoint.response_schema_ref
        if not ref:
            return dict(row)
        schema = self._schemas.get(ref)
        if schema is None:
            return dict(row)
        return self._project(schema, row)

    def map_list(
        self,
        endpoint: CompiledEndpoint,
        rows: List[Dict[str, Any]],
        *,
        total: Optional[int] = None,
    ) -> Dict[str, Any]:
        ref = endpoint.response_schema_ref
        if ref and ref.endswith("List"):
            items = [self.map_record(endpoint, r) for r in rows]
            return {"items": items, "total": total if total is not None else len(items)}
        return {"items": [self.map_record(endpoint, r) for r in rows], "total": len(rows)}

    def map_mutation_result(
        self,
        endpoint: CompiledEndpoint,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        data = self.map_record(endpoint, payload)
        return {
            "endpoint_id": endpoint.endpoint_id,
            "status": "ok",
            "entity_context": endpoint.entity_context,
            "data": data,
        }

    def _project(self, schema: APISchemaObject, row: Dict[str, Any]) -> Dict[str, Any]:
        if schema.schema_name.endswith("List"):
            return dict(row)
        out: Dict[str, Any] = {}
        prop_names = {p.property_name for p in schema.properties}
        if prop_names:
            for key in prop_names:
                if key in row:
                    out[key] = row[key]
        else:
            out = dict(row)
        if "id" in row and "id" not in out:
            out["id"] = row["id"]
        return out
