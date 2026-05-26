import { componentToNode } from './component_registry'
import { normalizeComponentType } from './schema_validator'

/**
 * Build render tree from UISchemaContract (runtime interpretation only).
 * @param {import('./types').UISchemaContract} uiSchema
 */
export function buildRenderTree(uiSchema) {
  const navigation = uiSchema.navigation || []
  const layoutType = uiSchema.global_layout?.type || 'sidebar'
  const contentNodes = uiSchema.components.map((c) => componentToNode(c))

  return {
    type: 'page',
    id: 'root',
    props: { title: uiSchema.app_name },
    children: [
      {
        type: 'layout',
        id: 'shell',
        props: { layoutType },
        children: [
          {
            type: 'navbar',
            id: 'navbar',
            props: { appName: uiSchema.app_name },
          },
          {
            type: 'layout',
            id: 'body',
            props: { layoutType: 'sidebar' },
            children: [
              {
                type: 'sidebar',
                id: 'sidebar',
                props: { items: navigation },
              },
              {
                type: 'page',
                id: 'content',
                props: {},
                children: contentNodes,
              },
            ],
          },
        ],
      },
    ],
  }
}

/**
 * Filter content nodes by active navigation route.
 * @param {import('./types').RuntimeTreeNode} tree
 * @param {string} activeRoute
 * @param {import('./types').UINavigationItem[]} navigation
 */
export function filterTreeByRoute(tree, activeRoute, navigation) {
  const nav = navigation.find((n) => n.route === activeRoute)
  if (!nav?.component) return tree

  const match = (node) => {
    if (node.component?.component_name === nav.component) return true
    if (node.id === nav.component) return true
    return false
  }

  const walk = (node) => {
    if (!node.children) return node
    if (node.id === 'content') {
      const filtered = node.children.filter((c) => match(c))
      return {
        ...node,
        children: filtered.length > 0 ? filtered : node.children.slice(0, 1),
      }
    }
    return { ...node, children: node.children.map(walk) }
  }

  return walk(tree)
}

/**
 * @param {import('./types').RuntimeTreeNode} tree
 * @param {string[]} componentNames
 */
export function subtreeForComponents(tree, componentNames) {
  const set = new Set(componentNames)
  const walk = (node) => {
    if (node.component && set.has(node.component.component_name)) return node
    if (!node.children) return null
    const kids = node.children.map(walk).filter(Boolean)
    if (kids.length === 0) return null
    return { ...node, children: kids }
  }
  return walk(tree)
}

export function mergeComponentTypes(nodes) {
  return nodes.map((n) => ({
    ...n,
    type: normalizeComponentType(n.type),
  }))
}
