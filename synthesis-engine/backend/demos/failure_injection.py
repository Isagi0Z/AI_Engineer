"""
demos.failure_injection
=======================
Optional contract corruption for demo / repair exercises.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from core.contracts.base import PhaseContract, UserPrompt
from core.contracts.enums import RuntimeStatus
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.phase4_contracts import RuntimeGraph


CorruptFn = Callable[[PhaseContract, Any], PhaseContract]


@dataclass(frozen=True)
class FailureInjection:
    """Describes a single injected fault for validate → repair demonstration."""

    phase: str
    name: str
    description: str
    apply: CorruptFn

    def corrupt(self, contract: PhaseContract, context: Any) -> PhaseContract:
        return self.apply(contract, context)


def _corrupt_phase3_rbac(contract: PhaseContract, _context: Any) -> PhaseContract:
    if not isinstance(contract, ExecutableAppSpec):
        return contract
    spec = contract.model_copy(deep=True)
    if spec.api_contract.endpoints:
        ep = spec.api_contract.endpoints[0]
        extra = list(ep.required_permission_ids) + ["injected_missing_permission"]
        spec.api_contract.endpoints[0] = ep.model_copy(
            update={"required_permission_ids": extra, "auth_required": True}
        )
    return spec


def _corrupt_phase3_binding(contract: PhaseContract, _context: Any) -> PhaseContract:
    if not isinstance(contract, ExecutableAppSpec):
        return contract
    spec = contract.model_copy(deep=True)
    layout = dict(spec.ui_schema.global_layout or {})
    bindings = dict(layout.get("bindings", {}))
    bindings["__injected_bad_component__"] = "__nonexistent_entity__"
    layout["bindings"] = bindings
    spec.ui_schema = spec.ui_schema.model_copy(update={"global_layout": layout})
    return spec


def _corrupt_phase4_node(contract: PhaseContract, _context: Any) -> PhaseContract:
    if not isinstance(contract, RuntimeGraph):
        return contract
    graph = contract.model_copy(deep=True)
    if graph.nodes:
        node = graph.nodes[0].model_copy(
            update={
                "status": RuntimeStatus.FAILED,
                "last_error": "Injected runtime fault for demo recovery",
            }
        )
        graph.nodes[0] = node
        graph.overall_status = RuntimeStatus.DEGRADED
    return graph


def _corrupt_phase1_empty_entities(contract: PhaseContract, _context: Any) -> PhaseContract:
    from core.contracts.phase1_contracts import ValidatedSemanticIR

    if not isinstance(contract, ValidatedSemanticIR):
        return contract
    ir = contract.model_copy(deep=True)
    ir.entities = []
    return ir


INJECTION_REGISTRY: Dict[str, FailureInjection] = {
    "phase3:rbac": FailureInjection(
        phase="phase3",
        name="phase3:rbac",
        description="Attach unknown permission ID to first API endpoint",
        apply=_corrupt_phase3_rbac,
    ),
    "phase3:binding": FailureInjection(
        phase="phase3",
        name="phase3:binding",
        description="Add UI binding to non-existent entity",
        apply=_corrupt_phase3_binding,
    ),
    "phase4:node_fail": FailureInjection(
        phase="phase4",
        name="phase4:node_fail",
        description="Mark first runtime node as FAILED",
        apply=_corrupt_phase4_node,
    ),
    "phase1:empty_entities": FailureInjection(
        phase="phase1",
        name="phase1:empty_entities",
        description="Strip all entities to trigger structural validation failure",
        apply=_corrupt_phase1_empty_entities,
    ),
}


def get_injection(key: str) -> FailureInjection:
    if key not in INJECTION_REGISTRY:
        raise KeyError(
            f"Unknown injection {key!r}. Choose from: {', '.join(sorted(INJECTION_REGISTRY))}"
        )
    return INJECTION_REGISTRY[key]


def list_injections() -> List[str]:
    return sorted(INJECTION_REGISTRY.keys())
