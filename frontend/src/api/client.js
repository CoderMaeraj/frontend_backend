const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000/api'

// Uploaded files (e.g. profile photos) are stored as paths like 'uploads/avatars/x.png' that the API serves.
export const mediaUrl = (src) => (src && src.startsWith('uploads/') ? `${BASE_URL}/${src}` : src)

export const storage = {
  get(key) { try { return localStorage.getItem(key) } catch { return null } },
  set(key, value) { try { localStorage.setItem(key, value) } catch { /* ignore */ } },
  remove(key) { try { localStorage.removeItem(key) } catch { /* ignore */ } }
}

export async function http({ url, method = 'GET', params, data }) {
  const query = params
    ? '?' + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null)).toString()
    : ''
  const token = storage.get('mc_token')
  const isForm = data instanceof FormData // multipart upload: the browser sets the Content-Type
  let res
  try {
    res = await fetch(BASE_URL + url + query, {
      method,
      headers: {
        ...(isForm ? {} : { 'Content-Type': 'application/json' }),
        ...(token ? { Authorization: `Bearer ${token}` } : {})
      },
      body: isForm ? data : data ? JSON.stringify(data) : undefined
    })
  } catch {
    throw new Error('Cannot reach the server. Please make sure the backend is running.')
  }
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    const err = new Error(body.message || `Request failed (${res.status})`)
    err.status = res.status
    throw err
  }
  return body
}

