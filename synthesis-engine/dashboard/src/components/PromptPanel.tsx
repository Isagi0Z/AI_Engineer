import { useEffect, useState } from 'react'
import type { ScenarioMeta } from '../types'
import { Panel } from './Panel'

interface PromptPanelProps {
  scenarios: ScenarioMeta[]
  loading: boolean
  onRun: (opts: {
    prompt: string
    scenarioId?: string
    inject?: string
    postRecovery?: string
  }) => void
}

const INJECTIONS = [
  { value: '', label: 'None' },
  { value: 'phase3:rbac', label: 'phase3:rbac' },
  { value: 'phase3:binding', label: 'phase3:binding' },
  { value: 'phase4:node_fail', label: 'phase4:node_fail' },
  { value: 'phase1:empty_entities', label: 'phase1:empty_entities' },
]

export function PromptPanel({ scenarios, loading, onRun }: PromptPanelProps) {
  const [prompt, setPrompt] = useState('')
  const [scenarioId, setScenarioId] = useState('crm')
  const [inject, setInject] = useState('')
  const [postRecovery, setPostRecovery] = useState('')

  useEffect(() => {
    const s = scenarios.find((x) => x.id === scenarioId)
    if (s && !prompt) {
      // leave empty until user picks scenario - load on select
    }
  }, [scenarioId, scenarios, prompt])

  const loadScenarioPrompt = (id: string) => {
    setScenarioId(id)
    // Prompt loaded from server on run; placeholder hint only
    const hints: Record<string, string> = {
      crm: 'B2B CRM with customers, contacts, deals, RBAC, premium analytics...',
      lms: 'Multi-tenant LMS with courses, enrollment, certificates...',
      inventory: 'Inventory system with products, warehouses, orders...',
      vague: 'Build something modern for our startup...',
      conflicting: 'Support platform with conflicting auth requirements...',
    }
    setPrompt(hints[id] ?? '')
  }

  return (
    <Panel
      title="Prompt Input"
      subtitle="Natural language → 4-phase synthesis pipeline"
      className="h-full"
    >
      <div className="flex h-full flex-col gap-3">
        <label className="text-[10px] uppercase text-[#8b949e]">Scenario preset</label>
        <select
          value={scenarioId}
          onChange={(e) => loadScenarioPrompt(e.target.value)}
          className="rounded border border-[#30363d] bg-[#161b22] px-2 py-1.5 font-mono text-xs text-[#c9d1d9]"
        >
          <option value="">Custom (no preset)</option>
          {scenarios.map((s) => (
            <option key={s.id} value={s.id}>
              {s.id} — {s.title}
            </option>
          ))}
        </select>

        <label className="text-[10px] uppercase text-[#8b949e]">User prompt</label>
        <textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          rows={8}
          placeholder="Describe the application to synthesize..."
          className="flex-1 resize-none rounded border border-[#30363d] bg-[#010409] p-2 font-mono text-xs leading-relaxed text-[#3fb950] placeholder:text-[#484f58] focus:border-[#58a6ff] focus:outline-none"
        />

        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="text-[10px] uppercase text-[#8b949e]">Inject fault</label>
            <select
              value={inject}
              onChange={(e) => setInject(e.target.value)}
              className="mt-1 w-full rounded border border-[#30363d] bg-[#161b22] px-2 py-1 font-mono text-[10px]"
            >
              {INJECTIONS.map((i) => (
                <option key={i.value} value={i.value}>
                  {i.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-[10px] uppercase text-[#8b949e]">Post recovery</label>
            <select
              value={postRecovery}
              onChange={(e) => setPostRecovery(e.target.value)}
              className="mt-1 w-full rounded border border-[#30363d] bg-[#161b22] px-2 py-1 font-mono text-[10px]"
            >
              {INJECTIONS.map((i) => (
                <option key={i.value} value={i.value}>
                  {i.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <button
          type="button"
          disabled={loading || !prompt.trim()}
          onClick={() =>
            onRun({
              prompt,
              scenarioId: scenarioId || undefined,
              inject: inject || undefined,
              postRecovery: postRecovery || undefined,
            })
          }
          className="rounded bg-[#238636] px-3 py-2 font-mono text-xs font-semibold uppercase tracking-wide text-white hover:bg-[#2ea043] disabled:cursor-not-allowed disabled:opacity-40"
        >
          {loading ? 'Running pipeline...' : 'Execute synthesis'}
        </button>
      </div>
    </Panel>
  )
}
