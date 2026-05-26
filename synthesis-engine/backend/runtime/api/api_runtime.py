"""
runtime.api.api_runtime
=======================
Dynamic FastAPI route interpreter for APIContract.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from core.contracts.phase3_contracts import APIContract, CompiledEndpoint

from runtime.api.crud_executor import CrudExecutor
from runtime.api.dependency_injector import DependencyInjector, RuntimeDependencies
from runtime.api.models import APIValidationResult, RegisteredRouteMeta, RouteCompileResult
from runtime.api.request_validator import RequestValidator
from runtime.api.response_mapper import ResponseMapper
from runtime.api.route_compiler import RouteCompiler, fastapi_path


class DynamicAPIRuntime:
    """
    Compile APIContract into live FastAPI routes at runtime.
    No source generation — routes registered on a shared FastAPI app or router.
    """

    def __init__(self) -> None:
        self._compiler = RouteCompiler()
        self._contract: Optional[APIContract] = None
        self._compiled: Optional[RouteCompileResult] = None
        self._injector = DependencyInjector()
        self._validator: Optional[RequestValidator] = None
        self._mapper: Optional[ResponseMapper] = None
        self._crud: Optional[CrudExecutor] = None
        self._app: Optional[FastAPI] = None
        self._router: Optional[APIRouter] = None
        self._router_prefix: str = ""
        self._registered: Dict[str, RegisteredRouteMeta] = {}
        self._call_log: List[Dict[str, Any]] = []

    @property
    def compiled(self) -> Optional[RouteCompileResult]:
        return self._compiled

    @property
    def registered_routes(self) -> List[Dict[str, str]]:
        return [
            {
                "method": m.method,
                "path": m.path,
                "endpoint_id": m.endpoint_id,
            }
            for m in self._registered.values()
        ]

    def load(
        self,
        contract: APIContract,
        *,
        deps: Optional[RuntimeDependencies] = None,
        db=None,
        rbac=None,
        workflow=None,
        event_bus=None,
    ) -> None:
        self._contract = contract
        self._compiled = self._compiler.compile(contract)
        self._validator = RequestValidator(dict(contract.schema_components))
        self._mapper = ResponseMapper(dict(contract.schema_components))
        if deps:
            self._injector = DependencyInjector(deps)
        else:
            self._injector.bind(db=db, rbac=rbac, workflow=workflow, event_bus=event_bus)
        if self._injector.deps.db is not None and self._mapper is not None:
            self._crud = CrudExecutor(self._injector.deps.db, self._mapper)

    def attach(self, app: FastAPI, *, prefix: Optional[str] = None) -> None:
        self._app = app
        self._router_prefix = (prefix or "").rstrip("/")
        self._router = APIRouter()
        app.include_router(self._router)
        if self._compiled:
            self.register_routes()

    def register_routes(self, endpoint_ids: Optional[Set[str]] = None) -> None:
        if self._app is None or self._compiled is None:
            raise RuntimeError("Call attach() before register_routes()")
        if endpoint_ids is None:
            self._unregister_all()
            targets = self._compiled.routes
        else:
            self._unregister_endpoints(endpoint_ids)
            targets = tuple(
                r for r in self._compiled.routes if r.endpoint_id in endpoint_ids
            )

        for route in targets:
            handler = self._build_handler(route.endpoint)
            fp = fastapi_path(route.full_path)
            self._app.add_api_route(
                fp,
                handler,
                methods=[route.method],
                name=route.handler_name,
                tags=list(route.tags) or [route.endpoint_id],
                summary=route.endpoint.summary,
            )
            self._registered[route.endpoint_id] = RegisteredRouteMeta(
                endpoint_id=route.endpoint_id,
                method=route.method,
                path=route.path,
                route_name=route.handler_name,
            )

    def hot_reload(
        self,
        contract: Optional[APIContract] = None,
        *,
        endpoint_ids: Optional[List[str]] = None,
    ) -> APIValidationResult:
        if contract is not None:
            deps = self._injector.deps
            self.load(
                contract,
                deps=deps,
                db=deps.db,
                rbac=deps.rbac,
                workflow=deps.workflow,
                event_bus=deps.event_bus,
            )
        elif self._contract is not None:
            self._compiled = self._compiler.compile(self._contract)
        if self._contract is None:
            raise RuntimeError("No API contract loaded")

        if self._app is not None:
            if endpoint_ids:
                self.register_routes(set(endpoint_ids))
            else:
                self.register_routes()

        return self.validate_contract()

    def validate_contract(self, app_spec=None) -> APIValidationResult:
        from uuid import uuid4

        from core.contracts.phase3_contracts import ExecutableAppSpec

        if app_spec is None:
            app_spec = ExecutableAppSpec(
                run_id=uuid4(),
                api_contract=self._contract or APIContract(),
            )
        perm_ids = None
        if app_spec.rbac_contract:
            perm_ids = {r.rule_id for r in app_spec.rbac_contract.policy_rules}
        return self._compiler.validate_contract(app_spec, rbac_permission_ids=perm_ids)

    def handle(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        role: Optional[str] = None,
        *,
        path_params: Optional[Dict[str, Any]] = None,
        query: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if self._compiled is None:
            raise RuntimeError("DynamicAPIRuntime not loaded")
        route, resolved_params = self._resolve_route(method, path)
        if route is None:
            raise KeyError(f"No route registered for {method} {path}")
        merged_params = dict(path_params or {})
        merged_params.update(resolved_params)
        return self.execute_endpoint(
            route.endpoint,
            body=body,
            role=role,
            path_params=merged_params or None,
            query=query,
        )

    def _resolve_route(
        self, method: str, path: str
    ) -> tuple[Optional[Any], Dict[str, Any]]:
        from runtime.api.route_compiler import extract_path_param_names

        assert self._compiled is not None
        m = method.upper()
        candidates: List[str] = []
        raw = path if path.startswith("/") else f"/{path}"
        candidates.append(raw)
        base = self._compiled.base_path
        if base and raw.startswith(base):
            stripped = raw[len(base) :] or "/"
            if stripped not in candidates:
                candidates.append(stripped)
        elif base:
            joined = f"{base.rstrip('/')}{raw}"
            if joined not in candidates:
                candidates.append(joined)

        for contract_path in candidates:
            direct = self._compiled.route_by_key.get((m, contract_path))
            if direct is not None:
                return direct, {}

        for contract_path in candidates:
            for route in self._compiled.routes:
                if route.method != m:
                    continue
                names = extract_path_param_names(route.path)
                if not names:
                    continue
                pattern = re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", route.path)
                match = re.fullmatch(pattern, contract_path)
                if match:
                    return route, match.groupdict()
        return None, {}

    def execute_endpoint(
        self,
        endpoint: CompiledEndpoint,
        *,
        body: Optional[Dict[str, Any]] = None,
        role: Optional[str] = None,
        path_params: Optional[Dict[str, Any]] = None,
        query: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        deps = self._injector.deps
        method = endpoint.method.value if hasattr(endpoint.method, "value") else str(endpoint.method)
        method = method.upper()

        if endpoint.auth_required and deps.rbac and endpoint.required_permission_ids:
            deps.rbac.enforce(role, endpoint.required_permission_ids)

        payload = dict(body or {})
        if path_params:
            payload.update(path_params)

        assert self._validator is not None
        assert self._mapper is not None

        if method in ("POST", "PUT", "PATCH") and endpoint.request_schema_ref:
            partial = method == "PATCH"
            errors = self._validator.validate(endpoint.request_schema_ref, payload, partial=partial)
            if errors:
                raise ValueError(f"Request validation failed: {errors}")

        if endpoint.entity_context and deps.db and method in ("POST", "PUT", "PATCH"):
            partial_db = method == "PATCH"
            db_errors = deps.db.validate_record(
                endpoint.entity_context, payload, partial=partial_db
            )
            if db_errors:
                raise ValueError(f"DB validation failed: {db_errors}")

        result = self._dispatch_mutation(
            method, endpoint, payload, path_params or {}, query or {}
        )

        self._call_log.append({
            "method": method,
            "path": endpoint.path,
            "endpoint_id": endpoint.endpoint_id,
            "role": role,
        })
        return result

    def _dispatch_mutation(
        self,
        method: str,
        endpoint: CompiledEndpoint,
        payload: Dict[str, Any],
        path_params: Dict[str, Any],
        query: Dict[str, Any],
    ) -> Dict[str, Any]:
        assert self._mapper is not None

        if not endpoint.entity_context or self._crud is None:
            return self._mapper.map_mutation_result(endpoint, payload)

        entity = endpoint.entity_context
        pk = self._crud.primary_key(entity)

        if method == "GET":
            if path_params:
                rid = path_params.get("id", path_params.get(pk))
                result = self._crud.get_record(endpoint, str(rid), pk=pk)
            else:
                limit = int(query.get("limit", 100)) if query else 100
                result = self._crud.list_records(endpoint, limit=limit, query=query)
            return result

        if method == "POST":
            result = self._crud.create_record(endpoint, payload)
            self._emit_mutation_event(entity, "created", result.get("data", payload))
            return result

        if method in ("PUT", "PATCH"):
            record_id = path_params.get("id") or payload.get(pk)
            if not record_id:
                raise ValueError(f"Missing primary key '{pk}' for update")
            result = self._crud.update_record(endpoint, str(record_id), payload, pk=pk)
            self._emit_mutation_event(entity, "updated", result.get("data", payload))
            return result

        if method == "DELETE":
            record_id = path_params.get("id") or payload.get(pk)
            if not record_id:
                raise ValueError(f"Missing primary key '{pk}' for delete")
            result = self._crud.delete_record(endpoint, str(record_id), pk=pk)
            self._emit_mutation_event(entity, "deleted", result.get("data", {}))
            return result

        return self._mapper.map_mutation_result(endpoint, payload)

    def _emit_mutation_event(self, entity: str, action: str, payload: Dict[str, Any]) -> None:
        bus = self._injector.deps.event_bus
        wf = self._injector.deps.workflow
        event_name = f"{entity.lower()}.{action}"
        envelope = {
            "entity": entity,
            "entity_id": payload.get("id", payload.get("entity_id", "unknown")),
            "action": action,
            "payload": payload,
        }
        if bus is not None:
            try:
                bus.publish(event_name, envelope)
            except ValueError:
                pass
        if wf is not None:
            for wf_name in getattr(wf, "_workflows", {}):
                try:
                    wf.fire_trigger(wf_name, str(envelope["entity_id"]), action, envelope)
                except (KeyError, ValueError):
                    continue

    def _build_handler(self, endpoint: CompiledEndpoint):
        runtime = self

        async def route_handler(request: Request) -> JSONResponse:
            try:
                role = runtime._injector.get_role(dict(request.headers))
                path_params = dict(request.path_params)
                query = dict(request.query_params)
                body: Dict[str, Any] = {}
                if request.method in ("POST", "PUT", "PATCH"):
                    body = await request.json()
                result = runtime.execute_endpoint(
                    endpoint,
                    body=body,
                    role=role,
                    path_params=path_params,
                    query=query,
                )
                return JSONResponse(result)
            except PermissionError as exc:
                return JSONResponse({"status": "error", "error": str(exc)}, status_code=403)
            except (ValueError, KeyError) as exc:
                return JSONResponse({"status": "error", "error": str(exc)}, status_code=400)
            except Exception as exc:
                return JSONResponse({"status": "error", "error": str(exc)}, status_code=500)

        route_handler.__name__ = f"synthesis_{endpoint.endpoint_id}"
        return route_handler

    def _unregister_all(self) -> None:
        if self._app is None:
            return
        names = {m.route_name for m in self._registered.values()}
        self._app.router.routes = [
            r for r in self._app.router.routes if getattr(r, "name", None) not in names
        ]
        self._registered.clear()

    def _unregister_endpoints(self, endpoint_ids: Set[str]) -> None:
        if self._app is None:
            return
        remove_names = {
            self._registered[eid].route_name
            for eid in endpoint_ids
            if eid in self._registered
        }
        self._app.router.routes = [
            r for r in self._app.router.routes if getattr(r, "name", None) not in remove_names
        ]
        for eid in endpoint_ids:
            self._registered.pop(eid, None)


