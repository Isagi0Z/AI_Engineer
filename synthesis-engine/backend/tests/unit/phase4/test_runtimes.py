"""Unit tests: isolated runtime interpreters."""

from __future__ import annotations

from core.contracts.enums import HTTPMethod
from core.contracts.phase3_contracts import (
    APIContract,
    APISchemaObject,
    APISchemaProperty,
    CompiledEndpoint,
    DBSchemaContract,
    RBACContract,
    TableDefinition,
    ColumnDefinition,
    WorkflowContract,
)
from core.contracts.phase3_contracts import PolicyRule
from core.contracts.primitives import (
    WorkflowDefinition,
    WorkflowState,
    WorkflowTransition,
)
from core.contracts.enums import WorkflowStateType
from phase4.runtimes.api_runtime import APIRuntime
from phase4.runtimes.db_runtime import DBRuntime
from phase4.runtimes.rbac_runtime import RBACRuntime
from phase4.runtimes.workflow_runtime import WorkflowRuntime


def test_api_runtime_validates_and_dispatches() -> None:
    schema = APISchemaObject(
        schema_name="CustomerCreate",
        properties=[APISchemaProperty(property_name="name", json_type="string")],
        required_fields=["name"],
    )
    contract = APIContract(
        base_path="/api/v1",
        endpoints=[
            CompiledEndpoint(
                endpoint_id="create",
                path="/customers",
                method=HTTPMethod.POST,
                summary="Create",
                auth_required=False,
                request_schema_ref="CustomerCreate",
                entity_context="Customer",
            )
        ],
        schema_components={"CustomerCreate": schema},
    )
    db = DBRuntime()
    db.load(
        DBSchemaContract(
            tables=[
                TableDefinition(
                    table_name="customers",
                    source_entity_name="Customer",
                    columns=[ColumnDefinition(column_name="name", sql_type="TEXT")],
                )
            ]
        )
    )
    api = APIRuntime()
    api.load(contract, db=db)
    result = api.handle("POST", "/customers", {"name": "Acme"})
    assert result["status"] == "ok"


def test_rbac_runtime_enforces_permissions() -> None:
    rbac = RBACRuntime()
    rbac.load(
        RBACContract(
            policy_rules=[
                PolicyRule(rule_id="p1", role_name="admin", resource="*", action="*"),
            ],
            default_role="guest",
        )
    )
    assert rbac.check_permissions("admin", ["p1"])
    try:
        rbac.enforce("guest", ["p1"])
        assert False, "expected PermissionError"
    except PermissionError:
        pass


def test_workflow_runtime_transitions() -> None:
    wf = WorkflowDefinition(
        name="order",
        states=[
            WorkflowState(state_id="draft", name="Draft", state_type=WorkflowStateType.INITIAL),
            WorkflowState(state_id="done", name="Done", state_type=WorkflowStateType.FINAL),
        ],
        transitions=[
            WorkflowTransition(
                transition_id="t1",
                from_state="draft",
                to_state="done",
                trigger="complete",
            )
        ],
        initial_state="draft",
        terminal_states=["done"],
    )
    rt = WorkflowRuntime()
    rt.load(WorkflowContract(workflows=[wf]))
    state = rt.fire_trigger("order", "ord-1", "complete")
    assert state == "done"
