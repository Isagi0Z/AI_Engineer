"""
phase2.generators.rbac_architect
================================
RBAC architecture synthesis from semantic roles and features.
"""

from __future__ import annotations

from phase2.state import Phase2ExecutionState
from core.contracts.phase2_contracts import RBACArchitectureSpec


class RBACPolicyArchitect:
    async def synthesize(self, state: Phase2ExecutionState) -> Phase2ExecutionState:
        ir = state.semantic_ir
        roles = list(ir.roles)
        resource_guards: dict[str, list[str]] = {}
        feature_guards: dict[str, list[str]] = {}
        matrix: dict[str, dict[str, list[str]]] = {}

        role_names = [r.name for r in roles]
        default_role = next((r.name for r in roles if r.is_default), None)
        if not default_role and role_names:
            default_role = role_names[0]

        for ent in ir.entities:
            guards = []
            for role in roles:
                if role.name == "admin" or "*" in [
                    p.action for p in role.permissions
                ]:
                    guards.append(role.name)
                elif any(p.resource in (ent.name, "*") for p in role.permissions):
                    guards.append(role.name)
            if not guards and default_role:
                guards = [default_role]
            resource_guards[ent.name] = list(dict.fromkeys(guards))

        for feat in ir.features:
            req = feat.required_roles or ([default_role] if default_role else role_names[:1])
            feature_guards[feat.name] = req

        for role in roles:
            matrix[role.name] = {}
            for ent in ir.entities:
                actions = list({p.action for p in role.permissions if p.resource in (ent.name, "*")})
                if not actions and role.name == "admin":
                    actions = ["create", "read", "update", "delete"]
                elif not actions:
                    actions = ["read"]
                matrix[role.name][ent.name] = actions

        state.rbac_architecture = RBACArchitectureSpec(
            roles=roles,
            resource_guards=resource_guards,
            feature_guards=feature_guards,
            permission_matrix=matrix,
            default_role=default_role,
        )
        return state
