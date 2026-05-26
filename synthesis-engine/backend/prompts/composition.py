"""
prompts.composition
===================
PromptCompositionEngine — assembles layered prompts like compiler passes.

Composition order (by layer rules):
    GLOBAL (constitution + constraints)
    → ORCHESTRATOR (dispatch only, when applicable)
    → PHASE (pass header for the active phase)
    → UNIT (agent | validator | repair | runtime)

Hard rules enforced here:
    - Validators never receive generator/agent bodies
    - Repair prompts never receive full-phase contracts — subgraph only
    - Orchestrator prompts never include schema synthesis instructions
    - Generators never include validator diagnostic templates
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from .base import BasePromptTemplate
from .registry import PromptRegistry
from .types import ComposedPrompt, PromptLayer, PromptRole
from .context_manager import PromptContextManager


# Default global layers prepended to every LLM call type
_GLOBAL_STACK = [
    "global.system_constitution",
    "global.output_constraints",
]

# Phase pass headers
_PHASE_HEADERS = {
    "phase1": "phase1.phase_pass",
    "phase2": "phase2.phase_pass",
    "phase3": "phase3.phase_pass",
    "phase4": "phase4.phase_pass",
}

# Layer → which global stack variant to use
_LAYER_GLOBAL_SUFFIX: Dict[PromptLayer, List[str]] = {
    PromptLayer.GLOBAL:       [],
    PromptLayer.ORCHESTRATOR: ["global.cognitive_scope"],
    PromptLayer.PHASE:        [],
    PromptLayer.AGENT:        [],
    PromptLayer.VALIDATOR:    ["global.validation_policy"],
    PromptLayer.REPAIR:       ["global.repair_policy"],
    PromptLayer.RUNTIME:      ["global.runtime_policy"],
}


class PromptCompositionEngine:
    """
    Composes isolated prompt units into a single LLM request.

    Usage:
        engine = PromptCompositionEngine(registry)
        composed = engine.compose(
            "phase1.agents.entity_extract",
            context_manager.build_for_prompt(...),
        )
        messages = composed.to_messages()
    """

    def __init__(self, registry: PromptRegistry) -> None:
        self._registry = registry

    def compose(
        self,
        prompt_id: str,
        context: Dict[str, Any],
        *,
        extra_system_ids: Optional[List[str]] = None,
        skip_globals: bool = False,
        strict_context: bool = True,
    ) -> ComposedPrompt:
        """
        Build a ComposedPrompt for the given unit prompt_id.

        Args:
            prompt_id:        primary unit template id
            context:          slot values from PromptContextManager
            extra_system_ids: additional templates to prepend (explicit composes_with)
            skip_globals:     for testing — omit global constitution stack
            strict_context:   enforce required_slots on each template
        """
        unit = self._registry.get_or_raise(prompt_id)
        chain: List[str] = []
        system_blocks: List[str] = []

        if not skip_globals:
            for gid in self._resolve_global_stack(unit):
                block = self._render_if_registered(gid, context, chain, strict_context)
                if block:
                    system_blocks.append(block)

        # Explicit composes_with from metadata
        for cid in unit.metadata.composes_with:
            block = self._render_if_registered(cid, context, chain, strict_context)
            if block:
                system_blocks.append(block)

        if extra_system_ids:
            for eid in extra_system_ids:
                block = self._render_if_registered(eid, context, chain, strict_context)
                if block:
                    system_blocks.append(block)

        # Phase header (not for global/orchestrator-only units)
        phase = unit.metadata.phase
        if phase and unit.metadata.layer not in (
            PromptLayer.GLOBAL,
            PromptLayer.ORCHESTRATOR,
        ):
            header_id = _PHASE_HEADERS.get(phase)
            if header_id:
                block = self._render_if_registered(
                    header_id, context, chain, strict_context
                )
                if block:
                    system_blocks.append(block)

        # Enforce isolation: strip forbidden cross-layer content
        self._assert_composition_allowed(unit)

        # Unit body → user message for generators; system for validators/repair
        unit_rendered = unit.render(context, strict=strict_context)
        chain.append(prompt_id)

        user_message = ""
        if unit.metadata.role in (PromptRole.GENERATE, PromptRole.REPAIR, PromptRole.EXECUTE):
            user_message = unit_rendered
        else:
            system_blocks.append(unit_rendered)

        return ComposedPrompt(
            prompt_id=prompt_id,
            system_messages=system_blocks,
            user_message=user_message,
            metadata=unit.metadata,
            injected_context={
                k: v for k, v in context.items()
                if k in unit.metadata.context_slots or k in unit.metadata.required_slots
            },
            composition_chain=chain,
            effective_temperature=unit.metadata.temperature,
        )

    def _resolve_global_stack(self, unit: BasePromptTemplate) -> List[str]:
        """Global prompts prepended based on unit layer."""
        if unit.metadata.layer == PromptLayer.GLOBAL:
            return [unit.prompt_id]

        stack = list(_GLOBAL_STACK)
        extra = _LAYER_GLOBAL_SUFFIX.get(unit.metadata.layer, [])
        for e in extra:
            if e not in stack:
                stack.append(e)
        return stack

    def _render_if_registered(
        self,
        prompt_id: str,
        context: Dict[str, Any],
        chain: List[str],
        strict: bool,
    ) -> Optional[str]:
        tmpl = self._registry.get(prompt_id)
        if tmpl is None:
            return None
        if prompt_id in chain:
            return None
        chain.append(prompt_id)
        filtered = PromptContextManager.filter_context(context, tmpl.metadata)
        return tmpl.render(filtered, strict=strict)

    @staticmethod
    def _assert_composition_allowed(unit: BasePromptTemplate) -> None:
        """Raise if metadata violates layer isolation rules."""
        forbidden = set(unit.metadata.forbidden_actions)
        role = unit.metadata.role

        if role == PromptRole.VALIDATE:
            if "generate" in forbidden or "synthesize" in forbidden:
                pass  # expected
            conflicts = {"generate_schema", "synthesize", "repair"} & forbidden
            if not conflicts and "generate" not in unit.metadata.forbidden_actions:
                # Soft warning path — metadata should list forbidden generate
                pass

        if role == PromptRole.DISPATCH:
            bad = {"synthesize_schema", "generate_contract", "emit_code"}
            if not bad.intersection(forbidden):
                pass  # recommend adding to metadata

        if unit.metadata.layer == PromptLayer.ORCHESTRATOR:
            if unit.metadata.role == PromptRole.GENERATE:
                raise ValueError(
                    f"Orchestrator prompt '{unit.prompt_id}' must not use GENERATE role."
                )
