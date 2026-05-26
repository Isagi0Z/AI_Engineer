/**
 * Orchestration dashboard API helpers (fetch only).
 *
 * Active run_id is updated after synthesize, injectFailure, and triggerRepair
 * so fetchRuntimeGraph() / fetchMetrics() can omit runId.
 */

import { apiGet, apiPost } from './http'
import type {
  FailureCategory,
  HealthStatus,
  InjectFailureOptions,
  MetricsSnapshot,
  OrchestrationRunResponse,
  RuntimeGraphState,
  SynthesizeOptions,
  TriggerRepairOptions,
} from './orchestrationTypes'

let activeRunId: string | null = null

export function getActiveRunId(): string | null {
  return activeRunId
}

export function setActiveRunId(runId: string | null): void {
  activeRunId = runId
}

function trackRun(response: OrchestrationRunResponse): OrchestrationRunResponse {
  activeRunId = response.run_id
  return response
}

function resolveRunId(explicit?: string): string {
  const id = explicit ?? activeRunId
  if (!id) {
    throw new Error('No active run. Call synthesize() first or pass runId.')
  }
  return id
}

/**
 * POST /synthesize — run phases 1→4.
 */
export async function synthesize(
  prompt: string,
  options: SynthesizeOptions = {},
): Promise<OrchestrationRunResponse> {
  const data = await apiPost<OrchestrationRunResponse>('/synthesize', {
    prompt,
    scenario_id: options.scenarioId,
    inject: options.inject,
    post_recovery: options.postRecovery,
  })
  return trackRun(data)
}

/**
 * POST /inject-failure — corrupt contract for validate/repair demo.
 * @param category Injection key (e.g. `phase3:rbac`, `phase4:node_fail`).
 */
export async function injectFailure(
  category: FailureCategory,
  options: InjectFailureOptions = {},
): Promise<OrchestrationRunResponse> {
  const data = await apiPost<OrchestrationRunResponse>('/inject-failure', {
    run_id: resolveRunId(options.runId),
    injection: category,
    phase_id: options.phaseId,
  })
  return trackRun(data)
}

/**
 * POST /trigger-repair — validator + repair router on existing run.
 */
export async function triggerRepair(
  options: TriggerRepairOptions = {},
): Promise<OrchestrationRunResponse> {
  const data = await apiPost<OrchestrationRunResponse>('/trigger-repair', {
    run_id: resolveRunId(options.runId),
    phase_id: options.phaseId ?? 'phase3',
    revalidate: options.revalidate ?? true,
  })
  return trackRun(data)
}

/**
 * GET /runtime-graph — live runtime node state.
 */
export async function fetchRuntimeGraph(runId?: string): Promise<RuntimeGraphState> {
  return apiGet<RuntimeGraphState>('/runtime-graph', {
    run_id: runId ?? activeRunId ?? undefined,
  })
}

/**
 * GET /metrics — metrics snapshot for a run.
 */
export async function fetchMetrics(runId?: string): Promise<MetricsSnapshot> {
  return apiGet<MetricsSnapshot>('/metrics', {
    run_id: runId ?? activeRunId ?? undefined,
  })
}

/**
 * GET /health — API availability and active run hint.
 */
export async function fetchHealth(): Promise<HealthStatus> {
  const health = await apiGet<HealthStatus>('/health')
  if (health.active_run_id) {
    activeRunId = health.active_run_id
  }
  return health
}

export type {
  FailureCategory,
  InjectFailureOptions,
  MetricsSnapshot,
  OrchestrationRunResponse,
  RuntimeGraphState,
  SynthesizeOptions,
  TriggerRepairOptions,
}
