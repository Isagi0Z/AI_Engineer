"""
phase1.state
============
Phase1ExecutionState — mutable state threaded through the Phase 1 DAG.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from core.contracts.base import UserPrompt
from core.contracts.phase1_contracts import (
    ConstraintAgentOutput,
    EntityAgentOutput,
    FeatureAgentOutput,
    RBACAgentOutput,
    ValidatedSemanticIR,
    WorkflowAgentOutput,
)


class NormalizedPrompt(BaseModel):
    cleaned_text: str
    language: str = "en"
    segments: List[str] = Field(default_factory=list)
    noise_removed: List[str] = Field(default_factory=list)


class CanonicalizedIntent(BaseModel):
    canonical_text: str
    intent_hints: Dict[str, Any] = Field(default_factory=dict)
    ambiguity_flags: List[str] = Field(default_factory=list)
    glossary_terms: Dict[str, str] = Field(default_factory=dict)


class DomainClassification(BaseModel):
    primary_domain: str
    sub_domains: List[str] = Field(default_factory=list)
    confidence: float = 0.0
    intent_type: str = "create_app"
    rationale: Optional[str] = None


class OntologyContextPack(BaseModel):
    entries: List[Dict[str, Any]] = Field(default_factory=list)
    glossary: Dict[str, str] = Field(default_factory=dict)


class HierarchicalPlan(BaseModel):
    capabilities: List[str] = Field(default_factory=list)
    agent_scopes: Dict[str, List[str]] = Field(default_factory=dict)
    priorities: Dict[str, int] = Field(default_factory=dict)


class Phase1ExecutionState(BaseModel):
    """Working state for one Phase 1 run."""

    user_prompt: UserPrompt
    normalized: Optional[NormalizedPrompt] = None
    canonical: Optional[CanonicalizedIntent] = None
    classification: Optional[DomainClassification] = None
    ontology: Optional[OntologyContextPack] = None
    plan: Optional[HierarchicalPlan] = None

    entity_output: Optional[EntityAgentOutput] = None
    feature_output: Optional[FeatureAgentOutput] = None
    workflow_output: Optional[WorkflowAgentOutput] = None
    rbac_output: Optional[RBACAgentOutput] = None
    constraint_output: Optional[ConstraintAgentOutput] = None

    semantic_ir: Optional[ValidatedSemanticIR] = None

    # Selective repair: which agent passes to re-run
    dirty_agents: List[str] = Field(default_factory=list)

    def canonical_text(self) -> str:
        if self.canonical:
            return self.canonical.canonical_text
        return self.user_prompt.raw_text
