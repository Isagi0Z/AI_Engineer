"""
prompts.context_manager
========================
PromptContextManager — selective, dependency-aware context injection.

Only slots declared in a prompt's metadata are visible during render.
This prevents unrelated phase artifacts from leaking into narrow passes.

Future: MCP tool results map into mcp_tool_slots by name.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Set
from uuid import UUID

from .types import PromptMetadata


def _serialize(value: Any) -> str:
    """Stable string form for prompt injection."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, indent=2, default=_json_default)
    if isinstance(value, UUID):
        return str(value)
    if hasattr(value, "model_dump"):
        return json.dumps(value.model_dump(mode="json"), indent=2, default=_json_default)
    return str(value)


def _json_default(obj: Any) -> Any:
    if isinstance(obj, UUID):
        return str(obj)
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


class PromptContextManager:
    """
    Builds and filters context dictionaries for prompt composition.

    Maintains a run-scoped store of named artifacts (IR slices, subgraphs,
    validation reports, ontology snippets) and exposes only what each pass needs.
    """

    def __init__(self, run_id: Optional[UUID] = None) -> None:
        self.run_id = run_id
        self._store: Dict[str, Any] = {}

    # ── Store management ───────────────────────────────────────────────────

    def put(self, slot: str, value: Any) -> None:
        """Register a context artifact by slot name."""
        self._store[slot] = value

    def put_many(self, values: Dict[str, Any]) -> None:
        for k, v in values.items():
            self.put(k, v)

    def get(self, slot: str, default: Any = None) -> Any:
        return self._store.get(slot, default)

    def has(self, slot: str) -> bool:
        return slot in self._store

    # ── Selective builders ─────────────────────────────────────────────────

    def build_for_prompt(
        self,
        metadata: PromptMetadata,
        *,
        extra: Optional[Dict[str, Any]] = None,
        subgraph_only: bool = False,
    ) -> Dict[str, str]:
        """
        Build a stringified context dict for a specific prompt unit.

        Args:
            metadata:      prompt metadata declaring allowed context_slots
            extra:         additional ephemeral values for this call only
            subgraph_only: if True, strip full_contract slots when
                           repair_subgraph is present (repair isolation)
        """
        allowed = set(metadata.context_slots) | set(metadata.required_slots)
        allowed |= set(metadata.mcp_tool_slots)

        if subgraph_only and "repair_subgraph" in self._store:
            # Repair isolation: prefer minimal subgraph over full phase output
            allowed -= {
                "full_semantic_ir",
                "full_blueprint",
                "full_app_spec",
                "upstream_phase_contract",
            }

        result: Dict[str, str] = {}
        for slot in allowed:
            if slot in self._store:
                result[slot] = _serialize(self._store[slot])

        if extra:
            for k, v in extra.items():
                if not allowed or k in allowed:
                    result[k] = _serialize(v)

        for req in metadata.required_slots:
            if req not in result or not result[req]:
                raise KeyError(
                    f"Required context slot '{req}' missing for prompt "
                    f"'{metadata.prompt_id}'"
                )

        return result

    def build_subgraph_context(
        self,
        metadata: PromptMetadata,
        target_node_ids: List[UUID],
        contract_slice: Any,
        violations: Optional[List[Any]] = None,
    ) -> Dict[str, str]:
        """
        Dependency-aware repair context — ONLY affected subgraph + diagnostics.
        """
        self.put("repair_subgraph", contract_slice)
        self.put("target_node_ids", [str(n) for n in target_node_ids])
        if violations is not None:
            self.put("validation_violations", violations)
        return self.build_for_prompt(metadata, subgraph_only=True)

    def build_agent_context(
        self,
        metadata: PromptMetadata,
        *,
        canonicalized_prompt: str,
        planner_subtree: Optional[Any] = None,
        ontology_snippets: Optional[List[Any]] = None,
        dependency_slice: Optional[Any] = None,
    ) -> Dict[str, str]:
        """Phase 1 multi-agent extraction — narrow semantic scope."""
        self.put("canonicalized_prompt", canonicalized_prompt)
        if planner_subtree is not None:
            self.put("planner_subtree", planner_subtree)
        if ontology_snippets is not None:
            self.put("ontology_snippets", ontology_snippets)
        if dependency_slice is not None:
            self.put("dependency_slice", dependency_slice)
        return self.build_for_prompt(metadata)

    @staticmethod
    def filter_context(
        context: Dict[str, Any],
        metadata: PromptMetadata,
    ) -> Dict[str, Any]:
        """Keep only slots this template is allowed to see."""
        allowed = (
            set(metadata.context_slots)
            | set(metadata.required_slots)
            | set(metadata.mcp_tool_slots)
        )
        if not allowed:
            return dict(context)
        return {k: v for k, v in context.items() if k in allowed}

    def snapshot(self) -> Dict[str, str]:
        """Serialize entire store (for debugging / audit)."""
        return {k: _serialize(v) for k, v in self._store.items()}
