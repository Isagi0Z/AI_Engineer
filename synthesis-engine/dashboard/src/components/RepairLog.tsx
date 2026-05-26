import type { RepairEntry } from '../types'
import { Panel } from './Panel'

interface RepairLogProps {
  entries: RepairEntry[]
}

export function RepairLog({ entries }: RepairLogProps) {
  return (
    <Panel title="Repair Log" subtitle={`${entries.length} repair cycles`} className="h-full min-h-[200px]">
      <div className="space-y-2 font-mono text-[11px]">
        {entries.length === 0 ? (
          <p className="text-[#484f58]">No repair actions executed.</p>
        ) : (
          entries.map((e, i) => (
            <div
              key={`${e.phase_id}-${e.cycle}-${i}`}
              className="rounded border border-[#21262d] bg-[#010409] px-2 py-2"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[#58a6ff]">{e.phase_id}</span>
                <span className="text-[#8b949e]">cycle {e.cycle}</span>
                <span className={e.success ? 'text-[#3fb950]' : 'text-[#f85149]'}>
                  {e.success ? 'REPAIR_OK' : 'REPAIR_FAIL'}
                </span>
                <span className="text-[#8b949e]">{e.repaired_nodes} nodes</span>
                <span className="text-[#484f58]">{e.duration_ms.toFixed(1)} ms</span>
              </div>
            </div>
          ))
        )}
      </div>
    </Panel>
  )
}
