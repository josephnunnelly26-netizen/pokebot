// Small wrapper around fetch. The X-Requested-With header is our CSRF protection.
export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status }
}

export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch('/api' + path, {
    method,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'pokebot' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  let data = null
  try { data = await res.json() } catch { /* empty */ }
  if (!res.ok) {
    let msg = data?.detail ?? res.statusText
    if (Array.isArray(msg)) msg = msg.map(d => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join('; ')
    if (res.status === 401) window.dispatchEvent(new Event('pb-logout'))
    throw new ApiError(res.status, msg)
  }
  return data
}

export const get = p => api(p)
export const post = (p, body) => api(p, { method: 'POST', body: body ?? {} })
export const put = (p, body) => api(p, { method: 'PUT', body })
export const del = p => api(p, { method: 'DELETE' })
