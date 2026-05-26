"""
core.contracts.phase1_contracts
================================
Phase 1 output contract: ValidatedSemanticIR

Compiler analogy: Lexing + Parsing + Semantic Analysis pass.
  Input  → UserPrompt (raw natural language)
  Output → ValidatedSemanticIR (normalized, structured, dependency-linked)

What this contract represents:
    The ValidatedSemanticIR is the system's first deterministic understanding
    of the user's intent. It is NOT yet an architecture — it is a semantic
    model of the problem domain.

    Think of it as the Symbol Table + AST produced by a compiler's frontend:
    - entities         ≈ type declarations
    - features         ≈ procedure signatures
    - workflows        ≈ control flow graphs
    - roles            ≈ access control annotations
    - constraints      ≈ preconditions / postconditions
    - dependency_graph ≈ symbol reference graph

How it supports compiler-style orchestration:
    1. Every list member is a SynthesisNode with a stable node_id.
    2. The embedded dependency_graph encodes which entities are referenced
       by which features, so Phase 2 can determine synthesis order.
    3. dirty_node_ids (inherited from PhaseContract) allows Phase 1 to
       re-run ONLY the agents whose outputs were invalidated, not the
       entire extraction pipeline.
    4. ambiguities surface unresolved decisions for human review without
       blocking the pipeline — Phase 2 continues with assumed values.
"""

from __future__ import annotations

from typing import Dict, List, Optional
from uuid import UUID

from pydantic import Field

from .base import DependencyGraph, PhaseContract
from .enums import DomainType
from .primitives import (
    AmbiguityRecord,
    AssumptionRecord,
    ConstraintDefinition,
    EntityDefinition,
    EventDefinition,
    FeatureDefinition,
    RoleDefinition,
    WorkflowDefinition,
)


# ---------------------------------------------------------------------------
# Agent Output Contracts
# ---------------------------------------------------------------------------

class AgentExtractionResult(PhaseContract):
    """
    Typed output from a single semantic extraction agent.

    Each of the five extraction agents (Entity, Feature, Workflow, RBAC,
    Constraint) produces one of these. The CrossAgentReconciler merges
    them into the ValidatedSemanticIR.

    agent_name identifies which agent produced this result, enabling
    targeted repair: if the EntityAgent's output fails validation,
    ONLY the EntityAgent is re-run — not all five agents.
    """
    agent_name:   str
    confidence:   float = Field(ge=0.0, le=1.0, default=1.0)
    raw_output:   Optional[str] = None     # stored for repair prompt construction
    parse_errors: List[str] = Field(default_factory=list)


class EntityAgentOutput(AgentExtractionResult):
    """Output produced by the EntityAgent."""
    entities:      List[EntityDefinition]  = Field(default_factory=list)
    relationships: List[str]               = Field(default_factory=list)   # raw, reconciled later
    agent_name:    str                     = "entity_agent"


class FeatureAgentOutput(AgentExtractionResult):
    """Output produced by the FeatureAgent."""
    features:   List[FeatureDefinition] = Field(default_factory=list)
    agent_name: str                     = "feature_agent"


class WorkflowAgentOutput(AgentExtractionResult):
    """Output produced by the WorkflowAgent."""
    workflows:  List[WorkflowDefinition] = Field(default_factory=list)
    events:     List[EventDefinition]    = Field(default_factory=list)
    agent_name: str                      = "workflow_agent"


class RBACAgentOutput(AgentExtractionResult):
    """Output produced by the RBACAgent."""
    roles:      List[RoleDefinition] = Field(default_factory=list)
    agent_name: str                  = "rbac_agent"


class ConstraintAgentOutput(AgentExtractionResult):
    """Output produced by the ConstraintAgent."""
    constraints: List[ConstraintDefinition] = Field(default_factory=list)
    agent_name:  str                        = "constraint_agent"


# ---------------------------------------------------------------------------
# Reconciliation Layer
# ---------------------------------------------------------------------------

class ReconciliationRecord(PhaseContract):
    """
    Audit record of how the CrossAgentReconciler resolved conflicts.

    When two agents produce conflicting outputs (e.g. EntityAgent and
    FeatureAgent disagree on field names), the reconciler picks one and
    records both candidates here. This feeds back into the repair system:
    if the chosen candidate later fails Phase 2 validation, the reconciler
    can be instructed to try the other candidate instead.
    """
    conflict_description: str
    agent_a:              str
    agent_b:              str
    candidate_a:          Optional[str] = None    # JSON representation
    candidate_b:          Optional[str] = None
    chosen:               str           = ""
    resolution_rationale: str           = ""


# ---------------------------------------------------------------------------
# ValidatedSemanticIR — Phase 1 Output Contract
# ---------------------------------------------------------------------------

class ValidatedSemanticIR(PhaseContract):
    """
    The complete, validated semantic understanding of the user's intent.

    This is the ONLY output of Phase 1 and the ONLY input to Phase 2.
    Nothing from Phase 1's internal agents crosses the phase boundary
    except through this contract.

    Structure:

      domain          → what kind of application this is
      entities        → the domain's data model atoms
      features        → user-facing capabilities
      workflows       → process flows and state machines
      roles           → RBAC principals
      events          → event bus signals
      constraints     → business rules and invariants
      dependency_graph → how all of the above relate to each other
      assumptions     → inferred values (auditable, overridable)
      ambiguities     → unresolved decisions (surfaced to user)
      reconciliation_log → how agent conflicts were resolved

    Compiler analogy:
      domain          ≈ compilation target
      entities        ≈ type declarations
      features        ≈ module / package declarations
      workflows       ≈ procedure bodies
      roles           ≈ visibility annotations
      constraints     ≈ contract assertions
      dependency_graph ≈ import graph / call graph
    """
    phase: str = "phase1"

    # Domain classification
    domain:              DomainType           = DomainType.CUSTOM
    domain_confidence:   float               = Field(ge=0.0, le=1.0, default=0.0)
    domain_rationale:    Optional[str]       = None

    # Semantic extractions
    entities:    List[EntityDefinition]      = Field(default_factory=list)
    features:    List[FeatureDefinition]     = Field(default_factory=list)
    workflows:   List[WorkflowDefinition]    = Field(default_factory=list)
    roles:       List[RoleDefinition]        = Field(default_factory=list)
    events:      List[EventDefinition]       = Field(default_factory=list)
    constraints: List[ConstraintDefinition]  = Field(default_factory=list)

    # Dependency graph — consumed by Phase 2 for synthesis ordering
    dependency_graph: DependencyGraph        = Field(default_factory=DependencyGraph)

    # Inference artifacts
    assumptions:        List[AssumptionRecord]     = Field(default_factory=list)
    ambiguities:        List[AmbiguityRecord]       = Field(default_factory=list)
    reconciliation_log: List[ReconciliationRecord]  = Field(default_factory=list)

    # Raw agent outputs — preserved for repair prompt construction
    agent_outputs: Dict[str, str] = Field(
        default_factory=dict,
        description="Maps agent_name → serialized AgentExtractionResult. "
                    "Preserved so the repair loop can inject the failing output "
                    "into a repair prompt without re-running the full agent.",
    )

    # Quality metrics
    extraction_coverage:  float = Field(ge=0.0, le=1.0, default=0.0,
                                        description="Fraction of user intent captured by agents.")
    semantic_confidence:  float = Field(ge=0.0, le=1.0, default=0.0,
                                        description="Overall confidence of the semantic extraction.")
    unresolved_count:     int   = Field(default=0, ge=0,
                                        description="Number of unresolved ambiguities remaining.")

    # Convenience accessors
    def get_entity_by_name(self, name: str) -> Optional[EntityDefinition]:
        return next((e for e in self.entities if e.name == name), None)

    def get_feature_by_name(self, name: str) -> Optional[FeatureDefinition]:
        return next((f for f in self.features if f.name == name), None)

    def get_workflow_by_name(self, name: str) -> Optional[WorkflowDefinition]:
        return next((w for w in self.workflows if w.name == name), None)

    def get_role_by_name(self, name: str) -> Optional[RoleDefinition]:
        return next((r for r in self.roles if r.name == name), None)

    def entity_ids(self) -> List[UUID]:
        return [e.node_id for e in self.entities]

    def feature_ids(self) -> List[UUID]:
        return [f.node_id for f in self.features]

    def has_ambiguities(self) -> bool:
        return len(self.ambiguities) > 0

    def has_unresolved_ambiguities(self) -> bool:
        return any(a.chosen_value is None for a in self.ambiguities)
