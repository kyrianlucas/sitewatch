// All calls to the backend go through here.

const TIMEOUT_MS = 8000

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status // 0 means we got no answer at all
  }
}

// Called when the backend says the login is no longer valid
let onLoggedOut = () => {}
export function setLoggedOutHandler(handler) {
  onLoggedOut = handler
}
// For the live feed, which finds out about logouts by itself
export function reportLoggedOut() {
  onLoggedOut()
}

function errorMessage(body) {
  if (typeof body?.detail === 'string') return body.detail
  // FastAPI sends a list when a form field is invalid
  if (Array.isArray(body?.detail)) {
    return body.detail
      .map((problem) => `${problem.loc.at(-1).replaceAll('_', ' ')}: ${problem.msg}`)
      .join('. ')
  }
  return 'Something went wrong. Please try again.'
}

export async function api(path, { method = 'GET', body } = {}) {
  let response
  let data = null
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(TIMEOUT_MS),
    })
  } catch {
    throw new ApiError('Cannot reach the server', 0)
  }
  try {
    if (response.status !== 204) data = await response.json()
  } catch {
    throw new ApiError('The server sent an unexpected answer', response.ok ? 0 : response.status)
  }

  if (!response.ok) {
    if (response.status === 401 && path !== '/auth/login') onLoggedOut()
    throw new ApiError(errorMessage(data), response.status)
  }
  return data
}
