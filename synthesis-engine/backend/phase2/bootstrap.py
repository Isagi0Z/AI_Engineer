"""
phase2.bootstrap
================
Register Phase 2 pipeline, validators, and repair agents.
"""

from __future__ import annotations

from orchestration.registry import PhaseRegistry

from phase2.pipeline import Phase2Pipeline
from phase2.repair.replanner import ArchitecturalReplanner
from phase2.validators.api_validator import APIValidator
from phase2.validators.blueprint_validator import BlueprintValidator
from phase2.validators.rbac_validator import RBACValidator
from phase2.validators.workflow_validator import WorkflowValidator


def register_phase2(registry: PhaseRegistry) -> Phase2Pipeline:
    pipeline = Phase2Pipeline()
    registry.register_phase(pipeline)
    registry.register_validator(BlueprintValidator())
    registry.register_validator(APIValidator())
    registry.register_validator(RBACValidator())
    registry.register_validator(WorkflowValidator())
    registry.register_repair_agent(ArchitecturalReplanner())
    return pipeline
