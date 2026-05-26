"""
phase1.preprocessing.preprocessor
=================================
Cognitive preprocessor — wraps intake normalization for DAG node.
"""

from __future__ import annotations

from typing import Optional

from phase1.intake import PromptIntakeLayer
from phase1.state import Phase1ExecutionState


class CognitivePreprocessor:
    def __init__(self, intake: Optional[PromptIntakeLayer] = None) -> None:
        self._intake = intake or PromptIntakeLayer()

    def process(self, state: Phase1ExecutionState) -> Phase1ExecutionState:
        if state.normalized is None:
            state.normalized = self._intake.normalize(state.user_prompt.raw_text)
        return state
