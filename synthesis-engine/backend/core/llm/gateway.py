"""
core.llm.gateway
================
LLMGateway — structured generation via prompt composition engine.

Supports:
- Deterministic heuristic mode (no API key) for tests and offline runs
- Optional OpenAI structured outputs when OPENAI_API_KEY is set
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional, Type, TypeVar

from pydantic import BaseModel

from prompts import PromptCompositionEngine, PromptContextManager, PromptRegistry

from .structured import parse_structured

T = TypeVar("T", bound=BaseModel)


class LLMGateway:
    """
    Unified LLM invocation with layered prompt composition.

    deterministic=True forces heuristic synthesis (stable, no network).
    """

    def __init__(
        self,
        registry: PromptRegistry,
        *,
        deterministic: Optional[bool] = None,
        model: str = "gpt-4o-mini",
        temperature_override: Optional[float] = None,
    ) -> None:
        self._registry = registry
        self._composer = PromptCompositionEngine(registry)
        self._model = model
        self._temperature_override = temperature_override
        if deterministic is None:
            deterministic = not bool(os.environ.get("OPENAI_API_KEY"))
        self._deterministic = deterministic

    @property
    def is_deterministic(self) -> bool:
        return self._deterministic

    async def invoke_structured(
        self,
        prompt_id: str,
        output_model: Type[T],
        context_manager: PromptContextManager,
        *,
        extra_context: Optional[Dict[str, Any]] = None,
        heuristic_payload: Optional[Dict[str, Any]] = None,
    ) -> T:
        """
        Compose prompts, call LLM (or heuristic), return validated model.
        """
        template = self._registry.get_or_raise(prompt_id)
        ctx = context_manager.build_for_prompt(
            template.metadata,
            extra=extra_context,
        )
        composed = self._composer.compose(prompt_id, ctx)

        if self._deterministic:
            if heuristic_payload is None:
                raise ValueError(
                    f"Deterministic mode requires heuristic_payload for {prompt_id}"
                )
            return output_model.model_validate(heuristic_payload)

        text = await self._call_openai(composed.to_messages(), composed.effective_temperature)
        return parse_structured(text, output_model)

    async def invoke_text(
        self,
        prompt_id: str,
        context_manager: PromptContextManager,
        *,
        extra_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        template = self._registry.get_or_raise(prompt_id)
        ctx = context_manager.build_for_prompt(template.metadata, extra=extra_context)
        composed = self._composer.compose(prompt_id, ctx)
        if self._deterministic:
            return composed.user_message or "\n".join(composed.system_messages)
        return await self._call_openai(composed.to_messages(), composed.effective_temperature)

    async def _call_openai(self, messages: list, temperature: float) -> str:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set and deterministic=False")

        try:
            from openai import AsyncOpenAI
        except ImportError as exc:
            raise RuntimeError("Install openai package for LLM mode") from exc

        client = AsyncOpenAI(api_key=api_key)
        temp = self._temperature_override if self._temperature_override is not None else temperature
        response = await client.chat.completions.create(
            model=self._model,
            messages=messages,
            temperature=temp,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or "{}"
        return content
