"""
phase3.state
============
Phase3ExecutionState — contract synthesis working state.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from core.contracts.base import DependencyGraph
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from core.contracts.phase3_contracts import (
    APIContract,
    DBSchemaContract,
    EventContract,
    ExecutableAppSpec,
    RBACContract,
    RuntimeMetadata,
    UISchemaContract,
    WorkflowContract,
)
from phase3.types.type_registry import TypeRegistry


class Phase3ExecutionState(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    blueprint: ExecutableSystemBlueprint
    type_registry: Optional[TypeRegistry] = None
    db_schema: Optional[DBSchemaContract] = None
    api_contract: Optional[APIContract] = None
    ui_schema: Optional[UISchemaContract] = None
    rbac_contract: Optional[RBACContract] = None
    workflow_contract: Optional[WorkflowContract] = None
    event_contract: Optional[EventContract] = None
    runtime_metadata: Optional[RuntimeMetadata] = None
    cross_contract_graph: DependencyGraph = Field(default_factory=DependencyGraph)
    app_spec: Optional[ExecutableAppSpec] = None
