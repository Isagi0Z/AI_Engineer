"""
phase1.bootstrap
================
Register Phase 1 pipeline, validators, and repair agents with PhaseRegistry.
"""

from __future__ import annotations

from core.llm.gateway import LLMGateway
from orchestration.registry import PhaseRegistry
from prompts import create_default_registry

from phase1.pipeline import Phase1Pipeline
from phase1.repair.semantic_repair import SemanticRepairAgent
from phase1.validators.assumption_engine import AssumptionEngine
from phase1.validators.ir_validator import IRValidator
from phase1.validators.semantic_validator import SemanticValidator


def register_phase1(
    registry: PhaseRegistry,
    gateway: LLMGateway | None = None,
) -> Phase1Pipeline:
    """Wire Phase 1 into the synthesis engine registry."""
    gw = gateway or LLMGateway(create_default_registry(), deterministic=True)
    pipeline = Phase1Pipeline(gw)
    registry.register_phase(pipeline)
    registry.register_validator(IRValidator())
    registry.register_validator(SemanticValidator())
    registry.register_validator(AssumptionEngine())
    registry.register_repair_agent(SemanticRepairAgent(gw))
    return pipeline
