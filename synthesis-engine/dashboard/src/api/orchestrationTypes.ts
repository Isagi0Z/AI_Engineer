/**
 * Types aligned with backend api.schemas (OrchestrationRunResponse).
 */

export interface PhaseSummary {
  phase_id: string
  passed: boolean
  contract_type: string
  execute_ms: number
  validate_repair_ms: number
  total_ms: number
  repair_cycles: number
  injected?: string | null
  summary: Record<string, unknown>
}

export interface ValidationReport {
  phase_id: string
  cycle: number
  passed: boolean
  total_errors: number
  duration_ms: number
  violations: Violation[]
}

export interface Violation {
  rule_id?: string
  message?: string
  blocking?: boolean
}

export interface RepairEvent {
  phase_id: string
  cycle: number
  success: boolean
  repaired_nodes: number
  duration_ms: number
  details: Record<string, unknown>
}

export interface OrchestrationEvent {
  timestamp?: string | null
  event: string
  payload: Record<string, unknown>
}

export interface RuntimeNodeState {
  name: string
  type: string
  status: string
  last_error?: string | null
  restart_count?: number
}

export interface RuntimeGraphState {
  app_name: string
  overall_status: string
  nodes: RuntimeNodeState[]
  edge_count: number
  snapshot_count: number
  heal_attempts: number
  total_heals: number
  total_failures: number
  startup_order: string[]
  execution_events: { type: string; description: string }[]
}

export interface MetricsSnapshot {
  run_id: string
  run_state: string
  total_ms: number
  total_token_usage: number
  total_llm_calls: number
  total_repair_attempts: number
  phases_passed: number
  phases_total: number
  validation_event_count: number
  repair_event_count: number
  captured_at?: string | null
}

export interface OrchestrationRunResponse {
  run_id: string
  scenario_id: string
  run_state: string
  succeeded: boolean
  prompt: string
  phase_summaries: PhaseSummary[]
  validation_reports: ValidationReport[]
  repair_events: RepairEvent[]
  orchestration_events: OrchestrationEvent[]
  runtime_graph: RuntimeGraphState | null
  metrics_snapshot: MetricsSnapshot
  recovery_trace?: Record<string, unknown> | null
}

/** Fault injection keys (backend FailureInjection registry). */
export type FailureCategory =
  | 'phase3:rbac'
  | 'phase3:binding'
  | 'phase4:node_fail'
  | 'phase1:empty_entities'
  | string

export interface SynthesizeOptions {
  scenarioId?: string
  inject?: FailureCategory
  postRecovery?: FailureCategory
}

export interface InjectFailureOptions {
  runId?: string
  phaseId?: string
}

export interface TriggerRepairOptions {
  runId?: string
  phaseId?: string
  revalidate?: boolean
}

export interface HealthStatus {
  status: string
  service: string
  active_run_id: string | null
  stored_runs: number
}
