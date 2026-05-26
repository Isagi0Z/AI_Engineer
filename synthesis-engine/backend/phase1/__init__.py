"""
phase1 — Semantic Understanding Engine

Transforms UserPrompt → ValidatedSemanticIR.
"""

from phase1.bootstrap import register_phase1
from phase1.pipeline import Phase1Pipeline

__all__ = ["Phase1Pipeline", "register_phase1"]
