"""
phase3.bootstrap
================
Register Phase 3 pipeline, validators, and repair agent.
"""

from __future__ import annotations

from orchestration.registry import PhaseRegistry

from phase3.pipeline import Phase3Pipeline
from phase3.repair.contract_repair import ContractRepairAgent
from phase3.validators.contract_compatibility import ContractCompatibilityValidator
from phase3.validators.semantic_consistency import SemanticConsistencyValidator
from phase3.validators.static_compiler import StaticCompilerValidator


def register_phase3(registry: PhaseRegistry) -> Phase3Pipeline:
    pipeline = Phase3Pipeline()
    registry.register_phase(pipeline)
    registry.register_validator(StaticCompilerValidator())
    registry.register_validator(SemanticConsistencyValidator())
    registry.register_validator(ContractCompatibilityValidator())
    registry.register_repair_agent(ContractRepairAgent())
    return pipeline
