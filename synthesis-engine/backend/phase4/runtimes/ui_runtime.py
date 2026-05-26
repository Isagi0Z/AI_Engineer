"""
phase4.runtimes.ui_runtime
==========================
UIRuntime — interpret UISchemaContract into renderable page metadata.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from core.contracts.phase3_contracts import UISchemaContract


class PageMetadata(BaseModel):
    """Runtime-renderable page descriptor (not React components)."""

    page_id: str
    title: str
    route: str
    component_type: str
    entity_context: Optional[str] = None
    fields: List[Dict[str, Any]] = Field(default_factory=list)
    actions: List[str] = Field(default_factory=list)
    bindings: Dict[str, str] = Field(default_factory=dict)


class UIRuntime:
    """Build page metadata tree from UI schema + bindings."""

    def __init__(self) -> None:
        self._contract: Optional[UISchemaContract] = None
        self._pages: List[PageMetadata] = []

    def load(self, contract: UISchemaContract) -> None:
        self._contract = contract
        bindings = (contract.global_layout or {}).get("bindings", {})
        self._pages = []
        for comp in contract.components:
            route = f"/{comp.component_name.replace('_', '-')}"
            for nav in contract.navigation:
                if nav.get("component") == comp.component_name:
                    route = nav.get("path", route)
            self._pages.append(
                PageMetadata(
                    page_id=comp.component_name,
                    title=comp.title or comp.component_name,
                    route=route,
                    component_type=comp.component_type,
                    entity_context=comp.entity_context,
                    fields=[f.model_dump(mode="json") for f in comp.fields],
                    actions=list(comp.actions),
                    bindings={
                        k: v
                        for k, v in bindings.items()
                        if k == comp.component_name or v == comp.entity_context
                    },
                )
            )

    @property
    def pages(self) -> List[PageMetadata]:
        return list(self._pages)

    def get_page(self, page_id: str) -> Optional[PageMetadata]:
        return next((p for p in self._pages if p.page_id == page_id), None)

    def resolve_binding(self, component_name: str) -> Optional[str]:
        if not self._contract or not self._contract.global_layout:
            return None
        bindings = self._contract.global_layout.get("bindings", {})
        return bindings.get(component_name)

    def reload(self, contract: UISchemaContract) -> None:
        self.load(contract)
