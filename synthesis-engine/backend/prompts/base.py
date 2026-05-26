"""
prompts.base
==============
BasePromptTemplate — atomic prompt unit with metadata and rendering.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .types import PromptMetadata

# Jinja-lite: {{ slot_name }} — no logic, only substitution
_SLOT_PATTERN = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")


class BasePromptTemplate:
    """
    A single loadable prompt template.

    Body text uses {{ slot_name }} placeholders filled by PromptContextManager.
    Missing optional slots render as empty string; required slots raise.
    """

    def __init__(
        self,
        metadata: PromptMetadata,
        body: str,
        source_path: Optional[Path] = None,
    ) -> None:
        self.metadata = metadata
        self.body = body.strip()
        self.source_path = source_path

    @property
    def prompt_id(self) -> str:
        return self.metadata.prompt_id

    @property
    def layer(self):
        return self.metadata.layer

    def slot_names(self) -> Set[str]:
        """All {{ slot }} names referenced in the body."""
        return set(_SLOT_PATTERN.findall(self.body))

    def render(
        self,
        context: Dict[str, Any],
        *,
        strict: bool = True,
    ) -> str:
        """
        Substitute context slots into the template body.

        Args:
            context: slot_name → serialized value (str or JSON string)
            strict:  if True, raise on missing required_slots from metadata
        """
        if strict:
            for slot in self.metadata.required_slots:
                if slot not in context or context[slot] is None:
                    raise KeyError(
                        f"Prompt '{self.prompt_id}' requires context slot '{slot}'"
                    )

        def _replace(match: re.Match) -> str:
            name = match.group(1)
            if name not in context:
                if name in self.metadata.context_slots or name in self.metadata.required_slots:
                    return ""
                return match.group(0)   # leave unknown slots literal in dev
            value = context[name]
            if value is None:
                return ""
            if isinstance(value, str):
                return value
            return str(value)

        return _SLOT_PATTERN.sub(_replace, self.body)

    def render_system_block(self, context: Dict[str, Any], *, strict: bool = True) -> str:
        """Render body for inclusion as a system message segment."""
        return self.render(context, strict=strict)

    def describe(self) -> Dict[str, Any]:
        return {
            "prompt_id": self.prompt_id,
            "layer": self.metadata.layer.value,
            "role": self.metadata.role.value,
            "phase": self.metadata.phase,
            "output_schema": self.metadata.output_schema,
            "context_slots": self.metadata.context_slots,
            "source": str(self.source_path) if self.source_path else None,
        }
