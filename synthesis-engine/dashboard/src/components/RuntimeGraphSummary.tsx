import type { RuntimeGraphSummary as RuntimeGraphType } from '../types'
import { Panel } from './Panel'

interface Props {
  graph: RuntimeGraphType | null
  startupOrder: string[]
}

function nodeStatusClass(status: string) {
  if (status === 'running' || status === 'ready') return 'bg-[#238636]/30 text-[#3fb950]'
  if (status === 'failed') return 'bg-[#da3633]/30 text-[#f85149]'
  if (status === 'degraded') return 'bg-[#9e6a03]/30 text-[#d29922]'
  return 'bg-[#30363d] text-[#8b949e]'
}

export function RuntimeGraphSummary({ graph, startupOrder }: Props) {
  if (!graph) {
    return (
      <Panel title="Runtime Graph" subtitle="Phase 4 not completed">
        <p className="font-mono text-xs text-[#484f58]">No runtime graph available.</p>
      </Panel>
    )
  }

  return (
    <Panel
      title="Runtime Graph"
      subtitle={`${graph.app_name} · ${graph.overall_status}`}
      className="h-full"
    >
      <div className="space-y-3 font-mono text-[11px]">
        <div className="grid grid-cols-2 gap-2 text-[#8b949e] sm:grid-cols-4">
          <div>
            <span className="text-[#484f58]">nodes</span> {graph.nodes.length}
          </div>
          <div>
            <span className="text-[#484f58]">edges</span> {graph.edges}
          </div>
          <div>
            <span className="text-[#484f58]">snapshots</span> {graph.snapshots}
          </div>
          <div>
            <span className="text-[#484f58]">heals</span> {graph.total_heals}
          </div>
        </div>

        <div>
          <p className="mb-1 text-[10px] uppercase text-[#8b949e]">Startup order</p>
          <div className="flex flex-wrap gap-1">
            {startupOrder.map((name, i) => (
              <span key={name} className="text-[#484f58]">
                {i > 0 && ' → '}
                <span className="text-[#79c0ff]">{name}</span>
              </span>
            ))}
          </div>
        </div>

        <div>
          <p className="mb-1 text-[10px] uppercase text-[#8b949e]">Runtime nodes</p>
          <div className="space-y-1">
            {graph.nodes.map((n) => (
              <div
                key={n.name}
                className="flex items-center justify-between rounded border border-[#21262d] px-2 py-1"
              >
                <span className="text-[#c9d1d9]">
                  {n.name}{' '}
                  <span className="text-[#484f58]">({n.type})</span>
                </span>
                <span className={`rounded px-1.5 py-0.5 text-[10px] ${nodeStatusClass(n.status)}`}>
                  {n.status}
                </span>
              </div>
            ))}
          </div>
        </div>

        {graph.execution_events.length > 0 && (
          <div>
            <p className="mb-1 text-[10px] uppercase text-[#8b949e]">Execution events</p>
            {graph.execution_events.slice(-5).map((ev, i) => (
              <div key={i} className="text-[#8b949e]">
                <span className="text-[#58a6ff]">{ev.type}</span> {ev.description}
              </div>
            ))}
          </div>
        )}
      </div>
    </Panel>
  )
}
