"""
phase1.extraction.heuristic_extractor
=====================================
Deterministic semantic extraction from natural language (no LLM).

Used when LLMGateway runs in deterministic mode and as a structured
fallback for agent outputs. Not a replacement for LLM — a testable baseline.
"""

from __future__ import annotations

import re
from typing import Dict, List, Set, Tuple
from core.contracts.enums import (
    DomainType,
    FieldType,
    WorkflowStateType,
)
from core.contracts.primitives import (
    ConstraintDefinition,
    EntityDefinition,
    FeatureDefinition,
    FieldConstraint,
    FieldDefinition,
    PermissionDefinition,
    RoleDefinition,
    WorkflowDefinition,
    WorkflowState,
    WorkflowTransition,
)
from phase1.state import CanonicalizedIntent, DomainClassification, HierarchicalPlan

_DOMAIN_KEYWORDS: Dict[str, DomainType] = {
    "crm": DomainType.CRM,
    "customer": DomainType.CRM,
    "sales": DomainType.CRM,
    "ecommerce": DomainType.ECOMMERCE,
    "shop": DomainType.ECOMMERCE,
    "store": DomainType.ECOMMERCE,
    "order": DomainType.ECOMMERCE,
    "saas": DomainType.SAAS,
    "subscription": DomainType.SAAS,
    "analytics": DomainType.ANALYTICS,
    "dashboard": DomainType.ANALYTICS,
    "health": DomainType.HEALTHCARE,
    "patient": DomainType.HEALTHCARE,
    "finance": DomainType.FINTECH,
    "payment": DomainType.FINTECH,
}

_ENTITY_PATTERNS: List[Tuple[str, str, List[Tuple[str, FieldType]]]] = [
    ("user", "User", [("email", FieldType.EMAIL), ("name", FieldType.STRING)]),
    ("customer", "Customer", [("email", FieldType.EMAIL), ("name", FieldType.STRING), ("phone", FieldType.STRING)]),
    ("contact", "Contact", [("email", FieldType.EMAIL), ("name", FieldType.STRING), ("company", FieldType.STRING)]),
    ("lead", "Lead", [("email", FieldType.EMAIL), ("status", FieldType.STRING), ("source", FieldType.STRING)]),
    ("order", "Order", [("total", FieldType.FLOAT), ("status", FieldType.STRING)]),
    ("product", "Product", [("name", FieldType.STRING), ("price", FieldType.FLOAT), ("sku", FieldType.STRING)]),
    ("invoice", "Invoice", [("amount", FieldType.FLOAT), ("due_date", FieldType.DATE)]),
    ("task", "Task", [("title", FieldType.STRING), ("due_date", FieldType.DATE), ("completed", FieldType.BOOLEAN)]),
    ("project", "Project", [("name", FieldType.STRING), ("description", FieldType.STRING)]),
    ("ticket", "SupportTicket", [("subject", FieldType.STRING), ("priority", FieldType.STRING)]),
]


def classify_domain(text: str) -> DomainClassification:
    lower = text.lower()
    scores: Dict[DomainType, int] = {}
    for kw, domain in _DOMAIN_KEYWORDS.items():
        if kw in lower:
            scores[domain] = scores.get(domain, 0) + 1
    if scores:
        best = max(scores, key=scores.get)
        return DomainClassification(
            primary_domain=best.value,
            confidence=min(0.95, 0.5 + 0.1 * scores[best]),
            rationale=f"Matched domain keywords for {best.value}",
        )
    return DomainClassification(
        primary_domain=DomainType.CUSTOM.value,
        confidence=0.4,
        rationale="No strong domain keyword match",
    )


def build_plan(text: str) -> HierarchicalPlan:
    lower = text.lower()
    capabilities: List[str] = []
    if any(w in lower for w in ("manage", "track", "create", "update")):
        capabilities.append("data_management")
    if any(w in lower for w in ("workflow", "approve", "status", "pipeline")):
        capabilities.append("workflow_automation")
    if any(w in lower for w in ("role", "permission", "admin", "access")):
        capabilities.append("access_control")
    if not capabilities:
        capabilities = ["data_management"]
    return HierarchicalPlan(
        capabilities=capabilities,
        agent_scopes={
            "entity_agent": ["entities"],
            "feature_agent": ["features"],
            "workflow_agent": ["workflows"],
            "rbac_agent": ["roles"],
            "constraint_agent": ["constraints"],
        },
    )


def _detect_entities(text: str) -> List[EntityDefinition]:
    lower = text.lower()
    found: Set[str] = set()
    entities: List[EntityDefinition] = []

    for keyword, label, fields_spec in _ENTITY_PATTERNS:
        if keyword in lower and keyword not in found:
            found.add(keyword)
            fields = [
                FieldDefinition(
                    name=n,
                    label=n.replace("_", " ").title(),
                    field_type=ft,
                    constraints=FieldConstraint(required=(n in ("email", "name"))),
                )
                for n, ft in fields_spec
            ]
            plural = label.lower() + "s" if not label.endswith("s") else label.lower()
            entities.append(
                EntityDefinition(
                    name=label,
                    label=label,
                    plural_name=plural,
                    description=f"Semantic entity inferred from requirement mentioning '{keyword}'",
                    fields=fields,
                )
            )

    if not entities:
        entities.append(
            EntityDefinition(
                name="Record",
                label="Record",
                plural_name="records",
                description="Default entity when no specific nouns detected",
                fields=[
                    FieldDefinition(
                        name="name",
                        label="Name",
                        field_type=FieldType.STRING,
                        constraints=FieldConstraint(required=True),
                    ),
                ],
            )
        )
    return entities


def extract_entities(text: str) -> List[EntityDefinition]:
    return _detect_entities(text)


def extract_features(text: str, entities: List[EntityDefinition]) -> List[FeatureDefinition]:
    names = [e.name for e in entities]
    primary = names[0] if names else "Record"
    lower = text.lower()
    features = [
        FeatureDefinition(
            name=f"manage_{primary.lower()}",
            description=f"Create, read, update, and list {primary} records",
            entity_contexts=[primary],
            is_core=True,
            priority=10,
        ),
    ]
    if "report" in lower or "analytics" in lower or "dashboard" in lower:
        features.append(
            FeatureDefinition(
                name="reporting",
                description="View reports and analytics",
                entity_contexts=names[:3],
                priority=5,
            )
        )
    if "search" in lower:
        features.append(
            FeatureDefinition(
                name="search",
                description="Search across records",
                entity_contexts=names[:3],
                priority=4,
            )
        )
    return features


def extract_workflows(text: str, entities: List[EntityDefinition]) -> List[WorkflowDefinition]:
    lower = text.lower()
    if not any(w in lower for w in ("workflow", "status", "approve", "pipeline", "stage")):
        return []
    ctx = entities[0].name if entities else "Record"
    return [
        WorkflowDefinition(
            name=f"{ctx.lower()}_lifecycle",
            description=f"Lifecycle workflow for {ctx}",
            entity_context=ctx,
            initial_state="draft",
            terminal_states=["completed", "cancelled"],
            states=[
                WorkflowState(state_id="draft", name="Draft", state_type=WorkflowStateType.INITIAL),
                WorkflowState(state_id="active", name="Active", state_type=WorkflowStateType.INTERMEDIATE),
                WorkflowState(
                    state_id="completed",
                    name="Completed",
                    state_type=WorkflowStateType.FINAL,
                ),
                WorkflowState(
                    state_id="cancelled",
                    name="Cancelled",
                    state_type=WorkflowStateType.FINAL,
                ),
            ],
            transitions=[
                WorkflowTransition(
                    transition_id="t1",
                    from_state="draft",
                    to_state="active",
                    trigger="activate",
                ),
                WorkflowTransition(
                    transition_id="t2",
                    from_state="active",
                    to_state="completed",
                    trigger="complete",
                ),
                WorkflowTransition(
                    transition_id="t3",
                    from_state="active",
                    to_state="cancelled",
                    trigger="cancel",
                ),
            ],
        )
    ]


def extract_roles(text: str) -> List[RoleDefinition]:
    lower = text.lower()
    admin_perms = [
        PermissionDefinition(
            permission_id="admin_all",
            action="*",
            resource="*",
            description="Full administrative access",
        )
    ]
    user_perms = [
        PermissionDefinition(
            permission_id="user_read",
            action="read",
            resource="*",
        ),
        PermissionDefinition(
            permission_id="user_write",
            action="update",
            resource="*",
        ),
    ]
    roles = [
        RoleDefinition(
            name="admin",
            label="Administrator",
            permissions=admin_perms,
            is_system_role=True,
        ),
        RoleDefinition(
            name="user",
            label="Standard User",
            permissions=user_perms,
            is_default=True,
        ),
    ]
    if "manager" in lower:
        roles.append(
            RoleDefinition(
                name="manager",
                label="Manager",
                permissions=user_perms
                + [
                    PermissionDefinition(
                        permission_id="mgr_approve",
                        action="approve",
                        resource="*",
                    )
                ],
            )
        )
    return roles


def extract_constraints(text: str, entities: List[EntityDefinition]) -> List[ConstraintDefinition]:
    constraints: List[ConstraintDefinition] = []
    for ent in entities:
        for field in ent.fields:
            if field.field_type == FieldType.EMAIL:
                constraints.append(
                    ConstraintDefinition(
                        constraint_id=f"unique_{ent.name.lower()}_{field.name}",
                        name=f"Unique {ent.name} {field.name}",
                        description=f"{field.name} must be unique per {ent.name}",
                        constraint_type="uniqueness",
                        expression=f"unique({ent.name}.{field.name})",
                        affected_entities=[ent.name],
                        enforcement_layer="db",
                    )
                )
    lower = text.lower()
    if "must" in lower or "required" in lower or "cannot" in lower:
        constraints.append(
            ConstraintDefinition(
                constraint_id="business_rule_1",
                name="Explicit business rule",
                description="Business rule inferred from requirement language",
                constraint_type="business_rule",
                expression="See canonicalized requirement text",
                is_hard=True,
            )
        )
    return constraints


def canonicalize_text(raw: str) -> CanonicalizedIntent:
    cleaned = re.sub(r"\s+", " ", raw.strip())
    cleaned = re.sub(r"[^\w\s\-\.,:;!?']", "", cleaned)
    hints: Dict[str, str] = {}
    if re.search(r"\b(must|shall|required)\b", cleaned, re.I):
        hints["strict_requirements"] = True
    if re.search(r"\b(optional|may|can)\b", cleaned, re.I):
        hints["optional_features"] = True
    ambiguities: List[str] = []
    if re.search(r"\betc\.?\b|\band so on\b", cleaned, re.I):
        ambiguities.append("Incomplete enumeration detected")
    return CanonicalizedIntent(
        canonical_text=cleaned,
        intent_hints=hints,
        ambiguity_flags=ambiguities,
    )
