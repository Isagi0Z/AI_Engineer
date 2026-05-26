"""
phase4.bootstrap
================
Register Phase 4 pipeline, validators, and repair agent.
"""

from __future__ import annotations

from orchestration.registry import PhaseRegistry

from phase4.pipeline import Phase4Pipeline
from phase4.repair.runtime_repair import RuntimeRepairAgent
from phase4.validators.api_contract_validator import APIContractRuntimeValidator
from phase4.validators.ui_schema_validator import UISchemaRuntimeValidator
from phase4.validators.db_schema_validator import DBSchemaRuntimeValidator
from phase4.validators.runtime_validator import (
    RuntimeBindingValidator,
    RuntimeComponentValidator,
    RuntimeDependencyValidator,
    WorkflowFlowValidator,
)


def register_phase4(registry: PhaseRegistry) -> Phase4Pipeline:
    pipeline = Phase4Pipeline()
    registry.register_phase(pipeline)
    registry.register_validator(DBSchemaRuntimeValidator())
    registry.register_validator(APIContractRuntimeValidator())
    registry.register_validator(UISchemaRuntimeValidator())
    registry.register_validator(RuntimeComponentValidator())
    registry.register_validator(RuntimeBindingValidator())
    registry.register_validator(RuntimeDependencyValidator())
    registry.register_validator(WorkflowFlowValidator())
    registry.register_repair_agent(RuntimeRepairAgent())
    return pipeline
