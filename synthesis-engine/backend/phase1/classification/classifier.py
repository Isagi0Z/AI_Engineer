"""
phase1.classification.classifier
================================
Intent and domain classifier.
"""

from __future__ import annotations

from core.contracts.enums import DomainType

from phase1.extraction.heuristic_extractor import classify_domain
from phase1.state import DomainClassification, Phase1ExecutionState


class IntentDomainClassifier:
    async def classify(self, state: Phase1ExecutionState) -> Phase1ExecutionState:
        text = state.canonical_text()
        state.classification = classify_domain(text)
        return state
