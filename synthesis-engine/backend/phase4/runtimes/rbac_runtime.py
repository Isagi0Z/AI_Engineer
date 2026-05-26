"""
phase4.runtimes.rbac_runtime
============================
RBACRuntime — policy evaluation hooks for API runtime.
"""

from __future__ import annotations

from typing import List, Optional, Set

from core.contracts.phase3_contracts import RBACContract


class RBACRuntime:
    """Evaluate compiled policy rules at request time."""

    def __init__(self) -> None:
        self._contract: Optional[RBACContract] = None
        self._default_role: Optional[str] = None

    def load(self, contract: RBACContract) -> None:
        self._contract = contract
        self._default_role = contract.default_role

    def _allowed_for_role(self, role: str) -> Set[str]:
        if not self._contract:
            return set()
        allowed: Set[str] = set()
        for rule in self._contract.policy_rules:
            if rule.role_name == role and rule.effect == "allow":
                allowed.add(rule.rule_id)
        allowed.update(self._contract.role_hierarchy.get(role, []))
        return allowed

    def _direct_permissions_for_role(self, role: str) -> Set[str]:
        if not self._contract:
            return set()
        return {
            rule.rule_id
            for rule in self._contract.policy_rules
            if rule.role_name == role and rule.effect == "allow"
        }

    def check_permissions(
        self,
        role: str,
        required_permission_ids: List[str],
    ) -> bool:
        if not self._contract:
            return False
        if not required_permission_ids:
            return True

        allowed = self._allowed_for_role(role)
        if all(pid in allowed for pid in required_permission_ids):
            return True

        # Endpoints may list a union of permissions from all guarding roles.
        # Enforce only the subset that applies to the caller's role.
        direct = self._direct_permissions_for_role(role)
        needed = [pid for pid in required_permission_ids if pid in direct or pid in allowed]
        if needed:
            return all(pid in allowed for pid in needed)
        return False

    def enforce(self, role: Optional[str], required_permission_ids: List[str]) -> None:
        effective = role or self._default_role or "guest"
        if not self.check_permissions(effective, required_permission_ids):
            raise PermissionError(
                f"Role '{effective}' lacks permissions {required_permission_ids}"
            )
