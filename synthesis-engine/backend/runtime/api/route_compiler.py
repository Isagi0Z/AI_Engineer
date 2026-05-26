"""
runtime.api.route_compiler
==========================
Deterministic APIContract → compiled route metadata.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Set, Tuple

from core.contracts.enums import HTTPMethod
from core.contracts.phase3_contracts import APIContract, CompiledEndpoint, ExecutableAppSpec

from runtime.api.models import APIValidationIssue, APIValidationResult, CompiledRoute, RouteCompileResult

_SUPPORTED = frozenset({"GET", "POST", "PUT", "DELETE", "PATCH"})
_PATH_PARAM_RE = re.compile(r"\{(\w+)\}")


class RouteCompiler:
    """Compile APIContract into deterministic route descriptors."""

    def compile(
        self,
        contract: APIContract,
        *,
        endpoint_ids: Optional[Set[str]] = None,
    ) -> RouteCompileResult:
        base = contract.base_path.rstrip("/")
        routes: List[CompiledRoute] = []
        by_id: Dict[str, CompiledRoute] = {}
        by_key: Dict[Tuple[str, str], CompiledRoute] = {}

        endpoints = sorted(
            contract.endpoints,
            key=lambda e: (e.path, e.method.value if hasattr(e.method, "value") else str(e.method)),
        )
        for ep in endpoints:
            if endpoint_ids is not None and ep.endpoint_id not in endpoint_ids:
                continue
            method = ep.method.value if hasattr(ep.method, "value") else str(ep.method).upper()
            if method not in _SUPPORTED:
                continue
            full_path = join_paths(base, ep.path)
            route = CompiledRoute(
                endpoint_id=ep.endpoint_id,
                method=method,
                path=ep.path,
                full_path=full_path,
                endpoint=ep,
                handler_name=f"synthesis_{ep.endpoint_id}",
                tags=tuple(ep.tags),
            )
            routes.append(route)
            by_id[ep.endpoint_id] = route
            by_key[(method, ep.path)] = route

        return RouteCompileResult(
            contract=contract,
            base_path=base,
            routes=tuple(routes),
            route_by_id=by_id,
            route_by_key=by_key,
        )

    def validate_contract(
        self,
        app_spec: ExecutableAppSpec,
        *,
        rbac_permission_ids: Optional[Set[str]] = None,
    ) -> APIValidationResult:
        issues: List[APIValidationIssue] = []
        contract = app_spec.api_contract
        schemas = contract.schema_components
        entities = {t.source_entity_name for t in app_spec.db_schema.tables}
        tables = {t.table_name for t in app_spec.db_schema.tables}
        compiled = self.compile(contract)
        referenced_entities: Set[str] = set()

        perm_ids = rbac_permission_ids or {
            r.rule_id for r in app_spec.rbac_contract.policy_rules
        }
        perm_ids.update(
            pid for perms in app_spec.rbac_contract.role_hierarchy.values() for pid in perms
        )

        for route in compiled.routes:
            ep = route.endpoint
            if ep.entity_context:
                referenced_entities.add(ep.entity_context)
                if ep.entity_context not in entities:
                    issues.append(
                        APIValidationIssue(
                            code="RT-API-001",
                            message=(
                                f"Endpoint '{ep.endpoint_id}' references unknown entity "
                                f"'{ep.entity_context}'"
                            ),
                            endpoint_id=ep.endpoint_id,
                        )
                    )
                else:
                    tbl = app_spec.get_table_by_entity(ep.entity_context)
                    if tbl is None or tbl.table_name not in tables:
                        issues.append(
                            APIValidationIssue(
                                code="RT-API-002",
                                message=(
                                    f"Endpoint '{ep.endpoint_id}' has no backing table for "
                                    f"entity '{ep.entity_context}'"
                                ),
                                endpoint_id=ep.endpoint_id,
                            )
                        )

            if ep.request_schema_ref and ep.request_schema_ref not in schemas:
                issues.append(
                    APIValidationIssue(
                        code="RT-API-003",
                        message=(
                            f"Endpoint '{ep.endpoint_id}' request_schema_ref "
                            f"'{ep.request_schema_ref}' not found"
                        ),
                        endpoint_id=ep.endpoint_id,
                    )
                )

            if ep.response_schema_ref and ep.response_schema_ref not in schemas:
                issues.append(
                    APIValidationIssue(
                        code="RT-API-004",
                        message=(
                            f"Endpoint '{ep.endpoint_id}' response_schema_ref "
                            f"'{ep.response_schema_ref}' not found"
                        ),
                        endpoint_id=ep.endpoint_id,
                    )
                )

            if ep.auth_required and ep.required_permission_ids:
                for pid in ep.required_permission_ids:
                    if pid not in perm_ids:
                        issues.append(
                            APIValidationIssue(
                                code="RT-API-005",
                                message=(
                                    f"Endpoint '{ep.endpoint_id}' requires unknown permission "
                                    f"'{pid}'"
                                ),
                                endpoint_id=ep.endpoint_id,
                            )
                        )

        for ep in contract.endpoints:
            key = (
                ep.method.value if hasattr(ep.method, "value") else str(ep.method).upper(),
                ep.path,
            )
            if key not in compiled.route_by_key and ep.entity_context not in referenced_entities:
                if ep.entity_context is None:
                    issues.append(
                        APIValidationIssue(
                            code="RT-API-006",
                            message=f"Orphan endpoint '{ep.endpoint_id}' has no entity_context",
                            endpoint_id=ep.endpoint_id,
                            blocking=False,
                        )
                    )

        blocking = [i for i in issues if i.blocking]
        return APIValidationResult(passed=len(blocking) == 0, issues=issues)


def join_paths(base: str, path: str) -> str:
    p = path if path.startswith("/") else f"/{path}"
    b = (base or "").rstrip("/")
    if not b:
        return p
    return f"{b}{p}"


def fastapi_path(contract_path: str) -> str:
    """Convert OpenAPI `{id}` path params to FastAPI `{id}` (same syntax)."""
    return _PATH_PARAM_RE.sub(r"{\1}", contract_path)


def extract_path_param_names(path: str) -> List[str]:
    return _PATH_PARAM_RE.findall(path)
