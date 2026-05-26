"""
phase4.state
============
Phase4ExecutionState — runtime compilation working state.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from core.contracts.base import DependencyGraph
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.phase4_contracts import RuntimeEdge, RuntimeGraph, RuntimeNode


class Phase4ExecutionState(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    app_spec: ExecutableAppSpec
    startup_order: List[str] = Field(default_factory=list)
    compiled_configs: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    planned_nodes: List[RuntimeNode] = Field(default_factory=list)
    planned_edges: List[RuntimeEdge] = Field(default_factory=list)
    execution_graph: DependencyGraph = Field(default_factory=DependencyGraph)

    event_bus: Any = None
    db_runtime: Any = None
    rbac_runtime: Any = None
    api_runtime: Any = None
    workflow_runtime: Any = None
    ui_runtime: Any = None

    runtime_graph: Optional[RuntimeGraph] = None
