// Thin wrapper over the FastAPI endpoints. Every call returns parsed JSON and
// throws with the server's message so the UI can show a real error.
const BASE = ''

async function request(path, options = {}) {
  const response = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!response.ok) {
    const detail = await response.text()
    throw new Error(`${response.status} ${detail}`)
  }
  return response.json()
}

export const api = {
  map: () => request('/api/map'),
  triage: (payload) => request('/api/sim/triage', { method: 'POST', body: JSON.stringify(payload) }),
  init: (payload = {}) => request('/api/sim/init', { method: 'POST', body: JSON.stringify(payload) }),
  step: () => request('/api/sim/step', { method: 'POST' }),
  roadEvent: (payload) => request('/api/sim/event/road', { method: 'POST', body: JSON.stringify(payload) }),
  hospitalEvent: (payload) => request('/api/sim/event/hospital', { method: 'POST', body: JSON.stringify(payload) }),
  scenario: (id, routerType = 'aco') =>
    request(`/api/sim/scenario/${id}?router_type=${encodeURIComponent(routerType)}`, { method: 'POST' }),
  state: () => request('/api/sim/state'),
  scenarios: () => request('/api/scenarios'),
  benchmarks: () => request('/api/benchmarks'),
}
