"""
api.schemas
===========
Pydantic models for orchestration API responses.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class PhaseSummary(BaseModel):
    phase_id: str
    passed: bool
    contract_type: str
    execute_ms: float
    validate_repair_ms: float
    total_ms: float
    repair_cycles: int
    injected: Optional[str] = None
    summary: Dict[str, Any] = Field(default_factory=dict)


class ValidationReportSummary(BaseModel):
    phase_id: str
    cycle: int
    passed: bool
    total_errors: int
    duration_ms: float
    violations: List[Dict[str, Any]] = Field(default_factory=list)


class RepairEventSummary(BaseModel):
    phase_id: str
    cycle: int
    success: bool
    repaired_nodes: int
    duration_ms: float
    details: Dict[str, Any] = Field(default_factory=dict)


class OrchestrationEventSummary(BaseModel):
    timestamp: Optional[str] = None
    event: str
    payload: Dict[str, Any] = Field(default_factory=dict)


class RuntimeNodeState(BaseModel):
    name: str
    type: str
    status: str
    last_error: Optional[str] = None
    restart_count: int = 0


class RuntimeGraphState(BaseModel):
    app_name: str = ""
    overall_status: str = "unknown"
    nodes: List[RuntimeNodeState] = Field(default_factory=list)
    edge_count: int = 0
    snapshot_count: int = 0
    heal_attempts: int = 0
    total_heals: int = 0
    total_failures: int = 0
    startup_order: List[str] = Field(default_factory=list)
    execution_events: List[Dict[str, str]] = Field(default_factory=list)


class MetricsSnapshot(BaseModel):
    run_id: str
    run_state: str
    total_ms: float
    total_token_usage: int = 0
    total_llm_calls: int = 0
    total_repair_attempts: int = 0
    phases_passed: int = 0
    phases_total: int = 0
    validation_event_count: int = 0
    repair_event_count: int = 0
    captured_at: Optional[str] = None


class OrchestrationRunResponse(BaseModel):
    """Full orchestration state returned by synthesis and repair endpoints."""

    run_id: str
    scenario_id: str
    run_state: str
    succeeded: bool
    prompt: str = ""
    phase_summaries: List[PhaseSummary] = Field(default_factory=list)
    validation_reports: List[ValidationReportSummary] = Field(default_factory=list)
    repair_events: List[RepairEventSummary] = Field(default_factory=list)
    orchestration_events: List[OrchestrationEventSummary] = Field(default_factory=list)
    runtime_graph: Optional[RuntimeGraphState] = None
    metrics_snapshot: MetricsSnapshot
    recovery_trace: Optional[Dict[str, Any]] = None


class SynthesizeRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    scenario_id: Optional[str] = None
    inject: Optional[str] = Field(None, description="Fault injection key during synthesis")
    post_recovery: Optional[str] = Field(None, description="Post-run recovery injection key")


class InjectFailureRequest(BaseModel):
    run_id: str
    injection: str = Field(..., description="e.g. phase3:rbac, phase4:node_fail")
    phase_id: Optional[str] = Field(
        None,
        description="Override target phase; defaults to injection registry phase",
    )


class TriggerRepairRequest(BaseModel):
    run_id: str
    phase_id: str = "phase3"
    revalidate: bool = True


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "synthesis-orchestration"
    active_run_id: Optional[str] = None
    stored_runs: int = 0


class RuntimeInvokeRequest(BaseModel):
    run_id: str
    method: str
    path: str
    body: Dict[str, Any] = Field(default_factory=dict)
    role: Optional[str] = None


class RuntimeInvokeResponse(BaseModel):
    status: str = "ok"
    data: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
