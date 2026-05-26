import { DynamicDashboard } from './DynamicDashboard'
import { DynamicForm } from './DynamicForm'
import { DynamicTable } from './DynamicTable'
import {
  RuntimeButton,
  RuntimeCard,
  RuntimeLayout,
  RuntimeNavbar,
  RuntimePage,
  RuntimeSidebar,
} from './primitives'
import { normalizeComponentType } from './schema_validator'

/** @type {Record<string, import('react').ComponentType<any>>} */
export const COMPONENT_REGISTRY = {
  page: RuntimePage,
  layout: RuntimeLayout,
  table: DynamicTable,
  form: DynamicForm,
  card: RuntimeCard,
  navbar: RuntimeNavbar,
  sidebar: RuntimeSidebar,
  button: RuntimeButton,
  dashboard: DynamicDashboard,
}

/**
 * @param {string} type
 */
export function resolveComponent(type) {
  const norm = normalizeComponentType(type)
  return COMPONENT_REGISTRY[norm] || RuntimeCard
}

/**
 * @param {import('./types').UIComponentSpec} spec
 */
export function componentToNode(spec) {
  return {
    type: normalizeComponentType(spec.component_type),
    id: spec.component_name,
    component: spec,
    props: {
      title: spec.title,
      description: spec.description,
      actions: spec.actions || [],
      requiredRoles: spec.required_roles || [],
    },
  }
}
