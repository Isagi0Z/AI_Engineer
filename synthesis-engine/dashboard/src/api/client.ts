/**
 * Dashboard-facing API layer.
 * Orchestration helpers live in orchestrationService.ts; this module adapts
 * responses to the legacy DashboardPayload shape used by UI components.
 */

import type { DashboardPayload, ScenarioMeta } from '../types'
import { apiGet } from './http'
import {
  fetchHealth,
  injectFailure as injectFailureApi,
  synthesize as synthesizeApi,
  triggerRepair as triggerRepairApi,
} from './orchestrationService'
import type { OrchestrationRunResponse } from './orchestrationTypes'

export {
  synthesize,
  injectFailure,
  triggerRepair,
  fetchRuntimeGraph,
  fetchMetrics,
  fetchHealth,
  getActiveRunId,
  setActiveRunId,
} from './orchestrationService'
export { ApiError, apiFetch, apiGet, apiPost } from './http'
export type * from './orchestrationTypes'

function toDashboardPayload(r: OrchestrationRunResponse): DashboardPayload {
  const validations = r.validation_reports.flatMap((vr) =>
    vr.violations.length
      ? vr.violations.map((viol) => ({
          phase_id: vr.phase_id,
          cycle: vr.cycle,
          passed: vr.passed,
          rule_id: viol.rule_id,
          message: viol.message,
          blocking: viol.blocking,
          duration_ms: vr.duration_ms,
        }))
      : [
          {
            phase_id: vr.phase_id,
            cycle: vr.cycle,
            passed: vr.passed,
            duration_ms: vr.duration_ms,
          },
        ],
  )

  const phases = r.phase_summaries.map((ps) => ({
    phase_id: ps.phase_id,
    started_at: null,
    execute_ms: ps.execute_ms,
    validate_repair_ms: ps.validate_repair_ms,
    total_ms: ps.total_ms,
    repair_cycles: ps.repair_cycles,
    passed: ps.passed,
    contract_type: ps.contract_type,
    summary: ps.summary,
    injected: ps.injected ?? null,
    validations: r.validation_reports
      .filter((v) => v.phase_id === ps.phase_id)
      .map((v) => ({
        cycle: v.cycle,
        passed: v.passed,
        total_errors: v.total_errors,
        duration_ms: v.duration_ms,
        violations: v.violations,
      })),
    repairs: r.repair_events
      .filter((x) => x.phase_id === ps.phase_id)
      .map((x) => ({
        cycle: x.cycle,
        success: x.success,
        repaired_nodes: x.repaired_nodes,
        duration_ms: x.duration_ms,
        details: x.details,
      })),
  }))

  const rg = r.runtime_graph
  const m = r.metrics_snapshot

  return {
    run_id: r.run_id,
    scenario_id: r.scenario_id,
    run_state: r.run_state,
    succeeded: r.succeeded,
    total_ms: m.total_ms,
    prompt: r.prompt,
    phases,
    validations,
    repairs: r.repair_events.map((re) => ({
      phase_id: re.phase_id,
      cycle: re.cycle,
      success: re.success,
      repaired_nodes: re.repaired_nodes,
      duration_ms: re.duration_ms,
      details: re.details,
    })),
    events: r.orchestration_events.map((e) => ({
      timestamp: e.timestamp ?? null,
      event: e.event,
      payload: e.payload,
    })),
    metrics: {
      total_ms: m.total_ms,
      run_state: m.run_state,
      total_token_usage: m.total_token_usage,
      total_llm_calls: m.total_llm_calls,
      total_repair_attempts: m.total_repair_attempts,
      phases_passed: m.phases_passed,
      phases_total: m.phases_total,
      validation_events: m.validation_event_count,
      repair_events: m.repair_event_count,
    },
    runtime_graph: rg
      ? {
          app_name: rg.app_name,
          overall_status: rg.overall_status,
          nodes: rg.nodes,
          edges: rg.edge_count,
          snapshots: rg.snapshot_count,
          heal_attempts: rg.heal_attempts,
          total_heals: rg.total_heals,
          total_failures: rg.total_failures,
          execution_events: rg.execution_events,
        }
      : null,
    startup_order: rg?.startup_order ?? [],
    recovery_trace: r.recovery_trace,
    runtime_config: null,
  }
}

/** UI adapter: synthesize → DashboardPayload */
export async function startSynthesis(body: {
  prompt: string
  scenario_id?: string
  inject?: string
  post_recovery?: string
}): Promise<DashboardPayload> {
  const data = await synthesizeApi(body.prompt, {
    scenarioId: body.scenario_id,
    inject: body.inject,
    postRecovery: body.post_recovery,
  })
  return toDashboardPayload(data)
}

export async function fetchScenarios(): Promise<ScenarioMeta[]> {
  const data = await apiGet<{ scenarios: ScenarioMeta[] }>('/scenarios')
  return data.scenarios
}

export async function healthCheck(): Promise<boolean> {
  try {
    await fetchHealth()
    return true
  } catch {
    return false
  }
}

/** UI adapter for runtime action buttons */
export async function runtimeAction(
  runId: string,
  action: string,
  options?: { phase_id?: string; inject?: string },
): Promise<DashboardPayload> {
  if (action === 'repair') {
    const data = await triggerRepairApi({ runId, phaseId: options?.phase_id })
    return toDashboardPayload(data)
  }
  if (action === 'inject_fail' && options?.inject) {
    const data = await injectFailureApi(options.inject, {
      runId,
      phaseId: options.phase_id,
    })
    return toDashboardPayload(data)
  }
  if (action === 'reload') {
    await injectFailureApi(options?.inject ?? 'phase4:node_fail', {
      runId,
      phaseId: 'phase4',
    })
    const data = await triggerRepairApi({ runId, phaseId: 'phase4' })
    return toDashboardPayload(data)
  }
  throw new Error(`Unknown action: ${action}`)
}
