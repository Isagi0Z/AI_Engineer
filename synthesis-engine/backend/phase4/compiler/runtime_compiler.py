"""
phase4.compiler.runtime_compiler
==================================
RuntimeCompilationEngine — translate ExecutableAppSpec into runtime configs.
"""

from __future__ import annotations

from phase4.state import Phase4ExecutionState


class RuntimeCompilationEngine:
    """Lower AppSpec sub-contracts into runtime-loadable configuration blobs."""

    async def compile(self, state: Phase4ExecutionState) -> Phase4ExecutionState:
        spec = state.app_spec
        bindings = (spec.ui_schema.global_layout or {}).get("bindings", {})

        state.compiled_configs = {
            "db": {
                "tables": [t.model_dump(mode="json") for t in spec.db_schema.tables],
                "engine": spec.db_schema.db_engine,
            },
            "api": {
                "base_path": spec.api_contract.base_path,
                "endpoints": [e.model_dump(mode="json") for e in spec.api_contract.endpoints],
                "schemas": {
                    k: v.model_dump(mode="json")
                    for k, v in spec.api_contract.schema_components.items()
                },
            },
            "ui": {
                "app_name": spec.ui_schema.app_name,
                "components": [c.model_dump(mode="json") for c in spec.ui_schema.components],
                "navigation": spec.ui_schema.navigation,
                "bindings": bindings,
            },
            "rbac": {
                "policy_rules": [r.model_dump(mode="json") for r in spec.rbac_contract.policy_rules],
                "role_hierarchy": spec.rbac_contract.role_hierarchy,
                "default_role": spec.rbac_contract.default_role,
                "deny_by_default": spec.rbac_contract.deny_by_default,
            },
            "workflow": {
                "workflows": [w.model_dump(mode="json") for w in spec.workflow_contract.workflows],
                "action_registry": spec.workflow_contract.action_registry,
            },
            "event_bus": {
                "events": [e.model_dump(mode="json") for e in spec.event_contract.events],
                "routing_table": spec.event_contract.routing_table,
            },
        }
        return state
