import { RuntimeCard } from './primitives'
import { useRuntime } from './RuntimeContext'

export function DynamicDashboard({ component, metrics }) {
  const { config } = useRuntime()
  const graph = config?.runtime_graph
  const m = metrics || {}

  const widgets = [
    {
      label: 'Run state',
      value: m.run_state ?? '—',
      tone: 'text-[#58a6ff]',
    },
    {
      label: 'Phases passed',
      value: `${m.phases_passed ?? 0}/${m.phases_total ?? 4}`,
      tone: 'text-[#3fb950]',
    },
    {
      label: 'Repair attempts',
      value: String(m.total_repair_attempts ?? 0),
      tone: 'text-[#d29922]',
    },
    {
      label: 'Runtime status',
      value: graph?.overall_status ?? 'unknown',
      tone: 'text-[#79c0ff]',
    },
  ]

  return (
    <RuntimeCard title={component?.title || 'Dashboard'} description={component?.description}>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {widgets.map((w) => (
          <div
            key={w.label}
            className="rounded border border-[#21262d] bg-[#010409] px-3 py-2"
          >
            <p className="font-mono text-[9px] uppercase tracking-wider text-[#484f58]">
              {w.label}
            </p>
            <p className={`font-mono text-sm font-semibold ${w.tone}`}>{w.value}</p>
          </div>
        ))}
      </div>
      {graph?.nodes?.length > 0 && (
        <div className="mt-3">
          <p className="mb-1 font-mono text-[9px] uppercase text-[#484f58]">Runtime nodes</p>
          <ul className="flex flex-wrap gap-1">
            {graph.nodes.map((n) => (
              <li
                key={n.name}
                className="rounded border border-[#21262d] px-2 py-0.5 font-mono text-[10px] text-[#8b949e]"
              >
                {n.name}{' '}
                <span className={n.status === 'running' ? 'text-[#3fb950]' : 'text-[#d29922]'}>
                  {n.status}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </RuntimeCard>
  )
}
