import { useMemo } from 'react'
import { useRuntime } from './RuntimeContext'
import { buildRenderTree, filterTreeByRoute } from './tree_builder'
import { RuntimeRenderer } from './RuntimeRenderer'

/** Route-scoped page wrapper around RuntimeRenderer. */
export function RuntimePage({ route, metrics, config, runId, onEvent, hotReloadComponents }) {
  const tree = useMemo(() => {
    if (!config?.ui_schema) return null
    const base = buildRenderTree(config.ui_schema)
    const r = route || config.ui_schema.navigation?.[0]?.route || '/'
    return filterTreeByRoute(base, r, config.ui_schema.navigation || [])
  }, [config, route])

  if (!config) return null

  return (
    <RuntimeRenderer
      config={config}
      runId={runId}
      metrics={metrics}
      onEvent={onEvent}
      hotReloadComponents={hotReloadComponents}
      renderTree={tree}
    />
  )
}

export function RuntimePageFromContext({ route, metrics }) {
  const { config } = useRuntime()
  return <RuntimePage route={route} metrics={metrics} config={config} />
}
