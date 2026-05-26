"""
phase3.generators.ui_synthesizer
================================
UI schema synthesis — pages, layouts, components, forms, bindings.
"""

from __future__ import annotations

from core.contracts.phase3_contracts import UIComponentSpec, UIFieldSpec, UISchemaContract
from phase3.state import Phase3ExecutionState
from phase3.types.canonical_resolver import field_type_to_ui


class UISchemaSynthesizer:
    async def synthesize(self, state: Phase3ExecutionState) -> Phase3ExecutionState:
        bp = state.blueprint
        components: list[UIComponentSpec] = []
        navigation: list[dict] = []

        for ent in bp.data_relationships.entities:
            fields = [
                UIFieldSpec(
                    field_name=f.name,
                    label=f.label,
                    ui_type=field_type_to_ui(f),
                    placeholder=f"Enter {f.label.lower()}",
                    required=f.constraints.required,
                    read_only=f.name in ("id", "created_at", "updated_at"),
                    display_order=f.display_order,
                    validation_rules={
                        "minLength": f.constraints.min_length,
                        "maxLength": f.constraints.max_length,
                    },
                    options=[{"value": v, "label": str(v)} for v in f.enum_values],
                )
                for f in ent.fields
            ]
            list_comp = UIComponentSpec(
                component_name=f"{ent.name}List",
                component_type="list_view",
                entity_context=ent.name,
                title=ent.plural_name,
                description=ent.description,
                fields=fields,
                actions=["create", "view", "edit", "delete"],
                required_roles=bp.rbac_architecture.resource_guards.get(ent.name, []),
            )
            form_comp = UIComponentSpec(
                component_name=f"{ent.name}Form",
                component_type="form",
                entity_context=ent.name,
                title=f"Edit {ent.label}",
                fields=fields,
                actions=["save", "cancel"],
                required_roles=bp.rbac_architecture.resource_guards.get(ent.name, []),
            )
            components.extend([list_comp, form_comp])
            navigation.append({
                "label": ent.plural_name,
                "route": f"/{ent.plural_name.lower()}",
                "component": list_comp.component_name,
                "entity": ent.name,
            })

        for wf in bp.workflow_architecture.workflows:
            if wf.entity_context:
                components.append(
                    UIComponentSpec(
                        component_name=f"{wf.name}Board",
                        component_type="kanban",
                        entity_context=wf.entity_context,
                        title=wf.name,
                        description=wf.description,
                        actions=[s.state_id for s in wf.states],
                    )
                )

        state.ui_schema = UISchemaContract(
            app_name=f"{bp.domain.value} App",
            theme={"primaryColor": "#2563eb", "layout": "sidebar"},
            components=components,
            navigation=navigation,
            global_layout={
                "type": "sidebar",
                "header": True,
                "bindings": {
                    c.component_name: c.entity_context
                    for c in components
                    if c.entity_context
                },
            },
        )
        return state
