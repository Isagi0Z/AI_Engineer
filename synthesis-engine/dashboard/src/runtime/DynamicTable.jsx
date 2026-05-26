import { useCallback, useEffect, useState } from 'react'
import { resolveEntityForComponent } from './binding_engine'
import { RuntimeButton, RuntimeCard } from './primitives'
import { useRuntime } from './RuntimeContext'
import { callBoundEndpoint } from './runtimeApi'

export function DynamicTable({ component, onAction, refreshKey = 0 }) {
  const { bindings, runId, role } = useRuntime()
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const entity = component.entity_context || resolveEntityForComponent(bindings, component.component_name)
  const binding = entity ? bindings.entities[entity] : null

  const load = useCallback(async () => {
    if (!binding?.list || !runId) {
      setRows([
        { id: '1', name: 'Placeholder row', status: 'mock' },
      ])
      return
    }
    setLoading(true)
    setError(null)
    try {
      const res = await callBoundEndpoint(bindings, binding.list, runId, {}, null, role)
      const data = res.data ?? res
      if (data?.items) setRows(data.items)
      else if (Array.isArray(data)) setRows(data)
      else if (data && typeof data === 'object') setRows([data])
      else setRows([])
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }, [binding, bindings, runId, role])

  useEffect(() => {
    load()
  }, [load, refreshKey])

  const fields = component.fields || []
  const columns =
    fields.length > 0
      ? fields.map((f) => f.field_name)
      : rows[0]
        ? Object.keys(rows[0])
        : ['id']

  return (
    <RuntimeCard title={component.title || component.component_name}>
      <div className="mb-2 flex flex-wrap gap-2">
        {(component.actions || []).includes('create') && (
          <RuntimeButton label="Create" onClick={() => onAction?.('create', component)} />
        )}
        <RuntimeButton label="Refresh" variant="secondary" onClick={load} />
      </div>
      {error && <p className="mb-2 text-[10px] text-[#f85149]">{error}</p>}
      {loading ? (
        <p className="font-mono text-[10px] text-[#8b949e]">Loading…</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse font-mono text-[11px]">
            <thead>
              <tr className="border-b border-[#21262d] text-left text-[10px] uppercase text-[#8b949e]">
                {columns.map((col) => (
                  <th key={col} className="py-1 pr-3">
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={row.id ?? i} className="border-b border-[#21262d]/50 hover:bg-[#161b22]">
                  {columns.map((col) => (
                    <td key={col} className="py-1.5 pr-3 text-[#c9d1d9]">
                      {String(row[col] ?? '—')}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </RuntimeCard>
  )
}
