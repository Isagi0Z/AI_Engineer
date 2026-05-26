import { useCallback, useEffect, useState } from 'react'
import { apiGet } from '../api/http'
import { invokeRuntimeApi } from '../runtime/runtimeApi'
import { Panel } from './Panel'
import type { RuntimeConfig } from '../types'

interface RuntimeInspectorProps {
  runId: string | null
  config: RuntimeConfig | null
  basePath?: string
  onDataChange?: () => void
}

export function RuntimeInspector({ runId, config, onDataChange }: RuntimeInspectorProps) {
  const [tab, setTab] = useState<'routes' | 'tables' | 'data' | 'crud'>('routes')
  const [routes, setRoutes] = useState<{ method: string; path: string; endpoint_id: string }[]>([])
  const [tables, setTables] = useState<string[]>([])
  const [selectedTable, setSelectedTable] = useState('')
  const [rows, setRows] = useState<Record<string, unknown>[]>([])
  const [crudMethod, setCrudMethod] = useState('GET')
  const [crudPath, setCrudPath] = useState('')
  const [crudBody, setCrudBody] = useState('{}')
  const [crudResult, setCrudResult] = useState('')
  const [loading, setLoading] = useState(false)

  const base = config?.api_contract?.base_path || '/api/v1'

  const refreshMeta = useCallback(async () => {
    if (!runId) return
    try {
      const r = await apiGet<{ routes: typeof routes }>('/runtime-routes', { run_id: runId })
      setRoutes(r.routes || config?.live_routes || [])
      const t = await apiGet<{ tables: string[] }>('/runtime-tables', { run_id: runId })
      setTables(t.tables || config?.live_tables || [])
      if (!selectedTable && t.tables?.[0]) setSelectedTable(t.tables[0])
    } catch {
      setRoutes(config?.live_routes || config?.api_contract?.endpoints?.map((e) => ({
        method: e.method,
        path: e.path,
        endpoint_id: e.endpoint_id,
      })) || [])
      setTables(config?.live_tables || [])
    }
  }, [runId, config, selectedTable])

  const refreshData = useCallback(async () => {
    if (!runId || !selectedTable) return
    setLoading(true)
    try {
      const res = await apiGet<{ rows: Record<string, unknown>[] }>('/runtime-data', {
        run_id: runId,
        table: selectedTable,
        limit: '50',
      })
      setRows(res.rows || [])
    } catch {
      setRows([])
    } finally {
      setLoading(false)
    }
  }, [runId, selectedTable])

  useEffect(() => {
    refreshMeta()
  }, [refreshMeta])

  useEffect(() => {
    if (tab === 'data') refreshData()
  }, [tab, refreshData])

  const runCrud = async () => {
    if (!runId) return
    setLoading(true)
    try {
      let body: Record<string, unknown> = {}
      if (crudMethod !== 'GET') {
        body = JSON.parse(crudBody)
      }
      const path = crudPath.startsWith('/') ? crudPath : `${base}${crudPath.startsWith('/') ? '' : '/'}${crudPath}`
      const res = await invokeRuntimeApi(runId, crudMethod, path, body, 'admin')
      setCrudResult(JSON.stringify(res, null, 2))
      await refreshData()
      onDataChange?.()
    } catch (e) {
      setCrudResult(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }

  const quickContactCrud = async (action: 'list' | 'create' | 'delete') => {
    const contactEp = config?.api_contract?.endpoints?.find((e) => {
      if (e.entity_context !== 'Contact') return false
      if (action === 'list') return e.method === 'GET' && !e.path.includes('{')
      if (action === 'create') return e.method === 'POST'
      if (action === 'delete') return e.method === 'DELETE' && e.path.includes('{')
      return false
    })
    if (!contactEp) {
      setCrudResult('No Contact endpoint in contract')
      return
    }
    setCrudMethod(contactEp.method)
    setCrudPath(`${base}${contactEp.path}`)
    if (action === 'delete') {
      if (!rows.length && runId && selectedTable) {
        try {
          const res = await apiGet<{ rows: Record<string, unknown>[] }>('/runtime-data', {
            run_id: runId,
            table: selectedTable || 'contacts',
            limit: '1',
          })
          if (res.rows?.length) setRows(res.rows)
        } catch {
          /* ignore */
        }
      }
      const id = rows[0]?.id
      if (!id) {
        setCrudResult('No contact row to delete — create or list first')
        return
      }
      const path = `${base}${contactEp.path.replace('{id}', String(id))}`
      setCrudMethod('DELETE')
      setCrudPath(path)
      if (!runId) return
      setLoading(true)
      try {
        const res = await invokeRuntimeApi(runId, 'DELETE', path, {}, 'admin')
        setCrudResult(JSON.stringify(res, null, 2))
        await refreshData()
        onDataChange?.()
      } catch (e) {
        setCrudResult(e instanceof Error ? e.message : String(e))
      } finally {
        setLoading(false)
      }
      return
    }
    if (action === 'create') {
      setCrudBody(JSON.stringify({ name: 'Jane Doe', email: 'jane@example.com' }, null, 2))
      if (!runId) return
      setLoading(true)
      try {
        const res = await invokeRuntimeApi(
          runId,
          'POST',
          `${base}${contactEp.path}`,
          { name: 'Jane Doe', email: 'jane@example.com' },
          'admin',
        )
        setCrudResult(JSON.stringify(res, null, 2))
        await refreshData()
        onDataChange?.()
      } catch (e) {
        setCrudResult(e instanceof Error ? e.message : String(e))
      } finally {
        setLoading(false)
      }
      return
    }
    await runCrud()
  }

  if (!runId || !config) {
    return (
      <Panel title="Runtime Inspector" subtitle="Execute synthesis to inspect live runtime">
        <p className="font-mono text-[11px] text-[#484f58]">No active run.</p>
      </Panel>
    )
  }

  return (
    <Panel title="Runtime Inspector" subtitle={`Live CRUD · ${base}`}>
      <div className="mb-2 flex flex-wrap gap-1 font-mono text-[10px]">
        {(['routes', 'tables', 'data', 'crud'] as const).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setTab(t)}
            className={`rounded px-2 py-1 ${
              tab === t ? 'bg-[#388bfd26] text-[#58a6ff]' : 'text-[#8b949e] hover:bg-[#161b22]'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === 'routes' && (
        <table className="w-full border-collapse font-mono text-[10px]">
          <thead>
            <tr className="border-b border-[#21262d] text-left text-[#8b949e]">
              <th className="py-1 pr-2">Method</th>
              <th className="py-1 pr-2">Path</th>
              <th className="py-1">ID</th>
            </tr>
          </thead>
          <tbody>
            {routes.map((r) => (
              <tr
                key={r.endpoint_id}
                className="cursor-pointer border-b border-[#21262d]/40 hover:bg-[#161b22]"
                onClick={() => {
                  setCrudMethod(r.method)
                  setCrudPath(`${base}${r.path}`)
                  setTab('crud')
                }}
              >
                <td className="py-1 text-[#79c0ff]">{r.method}</td>
                <td className="py-1 text-[#c9d1d9]">{r.path}</td>
                <td className="py-1 text-[#484f58]">{r.endpoint_id}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {tab === 'tables' && (
        <ul className="space-y-1 font-mono text-[11px]">
          {tables.map((t) => (
            <li key={t}>
              <button
                type="button"
                className={`w-full rounded px-2 py-1 text-left ${
                  selectedTable === t ? 'bg-[#388bfd26] text-[#58a6ff]' : 'text-[#8b949e] hover:bg-[#161b22]'
                }`}
                onClick={() => {
                  setSelectedTable(t)
                  setTab('data')
                }}
              >
                {t}
              </button>
            </li>
          ))}
        </ul>
      )}

      {tab === 'data' && (
        <div>
          <p className="mb-2 font-mono text-[10px] text-[#8b949e]">
            Table: <span className="text-[#79c0ff]">{selectedTable || '—'}</span>
            {loading && ' · loading…'}
          </p>
          <div className="max-h-48 overflow-auto">
            <pre className="font-mono text-[10px] text-[#c9d1d9]">{JSON.stringify(rows, null, 2)}</pre>
          </div>
        </div>
      )}

      {tab === 'crud' && (
        <div className="space-y-2 font-mono text-[11px]">
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="rounded border border-[#30363d] px-2 py-1 text-[#79c0ff] hover:bg-[#161b22]"
              onClick={() => quickContactCrud('list')}
            >
              List Contacts
            </button>
            <button
              type="button"
              className="rounded border border-[#30363d] px-2 py-1 text-[#79c0ff] hover:bg-[#161b22]"
              onClick={() => quickContactCrud('create')}
            >
              Create Contact
            </button>
            <button
              type="button"
              className="rounded border border-[#30363d] px-2 py-1 text-[#f85149] hover:bg-[#161b22]"
              onClick={async () => {
                if (!selectedTable) setSelectedTable('contacts')
                await refreshData()
                await quickContactCrud('delete')
              }}
            >
              Delete First Contact
            </button>
          </div>
          <div className="flex gap-2">
            <select
              value={crudMethod}
              onChange={(e) => setCrudMethod(e.target.value)}
              className="rounded border border-[#30363d] bg-[#0d1117] px-2 py-1"
            >
              {['GET', 'POST', 'PUT', 'DELETE'].map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
            <input
              value={crudPath}
              onChange={(e) => setCrudPath(e.target.value)}
              placeholder={`${base}/...`}
              className="min-w-0 flex-1 rounded border border-[#30363d] bg-[#010409] px-2 py-1"
            />
            <button
              type="button"
              disabled={loading}
              onClick={runCrud}
              className="rounded border border-[#238636] bg-[#238636] px-2 py-1 text-white"
            >
              Run
            </button>
          </div>
          {crudMethod !== 'GET' && (
            <textarea
              value={crudBody}
              onChange={(e) => setCrudBody(e.target.value)}
              rows={4}
              className="w-full rounded border border-[#30363d] bg-[#010409] p-2 font-mono text-[10px]"
            />
          )}
          <pre className="max-h-40 overflow-auto rounded border border-[#21262d] bg-[#010409] p-2 text-[10px] text-[#c9d1d9]">
            {crudResult || '—'}
          </pre>
        </div>
      )}
    </Panel>
  )
}
