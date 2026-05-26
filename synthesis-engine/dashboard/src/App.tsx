import { useCallback, useEffect, useState } from 'react'
import {
  fetchScenarios,
  healthCheck,
  runtimeAction,
  startSynthesis,
} from './api/client'
import { MetricsSummary } from './components/MetricsSummary'
import { PhaseTimeline } from './components/PhaseTimeline'
import { PromptPanel } from './components/PromptPanel'
import { RepairLog } from './components/RepairLog'
import { RuntimeActions } from './components/RuntimeActions'
import { RuntimeGraphSummary } from './components/RuntimeGraphSummary'
import { ValidationLog } from './components/ValidationLog'
import { mockPayload } from './mock/demoPayload'
import { RuntimeInspector } from './components/RuntimeInspector'
import { RuntimeRenderer } from './runtime'
import type { DashboardPayload, ScenarioMeta } from './types'

function App() {
  const [scenarios, setScenarios] = useState<ScenarioMeta[]>([])
  const [payload, setPayload] = useState<DashboardPayload | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [apiOnline, setApiOnline] = useState(false)
  const [useMock, setUseMock] = useState(false)
  const [uiHotReload, setUiHotReload] = useState<string[] | undefined>(undefined)
  const [dataRefresh, setDataRefresh] = useState(0)

  useEffect(() => {
    ;(async () => {
      const ok = await healthCheck()
      setApiOnline(ok)
      if (ok) {
        try {
          setScenarios(await fetchScenarios())
        } catch {
          setScenarios([
            { id: 'crm', title: 'CRM', domain: 'saas' },
            { id: 'lms', title: 'LMS', domain: 'education' },
          ])
        }
      } else {
        setUseMock(true)
        setScenarios([
          { id: 'crm', title: 'CRM (mock)', domain: 'demo' },
          { id: 'conflicting', title: 'Conflicting (mock)', domain: 'stress' },
        ])
      }
    })()
  }, [])

  const handleRun = useCallback(
    async (opts: {
      prompt: string
      scenarioId?: string
      inject?: string
      postRecovery?: string
    }) => {
      setLoading(true)
      setError(null)
      try {
        if (useMock && !apiOnline) {
          await new Promise((r) => setTimeout(r, 600))
          setPayload({ ...mockPayload, prompt: opts.prompt, scenario_id: opts.scenarioId ?? 'mock' })
        } else {
          const result = await startSynthesis({
            prompt: opts.prompt,
            scenario_id: opts.scenarioId,
            inject: opts.inject,
            post_recovery: opts.postRecovery,
          })
          setPayload(result)
          setUseMock(false)
          setDataRefresh((n) => n + 1)
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
      } finally {
        setLoading(false)
      }
    },
    [apiOnline, useMock],
  )

  const handleRuntimeAction = useCallback(
    async (action: string, opts?: { phase_id?: string; inject?: string }) => {
      if (!payload?.run_id) return
      setLoading(true)
      setError(null)
      try {
        if (useMock && !apiOnline) {
          setPayload({
            ...mockPayload,
            run_id: payload.run_id,
            recovery_trace: { action, mock: true, final_passing: true },
          })
        } else {
          const updated = await runtimeAction(payload.run_id, action, opts)
          setPayload(updated)
          if (action === 'repair' || action === 'reload') {
            setUiHotReload(updated.runtime_config?.ui_schema?.components?.map((c) => c.component_name))
          }
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
      } finally {
        setLoading(false)
      }
    },
    [payload?.run_id, apiOnline, useMock],
  )

  return (
    <div className="flex min-h-full flex-col bg-[#010409] text-[#c9d1d9]">
      <header className="border-b border-[#21262d] bg-[#0d1117] px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="font-mono text-sm font-bold tracking-wide text-[#c9d1d9]">
              SYNTHESIS ENGINE
            </h1>
            <p className="font-mono text-[10px] text-[#8b949e]">
              Orchestration control panel · phases 1→2→3→4
            </p>
          </div>
          <div className="flex items-center gap-3 font-mono text-[10px]">
            <span className={apiOnline ? 'text-[#3fb950]' : 'text-[#d29922]'}>
              {apiOnline ? '● API online' : '○ API offline (mock mode)'}
            </span>
            {payload && (
              <span className="text-[#484f58]">
                scenario: <span className="text-[#79c0ff]">{payload.scenario_id}</span>
              </span>
            )}
          </div>
        </div>
      </header>

      {error && (
        <div className="border-b border-[#f85149]/40 bg-[#da3633]/10 px-4 py-2 font-mono text-xs text-[#f85149]">
          {error}
        </div>
      )}

      <main className="grid flex-1 gap-3 p-3 lg:grid-cols-[minmax(280px,320px)_1fr] lg:grid-rows-[auto_1fr_auto]">
        <div className="lg:row-span-2">
          <PromptPanel scenarios={scenarios} loading={loading} onRun={handleRun} />
        </div>

        <div className="flex min-h-0 flex-col gap-3 lg:col-start-2">
          {payload ? (
            <PhaseTimeline phases={payload.phases} totalMs={payload.total_ms} />
          ) : (
            <div className="rounded border border-dashed border-[#30363d] p-8 text-center font-mono text-xs text-[#484f58]">
              Awaiting synthesis run. Select a scenario and execute the pipeline.
            </div>
          )}
        </div>

        <div className="grid gap-3 lg:col-start-2 lg:grid-cols-2">
          <MetricsSummary payload={payload} apiOnline={apiOnline && !useMock} />
          <RuntimeGraphSummary
            graph={payload?.runtime_graph ?? null}
            startupOrder={payload?.startup_order ?? []}
          />
        </div>

        <div className="grid gap-3 lg:col-span-2 lg:grid-cols-2">
          <ValidationLog entries={payload?.validations ?? []} />
          <RepairLog entries={payload?.repairs ?? []} />
        </div>

        <div className="lg:col-span-2">
          <RuntimeActions
            runId={payload?.run_id ?? null}
            loading={loading}
            onAction={handleRuntimeAction}
          />
        </div>

        {payload?.runtime_config && (
          <>
            <div className="lg:col-span-2">
              <RuntimeInspector
                runId={payload.run_id}
                config={payload.runtime_config}
                onDataChange={() => setDataRefresh((n) => n + 1)}
              />
            </div>
            <div className="lg:col-span-2">
              <RuntimeRenderer
                key={`${payload.run_id}-${dataRefresh}`}
                config={payload.runtime_config}
                runId={payload.run_id}
                metrics={payload.metrics}
                hotReloadComponents={uiHotReload}
                onEvent={(event: string, envelope: Record<string, unknown>) => {
                  console.debug('[EventBus]', event, envelope)
                }}
              />
            </div>
          </>
        )}
      </main>
    </div>
  )
}

export default App
