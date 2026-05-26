import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import { buildBindingMap } from './binding_engine'

const RuntimeCtx = createContext(null)

export function RuntimeProvider({ config, runId, children, onEvent }) {
  const [role, setRole] = useState(
    () => config?.rbac_contract?.default_role || 'admin',
  )
  const [activeRoute, setActiveRoute] = useState(
    () => config?.ui_schema?.navigation?.[0]?.route || '/',
  )
  const [reloadVersions, setReloadVersions] = useState({})

  const bindings = useMemo(
    () =>
      config
        ? buildBindingMap(config.ui_schema, config.api_contract)
        : { entities: {}, componentToEntity: {}, basePath: '/api/v1' },
    [config],
  )

  const hotReload = useCallback((componentNames) => {
    if (!componentNames?.length) {
      setReloadVersions((v) => ({ ...v, __all: (v.__all || 0) + 1 }))
      return
    }
    setReloadVersions((prev) => {
      const next = { ...prev }
      for (const name of componentNames) {
        next[name] = (next[name] || 0) + 1
      }
      return next
    })
  }, [])

  const publishEvent = useCallback(
    (eventName, payload) => {
      onEvent?.(eventName, payload)
    },
    [onEvent],
  )

  const value = useMemo(
    () => ({
      config,
      runId,
      role,
      setRole,
      bindings,
      activeRoute,
      setActiveRoute,
      reloadVersions,
      hotReload,
      publishEvent,
    }),
    [
      config,
      runId,
      role,
      bindings,
      activeRoute,
      reloadVersions,
      hotReload,
      publishEvent,
    ],
  )

  return <RuntimeCtx.Provider value={value}>{children}</RuntimeCtx.Provider>
}

export function useRuntime() {
  const ctx = useContext(RuntimeCtx)
  if (!ctx) throw new Error('useRuntime requires RuntimeProvider')
  return ctx
}

export function useComponentVersion(componentName) {
  const { reloadVersions } = useRuntime()
  return reloadVersions[componentName] ?? reloadVersions.__all ?? 0
}
