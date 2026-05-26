import type { ValidationEntry } from '../types'
import { Panel } from './Panel'

interface ValidationLogProps {
  entries: ValidationEntry[]
}

export function ValidationLog({ entries }: ValidationLogProps) {
  return (
    <Panel title="Validation Log" subtitle={`${entries.length} entries`} className="h-full min-h-[200px]">
      <div className="font-mono text-[11px]">
        {entries.length === 0 ? (
          <p className="text-[#484f58]">No validation events recorded.</p>
        ) : (
          <table className="w-full border-collapse">
            <thead>
              <tr className="border-b border-[#21262d] text-left text-[10px] uppercase text-[#8b949e]">
                <th className="py-1 pr-2">Phase</th>
                <th className="py-1 pr-2">Cycle</th>
                <th className="py-1 pr-2">Rule</th>
                <th className="py-1">Message</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((e, i) => (
                <tr
                  key={`${e.phase_id}-${e.cycle}-${i}`}
                  className="border-b border-[#21262d]/50 hover:bg-[#161b22]"
                >
                  <td className="py-1.5 pr-2 text-[#58a6ff]">{e.phase_id}</td>
                  <td className="py-1.5 pr-2 text-[#8b949e]">{e.cycle}</td>
                  <td className="py-1.5 pr-2">
                    <span
                      className={
                        e.passed ? 'text-[#3fb950]' : e.blocking ? 'text-[#f85149]' : 'text-[#d29922]'
                      }
                    >
                      {e.rule_id ?? (e.passed ? 'PASS' : '—')}
                    </span>
                  </td>
                  <td className="py-1.5 text-[#c9d1d9]">{e.message ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </Panel>
  )
}
