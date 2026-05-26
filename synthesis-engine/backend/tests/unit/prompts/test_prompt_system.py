"""Unit tests for layered prompt system."""

from __future__ import annotations

import pytest

from prompts import (
    PromptCompositionEngine,
    PromptContextManager,
    PromptLoader,
    PromptRegistry,
)
from prompts.types import PromptLayer, PromptRole


@pytest.fixture
def registry() -> PromptRegistry:
    reg = PromptRegistry()
    count = reg.load_from_disk()
    assert count > 10, f"Expected many prompts, loaded {count}"
    return reg


def test_loader_parses_frontmatter(registry: PromptRegistry) -> None:
    tmpl = registry.get_or_raise("global.system_constitution")
    assert tmpl.metadata.layer == PromptLayer.GLOBAL
    assert tmpl.metadata.role == PromptRole.SYSTEM
    assert "compiler pass" in tmpl.body.lower()


def test_composition_includes_global_stack(registry: PromptRegistry) -> None:
    ctx_mgr = PromptContextManager()
    ctx_mgr.put("canonicalized_prompt", "Build a CRM for sales teams.")
    ctx_mgr.put("planner_subtree", {"capabilities": ["contacts"]})

    unit = registry.get_or_raise("phase1.agents.entity_extract")
    context = ctx_mgr.build_for_prompt(unit.metadata)

    engine = PromptCompositionEngine(registry)
    composed = engine.compose("phase1.agents.entity_extract", context)

    assert "global.system_constitution" in composed.composition_chain
    assert "phase1.phase_pass" in composed.composition_chain
    assert composed.user_message
    assert any("ENTITY EXTRACTION" in s for s in composed.system_messages)


def test_validator_is_system_not_user(registry: PromptRegistry) -> None:
    ctx_mgr = PromptContextManager()
    ctx_mgr.put("semantic_ir_slice", {"entities": []})

    unit = registry.get_or_raise("phase1.validators.ir_validator")
    context = ctx_mgr.build_for_prompt(unit.metadata)

    engine = PromptCompositionEngine(registry)
    composed = engine.compose("phase1.validators.ir_validator", context)

    assert unit.metadata.role == PromptRole.VALIDATE
    assert "global.validation_policy" in composed.composition_chain


def test_repair_subgraph_isolation(registry: PromptRegistry) -> None:
    ctx_mgr = PromptContextManager()
    ctx_mgr.put("full_semantic_ir", {"huge": True})
    ctx_mgr.put("repair_subgraph", {"entities": [{"node_id": "a"}]})
    ctx_mgr.put("target_node_ids", ["a"])
    ctx_mgr.put("validation_violations", [])

    unit = registry.get_or_raise("phase1.repair.semantic_repair")
    context = ctx_mgr.build_subgraph_context(
        unit.metadata,
        target_node_ids=[],
        contract_slice={"entities": []},
        violations=[],
    )
    assert "full_semantic_ir" not in context
    assert "repair_subgraph" in context


def test_orchestrator_forbids_generate_role(registry: PromptRegistry) -> None:
    tmpl = registry.get_or_raise("orchestrator.pipeline_dispatch")
    assert tmpl.metadata.role == PromptRole.DISPATCH
    assert "synthesize_schema" in tmpl.metadata.forbidden_actions
