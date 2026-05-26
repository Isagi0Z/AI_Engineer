"""
phase3.generators.api_synthesizer
=================================
API contract synthesis — routes, schemas, auth guards.
"""

from __future__ import annotations

from core.contracts.phase3_contracts import (
    APISchemaObject,
    APISchemaProperty,
    APIContract,
    CompiledEndpoint,
)
from phase3.state import Phase3ExecutionState
from phase3.types.canonical_resolver import field_type_to_json, schema_name_for_entity


class APIContractSynthesizer:
    async def synthesize(self, state: Phase3ExecutionState) -> Phase3ExecutionState:
        bp = state.blueprint
        topo = bp.api_topology
        components: dict[str, APISchemaObject] = {}
        endpoints: list[CompiledEndpoint] = []

        for ent in bp.data_relationships.entities:
            props: list[APISchemaProperty] = []
            required: list[str] = []
            for field in ent.fields:
                jtype, fmt = field_type_to_json(field)
                props.append(
                    APISchemaProperty(
                        property_name=field.name,
                        json_type=jtype,
                        format=fmt,
                        required=field.constraints.required,
                        enum_values=field.enum_values,
                        description=field.description,
                    )
                )
                if field.constraints.required:
                    required.append(field.name)
            name = schema_name_for_entity(ent.name)
            components[name] = APISchemaObject(
                schema_name=name,
                properties=props,
                required_fields=required,
                description=f"Schema for {ent.label}",
            )
            components[f"{name}List"] = APISchemaObject(
                schema_name=f"{name}List",
                properties=[
                    APISchemaProperty(property_name="items", json_type="array", required=True),
                    APISchemaProperty(property_name="total", json_type="integer", required=True),
                ],
                required_fields=["items", "total"],
            )

        for grp in topo.groups:
            for ep in grp.endpoints:
                req_ref = res_ref = None
                if ep.entity_context:
                    base = schema_name_for_entity(ep.entity_context)
                    if ep.method.value in ("POST", "PUT", "PATCH"):
                        req_ref = base
                    if ep.method.value in ("GET", "POST", "PUT", "PATCH"):
                        res_ref = base if ep.method.value != "GET" or "{" not in ep.path else f"{base}List"
                    if ep.method.value == "GET" and "{" in ep.path:
                        res_ref = base

                perm_ids = []
                if ep.entity_context and bp.rbac_architecture:
                    roles = bp.rbac_architecture.resource_guards.get(ep.entity_context, [])
                    for role in roles:
                        for r in bp.rbac_architecture.roles:
                            if r.name == role:
                                perm_ids.extend(p.permission_id for p in r.permissions if p.resource in (ep.entity_context, "*"))

                endpoints.append(
                    CompiledEndpoint(
                        endpoint_id=ep.endpoint_id,
                        path=ep.path,
                        method=ep.method,
                        summary=ep.summary,
                        description=ep.description,
                        tags=grp.tags,
                        auth_required=ep.auth_required,
                        auth_strategy=ep.auth_strategy,
                        required_permission_ids=list(dict.fromkeys(perm_ids)),
                        request_schema_ref=req_ref,
                        response_schema_ref=res_ref,
                        path_params=[{"name": p, "type": "string"} for p in ep.path_params],
                        query_params=ep.query_params,
                        entity_context=ep.entity_context,
                        is_paginated=ep.is_paginated,
                    )
                )

        state.api_contract = APIContract(
            title=f"{bp.domain.value} API",
            description=bp.architecture_rationale,
            api_version=topo.api_version,
            base_path=topo.base_path,
            endpoints=endpoints,
            schema_components=components,
        )
        return state
