"""
phase1.preprocessing.canonicalizer
==================================
Semantic canonicalization — vocabulary normalization and intent hints.
"""

from __future__ import annotations

from phase1.extraction.heuristic_extractor import canonicalize_text
from phase1.state import CanonicalizedIntent, Phase1ExecutionState


class SemanticCanonicalizer:
    async def canonicalize(self, state: Phase1ExecutionState) -> Phase1ExecutionState:
        text = state.normalized.cleaned_text if state.normalized else state.user_prompt.raw_text
        state.canonical = canonicalize_text(text)
        return state
