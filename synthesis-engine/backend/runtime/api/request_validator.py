"""
runtime.api.request_validator
=============================
Validate request payloads against APISchemaObject definitions.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.contracts.phase3_contracts import APISchemaObject


class RequestValidator:
    """Contract-schema validation for incoming JSON bodies."""

    def __init__(self, schemas: Dict[str, APISchemaObject]) -> None:
        self._schemas = schemas

    def validate(
        self,
        schema_ref: Optional[str],
        body: Dict[str, Any],
        *,
        partial: bool = False,
    ) -> List[str]:
        if not schema_ref:
            return []
        schema = self._schemas.get(schema_ref)
        if schema is None:
            return [f"Unknown schema '{schema_ref}'"]

        errors: List[str] = []
        if not partial:
            for req in schema.required_fields:
                if req not in body:
                    errors.append(f"Missing required field '{req}'")

        for prop in schema.properties:
            if prop.property_name not in body:
                continue
            val = body[prop.property_name]
            if val is None and prop.nullable:
                continue
            if not _json_type_matches(prop.json_type, val):
                errors.append(
                    f"Field '{prop.property_name}' expected {prop.json_type}, "
                    f"got {type(val).__name__}"
                )
            if prop.enum_values and val not in prop.enum_values:
                errors.append(
                    f"Field '{prop.property_name}' must be one of {prop.enum_values}"
                )
        return errors


def _json_type_matches(json_type: str, value: Any) -> bool:
    mapping = {
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "object": dict,
        "array": list,
    }
    expected = mapping.get(json_type)
    if expected is None:
        return True
    return isinstance(value, expected)
