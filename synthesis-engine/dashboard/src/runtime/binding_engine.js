/**
 * Bind UI schema components → API endpoints → entity contexts.
 */

/**
 * @param {import('./types').UISchemaContract} uiSchema
 * @param {import('./types').APIContract} apiContract
 * @returns {import('./types').BindingMap}
 */
export function buildBindingMap(uiSchema, apiContract) {
  const basePath = (apiContract?.base_path || '/api/v1').replace(/\/$/, '')
  const endpoints = apiContract?.endpoints || []
  /** @type {Record<string, import('./types').EntityBinding>} */
  const entities = {}

  for (const ep of endpoints) {
    const entity = ep.entity_context
    if (!entity) continue
    if (!entities[entity]) {
      entities[entity] = { entity, componentName: entity }
    }
    const method = String(ep.method).toUpperCase()
    const hasPathParam = ep.path.includes('{')
    if (method === 'GET' && !hasPathParam) entities[entity].list = ep
    else if (method === 'GET' && hasPathParam) entities[entity].get = ep
    else if (method === 'POST') entities[entity].create = ep
    else if (method === 'PUT' || method === 'PATCH') entities[entity].update = ep
    else if (method === 'DELETE') entities[entity].delete = ep
  }

  /** @type {Record<string, string>} */
  const componentToEntity = {}
  const layoutBindings = uiSchema?.global_layout?.bindings || {}
  for (const [comp, entity] of Object.entries(layoutBindings)) {
    if (entity) componentToEntity[comp] = String(entity)
  }
  for (const comp of uiSchema?.components || []) {
    if (comp.entity_context) {
      componentToEntity[comp.component_name] = comp.entity_context
    }
  }

  return { entities, componentToEntity, basePath }
}

/**
 * @param {import('./types').BindingMap} bindings
 * @param {import('./types').APIContract} apiContract
 * @param {import('./types').RBACContract | undefined} rbac
 */
export function validateBindings(bindings, apiContract, rbac) {
  /** @type {import('./types').SchemaValidationIssue[]} */
  const issues = []
  const endpointIds = new Set((apiContract?.endpoints || []).map((e) => e.endpoint_id))
  const permIds = new Set([
    ...(rbac?.policy_rules || []).map((r) => r.rule_id),
    ...Object.values(rbac?.role_hierarchy || {}).flat(),
  ])

  for (const [entity, binding] of Object.entries(bindings.entities)) {
    for (const key of ['list', 'get', 'create', 'update', 'delete']) {
      const ep = binding[key]
      if (ep && !endpointIds.has(ep.endpoint_id)) {
        issues.push({
          code: 'RT-BIND-001',
          message: `Orphan endpoint '${ep.endpoint_id}' for entity '${entity}'`,
          blocking: true,
        })
      }
      if (ep?.auth_required && ep.required_permission_ids?.length) {
        for (const pid of ep.required_permission_ids) {
          if (permIds.size > 0 && !permIds.has(pid)) {
            issues.push({
              code: 'RT-BIND-002',
              message: `RBAC permission '${pid}' missing for '${ep.endpoint_id}'`,
              blocking: true,
            })
          }
        }
      }
    }
  }

  const blocking = issues.filter((i) => i.blocking !== false)
  return { passed: blocking.length === 0, issues }
}

/**
 * @param {import('./types').BindingMap} bindings
 * @param {string} componentName
 */
export function resolveEntityForComponent(bindings, componentName) {
  return bindings.componentToEntity[componentName] || null
}

/**
 * @param {import('./types').BindingMap} bindings
 * @param {import('./types').CompiledEndpoint} endpoint
 */
export function resolveEndpointPath(bindings, endpoint) {
  const base = bindings.basePath || ''
  const path = endpoint.path.startsWith('/') ? endpoint.path : `/${endpoint.path}`
  return `${base}${path}`
}
