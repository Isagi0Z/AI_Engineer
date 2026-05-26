"""
phase3.types.type_registry
============================
Global registry of canonical field types for cross-contract references.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from core.contracts.primitives import FieldDefinition


class TypeRegistry:
    """Maps entity.field → canonical type key for dependency propagation."""

    def __init__(self) -> None:
        self._keys: Dict[str, str] = {}

    def register(self, entity_name: str, field: FieldDefinition) -> str:
        key = f"{entity_name}.{field.name}"
        self._keys[key] = f"{field.field_type.value}"
        return key

    def resolve(self, entity_name: str, field_name: str) -> Optional[str]:
        return self._keys.get(f"{entity_name}.{field_name}")

    def all_keys(self) -> Dict[str, str]:
        return dict(self._keys)

    @classmethod
    def from_entities(cls, entities: list) -> "TypeRegistry":
        reg = cls()
        for ent in entities:
            for field in ent.fields:
                reg.register(ent.name, field)
        return reg
