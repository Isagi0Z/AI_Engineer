"""
phase1.intake
=============
Prompt Intake Layer — raw user prompt ingestion with normalization hooks.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

from core.contracts.base import UserPrompt

from .state import NormalizedPrompt, Phase1ExecutionState

# Optional hooks: name → callable(raw_text) → str
NormalizationHook = Callable[[str], str]


class PromptIntakeLayer:
    """
    First gate for Phase 1: validate and normalize raw prompts.

    Supports pluggable normalization hooks (e.g. PII redaction, locale).
    """

    def __init__(self, hooks: Optional[List[NormalizationHook]] = None) -> None:
        self._hooks: List[NormalizationHook] = list(hooks or [])

    def register_hook(self, hook: NormalizationHook) -> None:
        self._hooks.append(hook)

    def ingest(self, user_prompt: UserPrompt) -> Phase1ExecutionState:
        """Create initial execution state from a typed UserPrompt."""
        normalized = self.normalize(user_prompt.raw_text)
        return Phase1ExecutionState(user_prompt=user_prompt, normalized=normalized)

    def normalize(self, raw_text: str) -> NormalizedPrompt:
        text = raw_text.strip()
        noise: List[str] = []

        # Collapse whitespace
        collapsed = re.sub(r"\s+", " ", text)
        if collapsed != text:
            noise.append("collapsed_whitespace")

        # Apply custom hooks
        for hook in self._hooks:
            before = collapsed
            collapsed = hook(collapsed)
            if collapsed != before:
                noise.append(f"hook:{hook.__name__}")

        # Simple sentence segmentation
        segments = [
            s.strip()
            for s in re.split(r"(?<=[.!?])\s+", collapsed)
            if s.strip()
        ]

        return NormalizedPrompt(
            cleaned_text=collapsed,
            language=self._detect_language(collapsed),
            segments=segments or [collapsed],
            noise_removed=noise,
        )

    @staticmethod
    def _detect_language(text: str) -> str:
        if re.search(r"[\u0900-\u097F]", text):
            return "hi"
        if re.search(r"[\u4e00-\u9fff]", text):
            return "zh"
        return "en"
