import { useMemo, useState } from 'react'
import type { PhaseTrace } from '../types'
import { Panel } from './Panel'

/** Canonical 4-phase synthesis pipeline (always shown). */
const SYNTHESIS_PHASES = [
  {
    id: 'phase1',
    label: 'Semantic extraction',
    contract: 'ValidatedSemanticIR',
  },
  {
    id: 'phase2',
    label: 'Blueprint synthesis',
    contract: 'ExecutableSystemBlueprint',
  },
  {
    id: 'phase3',
    label: 'Contract synthesis',
    contract: 'ExecutableAppSpec',
  },
  {
    id: 'phase4',
    label: 'Runtime compilation',
    contract: 'RuntimeGraph',
  },
] as const

export type PhaseExecutionState =
  | 'pending'
  | 'executing'
  | 'passed'
  | 'failed'
  | 'repaired'
  | 'injected'

interface PhaseTimelineProps {
  phases: PhaseTrace[]
  totalMs: number
  /** Phase currently running (optional live hint from parent). */
  activePhaseId?: string | null
}

function resolveExecutionState(
  trace: PhaseTrace | undefined,
  isActive: boolean,
): PhaseExecutionState {
  if (!trace) return isActive ? 'executing' : 'pending'
  if (!trace.passed) return 'failed'
  if (trace.repair_cycles > 0) return 'repaired'
  if (trace.injected) return 'injected'
  return 'passed'
}

const STATE_STYLES: Record<
  PhaseExecutionState,
  { border: string; dot: string; badge: string; label: string }
> = {
  pending: {
    border: 'border-[#30363d]',
    dot: 'bg-[#484f58]',
    badge: 'bg-[#21262d] text-[#8b949e]',
    label: 'Pending',
  },
  executing: {
    border: 'border-[#58a6ff]',
    dot: 'bg-[#58a6ff] animate-pulse',
    badge: 'bg-[#388bfd26] text-[#58a6ff]',
    label: 'Executing',
  },
  passed: {
    border: 'border-[#3fb950]',
    dot: 'bg-[#3fb950]',
    badge: 'bg-[#23863626] text-[#3fb950]',
    label: 'Complete',
  },
  failed: {
    border: 'border-[#f85149]',
    dot: 'bg-[#f85149]',
    badge: 'bg-[#da363326] text-[#f85149]',
    label: 'Failed',
  },
  repaired: {
    border: 'border-[#3fb950]',
    dot: 'bg-[#3fb950]',
    badge: 'bg-[#d2992226] text-[#d29922]',
    label: 'Repaired',
  },
  injected: {
    border: 'border-[#d29922]',
    dot: 'bg-[#d29922]',
    badge: 'bg-[#d2992226] text-[#d29922]',
    label: 'Recovered',
  },
}

function formatMs(ms: number): string {
  if (ms < 1) return '<1 ms'
  if (ms >= 1000) return `${(ms / 1000).toFixed(2)} s`
  return `${ms.toFixed(ms < 10 ? 1 : 0)} ms`
}

function TimingBar({
  label,
  ms,
  maxMs,
  colorClass,
}: {
  label: string
  ms: number
  maxMs: number
  colorClass: string
}) {
  const pct = maxMs > 0 ? Math.min(100, (ms / maxMs) * 100) : 0
  return (
    <div className="space-y-0.5">
      <div className="flex justify-between text-[10px] text-[#8b949e]">
        <span>{label}</span>
        <span className="tabular-nums text-[#c9d1d9]">{formatMs(ms)}</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-[#21262d]">
        <div
          className={`h-full rounded-full transition-all ${colorClass}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  )
}

function ValidatorSummary({ validations }: { validations: PhaseTrace['validations'] }) {
  if (validations.length === 0) {
    return <p className="text-[10px] text-[#484f58]">No validation cycles recorded.</p>
  }

  return (
    <div className="space-y-2">
      {validations.map((v) => (
        <div
          key={v.cycle}
          className="rounded border border-[#21262d] bg-[#010409] px-2 py-1.5"
        >
          <div className="mb-1 flex flex-wrap items-center gap-2 text-[10px]">
            <span className="text-[#8b949e]">cycle {v.cycle}</span>
            <span
              className={
                v.passed
                  ? 'font-semibold text-[#3fb950]'
                  : 'font-semibold text-[#f85149]'
              }
            >
              {v.passed ? 'PASS' : `FAIL (${v.total_errors})`}
            </span>
            <span className="text-[#484f58]">{formatMs(v.duration_ms)}</span>
          </div>
          {v.violations.length > 0 ? (
            <ul className="space-y-1 border-t border-[#21262d] pt-1">
              {v.violations.map((viol, i) => (
                <li key={`${v.cycle}-${viol.rule_id ?? i}`} className="text-[10px]">
                  <span
                    className={
                      viol.blocking ? 'text-[#f85149]' : 'text-[#d29922]'
                    }
                  >
                    {viol.rule_id ?? 'rule'}
                  </span>
                  <span className="text-[#8b949e]"> — </span>
                  <span className="text-[#c9d1d9]">{viol.message ?? '—'}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-[10px] text-[#484f58]">No violations.</p>
          )}
        </div>
      ))}
    </div>
  )
}

function RepairSummary({ repairs }: { repairs: PhaseTrace['repairs'] }) {
  if (repairs.length === 0) {
    return <p className="text-[10px] text-[#484f58]">No repair cycles executed.</p>
  }

  return (
    <div className="space-y-2">
      {repairs.map((r) => (
        <div
          key={r.cycle}
          className="rounded border border-[#21262d] bg-[#010409] px-2 py-1.5"
        >
          <div className="flex flex-wrap items-center gap-2 text-[10px]">
            <span className="text-[#8b949e]">cycle {r.cycle}</span>
            <span
              className={
                r.success ? 'font-semibold text-[#3fb950]' : 'font-semibold text-[#f85149]'
              }
            >
              {r.success ? 'REPAIR_OK' : 'REPAIR_FAIL'}
            </span>
            <span className="text-[#8b949e]">{r.repaired_nodes} nodes</span>
            <span className="text-[#484f58]">{formatMs(r.duration_ms)}</span>
          </div>
          {Object.keys(r.details).length > 0 && (
            <pre className="mt-1 overflow-x-auto whitespace-pre-wrap text-[9px] text-[#79c0ff]">
              {JSON.stringify(r.details, null, 2)}
            </pre>
          )}
        </div>
      ))}
    </div>
  )
}

export function PhaseTimeline({ phases, totalMs, activePhaseId }: PhaseTimelineProps) {
  const phaseById = useMemo(() => {
    const map = new Map<string, PhaseTrace>()
    for (const p of phases) map.set(p.phase_id, p)
    return map
  }, [phases])

  const [expanded, setExpanded] = useState<Set<string>>(() => {
    const firstWithData = SYNTHESIS_PHASES.find((s) => phaseById.has(s.id))?.id
    return new Set(firstWithData ? [firstWithData] : [])
  })

  const toggleExpanded = (phaseId: string) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(phaseId)) next.delete(phaseId)
      else next.add(phaseId)
      return next
    })
  }

  const executedCount = SYNTHESIS_PHASES.filter((s) => phaseById.has(s.id)).length
  const passedCount = phases.filter((p) => p.passed).length

  return (
    <Panel
      title="Phase Execution Timeline"
      subtitle={`${passedCount}/${SYNTHESIS_PHASES.length} passed · ${formatMs(totalMs)} total`}
    >
      <div className="space-y-0">
        {SYNTHESIS_PHASES.map((meta, index) => {
          const trace = phaseById.get(meta.id)
          const isActive = activePhaseId === meta.id
          const state = resolveExecutionState(trace, isActive)
          const styles = STATE_STYLES[state]
          const isOpen = expanded.has(meta.id)
          const phaseMaxMs = trace?.total_ms ?? 1

          return (
            <div key={meta.id} className="relative flex gap-3">
              {/* Vertical connector */}
              {index < SYNTHESIS_PHASES.length - 1 && (
                <div
                  className="absolute left-[7px] top-6 h-[calc(100%-12px)] w-px bg-[#30363d]"
                  aria-hidden
                />
              )}

              {/* Status dot */}
              <div
                className={`relative z-10 mt-1.5 size-3.5 shrink-0 rounded-full ring-2 ring-[#0d1117] ${styles.dot}`}
                title={styles.label}
              />

              <div className="min-w-0 flex-1 pb-4">
                {/* Phase header row */}
                <button
                  type="button"
                  onClick={() => trace && toggleExpanded(meta.id)}
                  disabled={!trace}
                  className={`w-full rounded-lg border px-3 py-2 text-left transition ${
                    trace ? 'cursor-pointer hover:bg-[#161b22]' : 'cursor-default opacity-70'
                  } ${styles.border} bg-[#010409]`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-[#c9d1d9]">
                          {meta.id}
                        </span>
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-wide ${styles.badge}`}
                        >
                          {styles.label}
                        </span>
                        {trace && trace.repair_cycles > 0 && (
                          <span className="font-mono text-[9px] text-[#d29922]">
                            repair ×{trace.repair_cycles}
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 text-[10px] text-[#8b949e]">{meta.label}</p>
                      <p className="font-mono text-[9px] text-[#484f58]">{meta.contract}</p>
                    </div>

                    {trace ? (
                      <div className="shrink-0 text-right font-mono text-[10px]">
                        <div className="font-semibold text-[#c9d1d9]">
                          {formatMs(trace.total_ms)}
                        </div>
                        <div className="text-[#8b949e]">
                          exec {formatMs(trace.execute_ms)} · val{' '}
                          {formatMs(trace.validate_repair_ms)}
                        </div>
                        {trace.injected && (
                          <div className="text-[#d29922]">inject: {trace.injected}</div>
                        )}
                      </div>
                    ) : (
                      <span className="font-mono text-[10px] text-[#484f58]">—</span>
                    )}
                  </div>

                  {trace && (
                    <div className="mt-2 flex items-center gap-1 text-[9px] text-[#58a6ff]">
                      <span
                        className={`inline-block transition-transform ${isOpen ? 'rotate-90' : ''}`}
                      >
                        ▶
                      </span>
                      <span>{isOpen ? 'Hide details' : 'Show details'}</span>
                    </div>
                  )}
                </button>

                {/* Timing breakdown (always when trace exists) */}
                {trace && (
                  <div className="mt-2 space-y-2 rounded border border-[#21262d] bg-[#0d1117] px-3 py-2">
                    <p className="font-mono text-[9px] uppercase tracking-wider text-[#8b949e]">
                      Timing
                    </p>
                    <TimingBar
                      label="Execute"
                      ms={trace.execute_ms}
                      maxMs={phaseMaxMs}
                      colorClass="bg-[#58a6ff]"
                    />
                    <TimingBar
                      label="Validate / repair"
                      ms={trace.validate_repair_ms}
                      maxMs={phaseMaxMs}
                      colorClass="bg-[#d29922]"
                    />
                    <TimingBar
                      label="Phase total"
                      ms={trace.total_ms}
                      maxMs={Math.max(totalMs, trace.total_ms)}
                      colorClass="bg-[#3fb950]"
                    />
                  </div>
                )}

                {/* Expandable details */}
                {trace && isOpen && (
                  <div className="mt-2 space-y-3 rounded border border-[#30363d] bg-[#010409] p-3 font-mono text-[11px]">
                    <div>
                      <h3 className="mb-1 text-[9px] font-semibold uppercase tracking-wider text-[#8b949e]">
                        Contract summary
                      </h3>
                      <pre className="max-h-40 overflow-auto whitespace-pre-wrap text-[#79c0ff]">
                        {JSON.stringify(trace.summary, null, 2)}
                      </pre>
                    </div>

                    <div>
                      <h3 className="mb-1.5 text-[9px] font-semibold uppercase tracking-wider text-[#8b949e]">
                        Validators ({trace.validations.length} cycles)
                      </h3>
                      <ValidatorSummary validations={trace.validations} />
                    </div>

                    <div>
                      <h3 className="mb-1.5 text-[9px] font-semibold uppercase tracking-wider text-[#8b949e]">
                        Repairs ({trace.repairs.length} cycles)
                      </h3>
                      <RepairSummary repairs={trace.repairs} />
                    </div>

                    {trace.started_at && (
                      <p className="text-[9px] text-[#484f58]">
                        started {new Date(trace.started_at).toLocaleString()}
                      </p>
                    )}
                  </div>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {executedCount === 0 && (
        <p className="mt-2 text-center font-mono text-[11px] text-[#484f58]">
          Run synthesis to populate the phase timeline.
        </p>
      )}
    </Panel>
  )
}
