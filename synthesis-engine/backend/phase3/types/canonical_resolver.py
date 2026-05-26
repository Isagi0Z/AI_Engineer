"""
phase3.types.canonical_resolver
=================================
Canonical type resolution — single source of truth for DB/API/UI types.
"""

from __future__ import annotations

from typing import Optional, Tuple

from core.contracts.enums import FieldType
from core.contracts.primitives import FieldDefinition


def field_type_to_sql(field: FieldDefinition) -> str:
    ft = field.field_type
    mapping = {
        FieldType.STRING: "VARCHAR(255)",
        FieldType.INTEGER: "INTEGER",
        FieldType.FLOAT: "REAL",
        FieldType.BOOLEAN: "BOOLEAN",
        FieldType.DATETIME: "TIMESTAMPTZ",
        FieldType.DATE: "DATE",
        FieldType.UUID: "VARCHAR(36)",
        FieldType.EMAIL: "VARCHAR(255)",
        FieldType.URL: "VARCHAR(2048)",
        FieldType.JSON: "JSON",
        FieldType.ENUM: "VARCHAR(64)",
        FieldType.REFERENCE: "VARCHAR(36)",
    }
    return mapping.get(ft, "TEXT")


def field_type_to_json(field: FieldDefinition) -> Tuple[str, Optional[str]]:
    ft = field.field_type
    mapping: dict[FieldType, Tuple[str, Optional[str]]] = {
        FieldType.STRING: ("string", None),
        FieldType.INTEGER: ("integer", None),
        FieldType.FLOAT: ("number", None),
        FieldType.BOOLEAN: ("boolean", None),
        FieldType.DATETIME: ("string", "date-time"),
        FieldType.DATE: ("string", "date"),
        FieldType.UUID: ("string", "uuid"),
        FieldType.EMAIL: ("string", "email"),
        FieldType.URL: ("string", "uri"),
        FieldType.JSON: ("object", None),
        FieldType.ENUM: ("string", None),
        FieldType.REFERENCE: ("string", "uuid"),
    }
    return mapping.get(ft, ("string", None))


def field_type_to_ui(field: FieldDefinition) -> str:
    ft = field.field_type
    mapping = {
        FieldType.STRING: "text",
        FieldType.INTEGER: "number",
        FieldType.FLOAT: "number",
        FieldType.BOOLEAN: "checkbox",
        FieldType.DATETIME: "datetime",
        FieldType.DATE: "date",
        FieldType.UUID: "text",
        FieldType.EMAIL: "email",
        FieldType.URL: "url",
        FieldType.JSON: "textarea",
        FieldType.ENUM: "select",
        FieldType.REFERENCE: "select",
    }
    return mapping.get(ft, "text")


def schema_name_for_entity(entity_name: str, suffix: str = "") -> str:
    base = entity_name.replace(" ", "")
    return f"{base}{suffix}" if suffix else base
