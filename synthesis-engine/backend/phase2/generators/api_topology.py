"""
phase2.generators.api_topology
==============================
API topology synthesis — REST surface plan from services + entities.
"""

from __future__ import annotations

from uuid import uuid4

from core.contracts.enums import AuthStrategy, HTTPMethod
from core.contracts.phase2_contracts import APIGroupDefinition, APITopologySpec
from core.contracts.primitives import APIEndpointDefinition

from phase2.state import Phase2ExecutionState


class APITopologyConstructor:
    """Synthesize APITopologySpec — exported symbol table for Phase 3."""

    async def synthesize(self, state: Phase2ExecutionState) -> Phase2ExecutionState:
        ir = state.semantic_ir
        groups: list[APIGroupDefinition] = []
        base = "/api/v1"

        for ent in ir.entities:
            if not ent.expose_via_api:
                continue
            prefix = f"{base}/{ent.plural_name}"
            endpoints = [
                APIEndpointDefinition(
                    endpoint_id=f"{ent.name.lower()}_list",
                    path=prefix,
                    method=HTTPMethod.GET,
                    summary=f"List {ent.plural_name}",
                    entity_context=ent.name,
                    auth_required=True,
                    is_paginated=True,
                ),
                APIEndpointDefinition(
                    endpoint_id=f"{ent.name.lower()}_create",
                    path=prefix,
                    method=HTTPMethod.POST,
                    summary=f"Create {ent.name}",
                    entity_context=ent.name,
                    auth_required=True,
                ),
                APIEndpointDefinition(
                    endpoint_id=f"{ent.name.lower()}_get",
                    path=f"{prefix}/{{id}}",
                    method=HTTPMethod.GET,
                    summary=f"Get {ent.name}",
                    entity_context=ent.name,
                    path_params=["id"],
                    auth_required=True,
                ),
                APIEndpointDefinition(
                    endpoint_id=f"{ent.name.lower()}_update",
                    path=f"{prefix}/{{id}}",
                    method=HTTPMethod.PATCH,
                    summary=f"Update {ent.name}",
                    entity_context=ent.name,
                    path_params=["id"],
                    auth_required=True,
                ),
                APIEndpointDefinition(
                    endpoint_id=f"{ent.name.lower()}_delete",
                    path=f"{prefix}/{{id}}",
                    method=HTTPMethod.DELETE,
                    summary=f"Delete {ent.name}",
                    entity_context=ent.name,
                    path_params=["id"],
                    auth_required=True,
                ),
            ]
            groups.append(
                APIGroupDefinition(
                    name=f"{ent.name}API",
                    prefix=prefix,
                    description=f"CRUD API for {ent.label}",
                    entity_context=ent.name,
                    endpoints=endpoints,
                    tags=[ent.plural_name, "crud"],
                )
            )

        state.api_topology = APITopologySpec(
            api_version="v1",
            base_path=base,
            groups=groups,
            global_auth=True,
            cors_origins=["*"],
        )
        return state
