"""
phase3.generators.rbac_synthesizer
==================================
RBAC contract synthesis — permissions, guards, feature access.
"""

from __future__ import annotations

from core.contracts.phase3_contracts import PolicyRule, RBACContract
from phase3.state import Phase3ExecutionState


class RBACContractSynthesizer:
    async def synthesize(self, state: Phase3ExecutionState) -> Phase3ExecutionState:
        bp = state.blueprint
        arch = bp.rbac_architecture
        rules: list[PolicyRule] = []
        hierarchy: dict[str, list[str]] = {}

        for role in arch.roles:
            perm_ids: list[str] = []
            for perm in role.permissions:
                rules.append(
                    PolicyRule(
                        rule_id=perm.permission_id,
                        role_name=role.name,
                        resource=perm.resource,
                        action=perm.action,
                        effect="allow",
                        conditions=perm.conditions,
                    )
                )
                perm_ids.append(perm.permission_id)
            hierarchy[role.name] = perm_ids
            for parent in role.inherits_from:
                hierarchy.setdefault(role.name, []).extend(hierarchy.get(parent, []))

        state.rbac_contract = RBACContract(
            roles=list(arch.roles),
            policy_rules=rules,
            role_hierarchy=hierarchy,
            default_role=arch.default_role,
            deny_by_default=True,
        )
        return state
