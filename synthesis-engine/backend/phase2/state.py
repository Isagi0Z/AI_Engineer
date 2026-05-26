"""
phase2.state
============
Phase2ExecutionState — working state for architectural synthesis DAG.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from core.contracts.enums import ArchitecturePattern
from core.contracts.phase1_contracts import ValidatedSemanticIR
from core.contracts.phase2_contracts import (
    APITopologySpec,
    ArchitectureDecision,
    ConsistencyConstraint,
    ExecutableSystemBlueprint,
    RBACArchitectureSpec,
    RuntimeCompositionPlan,
    ServiceDefinition,
    WorkflowArchitectureSpec,
)
from core.contracts.base import DependencyGraph


class Phase2ExecutionState(BaseModel):
    semantic_ir: ValidatedSemanticIR
    architecture_pattern: ArchitecturePattern = ArchitecturePattern.MODULAR_MONOLITH
    decisions: List[ArchitectureDecision] = Field(default_factory=list)
    services: List[ServiceDefinition] = Field(default_factory=list)
    api_topology: Optional[APITopologySpec] = None
    rbac_architecture: Optional[RBACArchitectureSpec] = None
    workflow_architecture: Optional[WorkflowArchitectureSpec] = None
    runtime_composition: Optional[RuntimeCompositionPlan] = None
    consistency_graph: DependencyGraph = Field(default_factory=DependencyGraph)
    consistency_constraints: List[ConsistencyConstraint] = Field(default_factory=list)
    blueprint: Optional[ExecutableSystemBlueprint] = None
    dirty_passes: List[str] = Field(default_factory=list)
