import { useCallback, useEffect, useMemo, useState } from 'react'
import { validateBindings } from './binding_engine'
import { resolveComponent } from './component_registry'
import { DynamicDashboard } from './DynamicDashboard'
import { DynamicForm } from './DynamicForm'
import { DynamicTable } from './DynamicTable'
import {
  RuntimeLayout,
  RuntimeNavbar,
  RuntimePage,
  RuntimeSidebar,
} from './primitives'
import { RuntimeProvider, useComponentVersion, useRuntime } from './RuntimeContext'
import { validateUISchema } from './schema_validator'
import { buildRenderTree, filterTreeByRoute } from './tree_builder'

function NodeRenderer({ node, metrics, onFormSuccess }) {
  const version = useComponentVersion(node.id)
  const { activeRoute, setActiveRoute, config, hotReload } = useRuntime()
  const key = `${node.id}-${version}`

  if (node.type === 'navbar') {
    return (
      <RuntimeNavbar
        key={key}
        appName={node.props?.appName || config?.ui_schema?.app_name}
        status={config?.runtime_graph?.overall_status}
      />
    )
  }

  if (node.type === 'sidebar') {
    return (
      <RuntimeSidebar
        key={key}
        items={node.props?.items || []}
        activeRoute={activeRoute}
        onNavigate={(route) => setActiveRoute(route)}
      />
    )
  }

  if (node.type === 'layout') {
    return (
      <RuntimeLayout key={key} layoutType={node.props?.layoutType}>
        {node.children?.map((child) => (
          <NodeRenderer
            key={child.id}
            node={child}
            metrics={metrics}
            onFormSuccess={onFormSuccess}
          />
        ))}
      </RuntimeLayout>
    )
  }

  if (node.type === 'page') {
    return (
      <RuntimePage key={key} title={node.props?.title}>
        {node.children?.map((child) => (
          <NodeRenderer
            key={child.id}
            node={child}
            metrics={metrics}
            onFormSuccess={onFormSuccess}
          />
        ))}
      </RuntimePage>
    )
  }

  if (node.component) {
    const Comp = resolveComponent(node.type)
    const comp = node.component

        if (Comp === DynamicTable) {
          return (
            <DynamicTable
              key={key}
              component={comp}
              refreshKey={version}
              onAction={(action) => {
                if (action === 'create') hotReload([comp.component_name])
              }}
            />
          )
        }
    if (Comp === DynamicForm) {
      return <DynamicForm key={key} component={comp} onSuccess={onFormSuccess} />
    }
    if (Comp === DynamicDashboard) {
      return <DynamicDashboard key={key} component={comp} metrics={metrics} />
    }

    return (
      <Comp key={key} title={comp.title} description={comp.description}>
        <pre className="overflow-x-auto font-mono text-[10px] text-[#79c0ff]">
          {JSON.stringify(comp, null, 2)}
        </pre>
      </Comp>
    )
  }

  return null
}

function RuntimeRendererInner({ metrics, renderTree: renderTreeProp }) {
  const { config, bindings, hotReload, activeRoute, role, setRole } = useRuntime()
  const [showForm, setShowForm] = useState(null)

  const validation = useMemo(() => {
    const uiVal = validateUISchema(config.ui_schema, bindings)
    const bindVal = validateBindings(bindings, config.api_contract, config.rbac_contract)
    return {
      passed: uiVal.passed && bindVal.passed,
      issues: [...uiVal.issues, ...bindVal.issues],
    }
  }, [config, bindings])

  const tree = useMemo(() => {
    if (renderTreeProp) return renderTreeProp
    const base = buildRenderTree(config.ui_schema)
    return filterTreeByRoute(base, activeRoute, config.ui_schema.navigation || [])
  }, [renderTreeProp, config.ui_schema, activeRoute])

  const onFormSuccess = useCallback(() => {
    setShowForm(null)
    hotReload()
  }, [hotReload])

  if (!validation.passed) {
    return (
      <div className="rounded border border-[#f85149]/40 bg-[#da3633]/10 p-3 font-mono text-[11px]">
        <p className="mb-2 font-semibold text-[#f85149]">UI schema validation failed</p>
        <ul className="space-y-1 text-[#c9d1d9]">
          {validation.issues
            .filter((i) => i.blocking !== false)
            .map((i) => (
              <li key={`${i.code}-${i.message}`}>
                [{i.code}] {i.message}
              </li>
            ))}
        </ul>
      </div>
    )
  }

  return (
    <div className="flex min-h-[480px] flex-col gap-2 rounded border border-[#21262d] bg-[#010409] p-3">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#21262d] pb-2">
        <p className="font-mono text-[10px] uppercase tracking-wider text-[#58a6ff]">
          Live UI runtime · {config.ui_schema.app_name}
        </p>
        <div className="flex items-center gap-2">
          <label className="font-mono text-[10px] text-[#8b949e]">
            role
            <select
              className="ml-1 rounded border border-[#30363d] bg-[#0d1117] px-1 py-0.5 text-[#c9d1d9]"
              value={role}
              onChange={(e) => setRole(e.target.value)}
            >
              <option value="admin">admin</option>
              <option value="user">user</option>
              <option value="guest">guest</option>
            </select>
          </label>
          <button
            type="button"
            className="font-mono text-[10px] text-[#79c0ff] hover:underline"
            onClick={() => hotReload()}
          >
            hot reload
          </button>
        </div>
      </div>
      {showForm && (
        <DynamicForm
          component={showForm}
          onSuccess={onFormSuccess}
        />
      )}
      <NodeRenderer node={tree} metrics={metrics} onFormSuccess={onFormSuccess} />
    </div>
  )
}

/**
 * Root runtime interpreter — renders UISchemaContract as live React UI.
 */
export function RuntimeRenderer({
  config,
  runId,
  metrics,
  onEvent,
  hotReloadComponents,
  renderTree = null,
}) {
  if (!config?.ui_schema) {
    return (
      <div className="rounded border border-dashed border-[#30363d] p-6 text-center font-mono text-xs text-[#484f58]">
        No UI schema available for this run.
      </div>
    )
  }

  return (
    <RuntimeProvider config={config} runId={runId} onEvent={onEvent}>
      <RuntimeRendererWithHotReload
        metrics={metrics}
        onEvent={onEvent}
        hotReloadComponents={hotReloadComponents}
        renderTree={renderTree}
      />
    </RuntimeProvider>
  )
}

function RuntimeRendererWithHotReload({ metrics, onEvent, hotReloadComponents, renderTree }) {
  const { hotReload } = useRuntime()

  useEffect(() => {
    if (hotReloadComponents?.length) {
      hotReload(hotReloadComponents)
    }
  }, [hotReloadComponents, hotReload])

  return <RuntimeRendererInner metrics={metrics} renderTree={renderTree} />
}

export function hotReloadUI(componentNames) {
  return componentNames
}
