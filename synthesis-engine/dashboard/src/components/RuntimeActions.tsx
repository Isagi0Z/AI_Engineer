import { Panel } from './Panel'

interface RuntimeActionsProps {
  runId: string | null
  loading: boolean
  onAction: (action: string, opts?: { phase_id?: string; inject?: string }) => void
}

export function RuntimeActions({ runId, loading, onAction }: RuntimeActionsProps) {
  const disabled = !runId || loading

  const buttons = [
    {
      id: 'validate',
      label: 'Validate phase4',
      action: 'validate',
      opts: { phase_id: 'phase4' },
      desc: 'Re-run validators on runtime graph',
    },
    {
      id: 'inject_fail',
      label: 'Inject runtime fault',
      action: 'inject_fail',
      opts: { inject: 'phase4:node_fail' },
      desc: 'Mark first runtime node FAILED',
    },
    {
      id: 'reload',
      label: 'Hot reload / recover',
      action: 'reload',
      opts: { inject: 'phase4:node_fail' },
      desc: 'Post-recovery hot patch cycle',
    },
    {
      id: 'repair_p3',
      label: 'Repair phase3',
      action: 'repair',
      opts: undefined,
      desc: 'Trigger contract repair on AppSpec',
      custom: true,
    },
  ] as const

  return (
    <Panel title="Runtime Actions" subtitle="Orchestration control (no product UI)">
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {buttons.map((b) => (
          <button
            key={b.id}
            type="button"
            disabled={disabled}
            onClick={() => {
              if ('custom' in b && b.custom) {
                onAction('repair', { phase_id: 'phase3', inject: 'phase3:rbac' })
              } else {
                onAction(b.action, b.opts)
              }
            }}
            className="rounded border border-[#30363d] bg-[#161b22] px-3 py-2 text-left hover:border-[#58a6ff] disabled:opacity-40"
          >
            <div className="font-mono text-xs font-semibold text-[#58a6ff]">{b.label}</div>
            <div className="mt-1 text-[10px] text-[#8b949e]">{b.desc}</div>
          </button>
        ))}
      </div>
      {!runId && (
        <p className="mt-2 font-mono text-[10px] text-[#484f58]">
          Execute a synthesis run to enable runtime controls.
        </p>
      )}
    </Panel>
  )
}
