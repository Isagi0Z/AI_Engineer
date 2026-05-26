"""
phase1.repair.patcher
=====================
Apply RepairResult patches to ValidatedSemanticIR.
"""

from __future__ import annotations

from typing import List
from uuid import UUID

from core.contracts.phase1_contracts import ValidatedSemanticIR
from core.contracts.repair_contracts import RepairResult
from core.contracts.primitives import (
    ConstraintDefinition,
    EntityDefinition,
    FeatureDefinition,
    RoleDefinition,
    WorkflowDefinition,
)


def _replace_in_list(items: list, node_id: UUID, new_value: dict, model_cls) -> bool:
    for i, item in enumerate(items):
        if item.node_id == node_id:
            items[i] = model_cls.model_validate(new_value)
            return True
    return False


def apply_semantic_patches(
    ir: ValidatedSemanticIR,
    result: RepairResult,
) -> ValidatedSemanticIR:
    """Apply patched_values keyed by str(node_id)."""
    if not result.patched_values:
        return ir

    data = ir.model_dump(mode="python")
    for nid_str, value in result.patched_values.items():
        nid = UUID(nid_str) if isinstance(nid_str, str) else nid_str
        if _replace_in_list(ir.entities, nid, value, EntityDefinition):
            continue
        if _replace_in_list(ir.features, nid, value, FeatureDefinition):
            continue
        if _replace_in_list(ir.workflows, nid, value, WorkflowDefinition):
            continue
        if _replace_in_list(ir.roles, nid, value, RoleDefinition):
            continue
        if _replace_in_list(ir.constraints, nid, value, ConstraintDefinition):
            continue

    return ir.model_validate(data) if result.patched_values else ir
