"""
phase2.reasoning.architectural_reasoner
=======================================
Architectural reasoning pass — selects structural pattern from Semantic IR.
"""

from __future__ import annotations

from core.contracts.enums import ArchitecturePattern, DomainType
from core.contracts.phase2_contracts import ArchitectureDecision

from phase2.state import Phase2ExecutionState


class ArchitecturalReasoningEngine:
    """Lowering pass: semantic complexity → architecture pattern."""

    async def reason(self, state: Phase2ExecutionState) -> Phase2ExecutionState:
        ir = state.semantic_ir
        n_entities = len(ir.entities)
        n_features = len(ir.features)
        n_workflows = len(ir.workflows)
        text = " ".join(
            f.description or "" for f in ir.features
        ).lower()

        pattern = ArchitecturePattern.MODULAR_MONOLITH
        rationale = "Default modular monolith for balanced complexity"

        if n_entities > 10 or "microservice" in text:
            pattern = ArchitecturePattern.MICROSERVICE
            rationale = f"High entity count ({n_entities}) favors service decomposition"
        elif n_workflows > 2 and (ir.events or "event" in text):
            pattern = ArchitecturePattern.EVENT_DRIVEN
            rationale = "Multiple workflows and events suggest event-driven integration"
        elif n_entities <= 2 and n_features <= 3:
            pattern = ArchitecturePattern.MONOLITH
            rationale = "Small domain model fits a single deployment unit"
        elif ir.domain in (DomainType.CRM, DomainType.ECOMMERCE, DomainType.SAAS):
            pattern = ArchitecturePattern.MODULAR_MONOLITH
            rationale = f"Domain {ir.domain.value} typically uses modular boundaries"

        state.architecture_pattern = pattern
        state.decisions = [
            ArchitectureDecision(
                decision_id="arch_pattern",
                title="Architecture pattern selection",
                description=f"Selected {pattern.value}",
                rationale=rationale,
                alternatives=[
                    ArchitecturePattern.MONOLITH.value,
                    ArchitecturePattern.MICROSERVICE.value,
                ],
                is_load_bearing=True,
                affects_services=["all"],
            )
        ]
        return state
