/**
 * Validate UISchemaContract + bindings before runtime render.
 */

const SUPPORTED_TYPES = new Set([
  'page',
  'layout',
  'table',
  'form',
  'card',
  'navbar',
  'sidebar',
  'button',
  'list_view',
  'detail_view',
  'dashboard',
  'kanban',
])

const TYPE_ALIASES = {
  list_view: 'table',
  detail_view: 'form',
  kanban: 'card',
}

export function normalizeComponentType(raw) {
  const t = String(raw || 'card').toLowerCase()
  return TYPE_ALIASES[t] || t
}

/**
 * @param {import('./types').UISchemaContract} uiSchema
 * @param {import('./types').BindingMap | null} bindings
 */
export function validateUISchema(uiSchema, bindings) {
  /** @type {import('./types').SchemaValidationIssue[]} */
  const issues = []

  if (!uiSchema || !Array.isArray(uiSchema.components)) {
    issues.push({
      code: 'RT-UI-000',
      message: 'Missing UI schema components',
      blocking: true,
    })
    return { passed: false, issues }
  }

  const names = new Set()
  for (const comp of uiSchema.components) {
    if (!comp.component_name) {
      issues.push({
        code: 'RT-UI-001',
        message: 'Component missing component_name',
        blocking: true,
      })
      continue
    }
    if (names.has(comp.component_name)) {
      issues.push({
        code: 'RT-UI-002',
        message: `Duplicate component_name '${comp.component_name}'`,
        component: comp.component_name,
        blocking: true,
      })
    }
    names.add(comp.component_name)

    const norm = normalizeComponentType(comp.component_type)
    if (!SUPPORTED_TYPES.has(norm) && !SUPPORTED_TYPES.has(comp.component_type)) {
      issues.push({
        code: 'RT-UI-003',
        message: `Unsupported component_type '${comp.component_type}'`,
        component: comp.component_name,
        blocking: true,
      })
    }

    if (comp.entity_context && bindings) {
      const binding = bindings.entities[comp.entity_context]
      if (!binding) {
        issues.push({
          code: 'RT-UI-004',
          message: `No API/entity binding for '${comp.entity_context}'`,
          component: comp.component_name,
          blocking: true,
        })
      } else if (!binding.list && normalizeComponentType(comp.component_type) === 'table') {
        issues.push({
          code: 'RT-UI-005',
          message: `Table '${comp.component_name}' missing list endpoint`,
          component: comp.component_name,
          blocking: false,
        })
      }
    }
  }

  const layoutBindings = uiSchema.global_layout?.bindings || {}
  for (const [compName, entity] of Object.entries(layoutBindings)) {
    if (!names.has(compName)) {
      issues.push({
        code: 'RT-UI-006',
        message: `Binding references unknown component '${compName}'`,
        component: compName,
        blocking: false,
      })
    }
    if (bindings && entity && !bindings.entities[entity]) {
      issues.push({
        code: 'RT-UI-007',
        message: `Layout binding entity '${entity}' unresolved`,
        component: compName,
        blocking: true,
      })
    }
  }

  const blocking = issues.filter((i) => i.blocking !== false)
  return { passed: blocking.length === 0, issues }
}
