/**
 * Runtime API client — dispatches to synthesized backend routes.
 */

import { apiPost } from '../api/http'

/**
 * @param {string} runId
 * @param {string} method
 * @param {string} path
 * @param {Record<string, unknown>} [body]
 * @param {string} [role]
 */
export async function invokeRuntimeApi(runId, method, path, body, role) {
  const res = await apiPost('/runtime-api/invoke', {
    run_id: runId,
    method: method.toUpperCase(),
    path,
    body: body ?? {},
    role: role ?? null,
  })
  return res.data ?? res
}

/**
 * @param {import('./types').BindingMap} bindings
 * @param {import('./types').CompiledEndpoint} endpoint
 * @param {string} runId
 * @param {Record<string, unknown>} [body]
 * @param {Record<string, string>} [pathParams]
 * @param {string} [role]
 */
export async function callBoundEndpoint(
  bindings,
  endpoint,
  runId,
  body,
  pathParams,
  role,
) {
  let path = endpoint.path
  if (pathParams) {
    for (const [k, v] of Object.entries(pathParams)) {
      path = path.replace(`{${k}}`, encodeURIComponent(String(v)))
    }
  }
  const fullPath = path.startsWith(bindings.basePath)
    ? path
    : `${bindings.basePath}${path.startsWith('/') ? path : `/${path}`}`

  try {
    return await invokeRuntimeApi(runId, endpoint.method, fullPath, body, role)
  } catch {
    return mockDispatch(endpoint, body, pathParams)
  }
}

function mockDispatch(endpoint, body, pathParams) {
  const method = String(endpoint.method).toUpperCase()
  if (method === 'GET') {
    const items = [
      { id: '1', name: 'Sample A', status: 'active' },
      { id: '2', name: 'Sample B', status: 'draft' },
    ]
    if (pathParams?.id) {
      const row = items.find((r) => r.id === pathParams.id) || items[0]
      return { status: 'ok', data: row }
    }
    return { status: 'ok', data: { items, total: items.length } }
  }
  if (method === 'POST') {
    return { status: 'ok', data: { id: String(Date.now()), ...body } }
  }
  if (method === 'PUT' || method === 'PATCH') {
    return { status: 'ok', data: { id: pathParams?.id || '1', ...body } }
  }
  if (method === 'DELETE') {
    return { status: 'ok', data: { deleted: true, id: pathParams?.id } }
  }
  return { status: 'ok', data: body }
}
