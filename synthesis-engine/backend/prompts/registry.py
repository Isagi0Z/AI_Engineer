"""
prompts.registry
================
PromptRegistry — central index of all prompt templates.

Compiler analogy: PassRegistry — lookup passes by name, phase, and role.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .base import BasePromptTemplate
from .loader import PromptLoader
from .types import PromptLayer, PromptRole


class PromptRegistry:
    """
    In-memory registry of prompt templates.

    Thread-safe for reads after initial load (registrations at startup only).
    """

    def __init__(self) -> None:
        self._templates: Dict[str, BasePromptTemplate] = {}
        self._by_layer: Dict[PromptLayer, List[str]] = {}
        self._by_phase: Dict[str, List[str]] = {}

    # ── Registration ───────────────────────────────────────────────────────

    def register(self, template: BasePromptTemplate) -> None:
        pid = template.prompt_id
        self._templates[pid] = template

        layer = template.metadata.layer
        self._by_layer.setdefault(layer, [])
        if pid not in self._by_layer[layer]:
            self._by_layer[layer].append(pid)

        phase = template.metadata.phase
        if phase:
            self._by_phase.setdefault(phase, [])
            if pid not in self._by_phase[phase]:
                self._by_phase[phase].append(pid)

    def load_from_disk(self, root: Optional[str] = None) -> int:
        """Load all templates from the prompts directory. Returns count loaded."""
        loader = PromptLoader(root)
        count = 0
        for tmpl in loader.load_all().values():
            self.register(tmpl)
            count += 1
        return count

    # ── Lookup ───────────────────────────────────────────────────────────

    def get(self, prompt_id: str) -> Optional[BasePromptTemplate]:
        return self._templates.get(prompt_id)

    def get_or_raise(self, prompt_id: str) -> BasePromptTemplate:
        tmpl = self._templates.get(prompt_id)
        if tmpl is None:
            raise KeyError(
                f"Prompt '{prompt_id}' not registered. "
                f"Available: {sorted(self._templates.keys())[:20]}..."
            )
        return tmpl

    def list_by_layer(self, layer: PromptLayer) -> List[BasePromptTemplate]:
        ids = self._by_layer.get(layer, [])
        return [self._templates[i] for i in ids]

    def list_by_phase(self, phase: str) -> List[BasePromptTemplate]:
        ids = self._by_phase.get(phase, [])
        return [self._templates[i] for i in ids]

    def list_by_role(self, role: PromptRole) -> List[BasePromptTemplate]:
        return [t for t in self._templates.values() if t.metadata.role == role]

    def registered_ids(self) -> List[str]:
        return sorted(self._templates.keys())

    def describe(self) -> Dict[str, object]:
        return {
            "total": len(self._templates),
            "by_layer": {k.value: len(v) for k, v in self._by_layer.items()},
            "by_phase": {k: len(v) for k, v in self._by_phase.items()},
        }
