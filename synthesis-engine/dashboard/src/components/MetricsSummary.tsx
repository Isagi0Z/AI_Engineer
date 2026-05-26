import type { DashboardPayload } from '../types'
import { Panel } from './Panel'

interface MetricsSummaryProps {
  payload: DashboardPayload | null
  apiOnline: boolean
}

export function MetricsSummary({ payload, apiOnline }: MetricsSummaryProps) {
  const m = payload?.metrics

  const tiles = [
    { label: 'Run state', value: payload?.run_state ?? '—', accent: true },
    { label: 'Total time', value: m ? `${m.total_ms.toFixed(0)} ms` : '—' },
    { label: 'Phases passed', value: m ? `${m.phases_passed}/${m.phases_total}` : '—' },
    { label: 'Repair attempts', value: m?.total_repair_attempts?.toString() ?? '—' },
    { label: 'LLM calls', value: m?.total_llm_calls?.toString() ?? '—' },
    { label: 'Tokens', value: m?.total_token_usage?.toString() ?? '—' },
    { label: 'Validation events', value: m?.validation_events?.toString() ?? '—' },
    { label: 'Repair events', value: m?.repair_events?.toString() ?? '—' },
    { label: 'API', value: apiOnline ? 'connected' : 'offline/mock' },
  ]

  return (
    <Panel title="Metrics" subtitle={payload ? `run ${payload.run_id.slice(0, 8)}…` : 'idle'}>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {tiles.map((t) => (
          <div
            key={t.label}
            className="rounded border border-[#21262d] bg-[#010409] px-2 py-2"
          >
            <div className="text-[10px] uppercase text-[#484f58]">{t.label}</div>
            <div
              className={`font-mono text-sm ${t.accent ? 'text-[#3fb950]' : 'text-[#c9d1d9]'}`}
            >
              {t.value}
            </div>
          </div>
        ))}
      </div>
    </Panel>
  )
}
