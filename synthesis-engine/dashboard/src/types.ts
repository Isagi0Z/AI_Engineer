export interface PhaseTrace {
  phase_id: string
  started_at: string | null
  execute_ms: number
  validate_repair_ms: number
  total_ms: number
  repair_cycles: number
  passed: boolean
  contract_type: string
  summary: Record<string, unknown>
  injected: string | null
  validations: {
    cycle: number
    passed: boolean
    total_errors: number
    duration_ms: number
    violations: { rule_id?: string; message?: string; blocking?: boolean }[]
  }[]
  repairs: {
    cycle: number
    success: boolean
    repaired_nodes: number
    duration_ms: number
    details: Record<string, unknown>
  }[]
}

export interface ValidationEntry {
  phase_id: string
  cycle: number
  passed: boolean
  rule_id?: string
  message?: string
  blocking?: boolean
  duration_ms: number
}

export interface RepairEntry {
  phase_id: string
  cycle: number
  success: boolean
  repaired_nodes: number
  duration_ms: number
  details: Record<string, unknown>
}

export interface RuntimeNode {
  name: string
  type: string
  status: string
  last_error?: string | null
  restart_count?: number
}

export interface RuntimeGraphSummary {
  app_name: string
  overall_status: string
  nodes: RuntimeNode[]
  edges: number
  snapshots: number
  heal_attempts: number
  total_heals: number
  total_failures: number
  execution_events: { type: string; description: string }[]
}

export interface ScenarioMeta {
  id: string
  title: string
  domain: string
}

export interface UIFieldSpec {
  field_name: string
  label: string
  ui_type: string
  placeholder?: string | null
  required?: boolean
  read_only?: boolean
  display_order?: number
  options?: { value: unknown; label: string }[]
}

export interface UIComponentSpec {
  component_name: string
  component_type: string
  entity_context?: string | null
  title?: string
  description?: string | null
  fields?: UIFieldSpec[]
  actions?: string[]
  required_roles?: string[]
}

export interface RuntimeConfig {
  ui_schema: {
    app_name?: string
    theme?: Record<string, unknown>
    components: UIComponentSpec[]
    navigation?: { label?: string; route?: string; component?: string; entity?: string }[]
    global_layout?: Record<string, unknown> | null
  }
  api_contract: {
    base_path?: string
    endpoints: {
      endpoint_id: string
      path: string
      method: string
      entity_context?: string | null
      auth_required?: boolean
      required_permission_ids?: string[]
    }[]
  }
  rbac_contract?: Record<string, unknown>
  event_contract?: Record<string, unknown>
  runtime_graph?: RuntimeGraphSummary | null
  live_routes?: { method: string; path: string; endpoint_id: string }[]
  live_tables?: string[]
}

export interface DashboardPayload {
  run_id: string
  scenario_id: string
  run_state: string
  succeeded: boolean
  total_ms: number
  prompt: string
  phases: PhaseTrace[]
  validations: ValidationEntry[]
  repairs: RepairEntry[]
  events: { timestamp: string | null; event: string; payload: Record<string, unknown> }[]
  metrics: {
    total_ms: number
    run_state: string
    total_token_usage: number
    total_llm_calls: number
    total_repair_attempts: number
    phases_passed: number
    phases_total: number
    validation_events: number
    repair_events: number
  }
  runtime_graph: RuntimeGraphSummary | null
  startup_order: string[]
  recovery_trace?: Record<string, unknown> | null
  last_repair?: Record<string, unknown>
  runtime_config?: RuntimeConfig | null
}
