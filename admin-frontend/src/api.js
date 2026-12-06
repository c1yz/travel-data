export const CUSTOMER_SERVICE_URL = import.meta.env.VITE_CUSTOMER_SERVICE_URL || 'http://127.0.0.1:8000'
export const AI_SERVICE_URL = import.meta.env.VITE_AI_SERVICE_URL || 'http://127.0.0.1:8002'

export const ACCOUNTS = {
  admin_001: { user_id: '9001', role: 'admin', name: '系统管理员' },
  agent_001: { user_id: '9002', role: 'staff', name: '客服小周' },
}

let teacherToken = sessionStorage.getItem('travel_teacher_token') || ''

export function hasTeacherToken() {
  return Boolean(teacherToken)
}

export function clearTeacherToken() {
  teacherToken = ''
  sessionStorage.removeItem('travel_teacher_token')
}

export async function teacherLogin(password) {
  const result = await parseResponse(await fetch(`${CUSTOMER_SERVICE_URL}/api/v1/auth/teacher-token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password }),
  }))
  teacherToken = result.access_token
  sessionStorage.setItem('travel_teacher_token', teacherToken)
  return result
}

function teacherHeaders() {
  return teacherToken ? { 'X-Teacher-Token': teacherToken } : {}
}

async function parseResponse(response) {
  if (response.status === 204) return null
  const body = await response.json().catch(() => ({ detail: response.statusText }))
  if (!response.ok) {
    const error = new Error(typeof body.detail === 'string' ? body.detail : body.detail?.message || body.message || response.statusText)
    error.status = response.status
    throw error
  }
  return body
}

export async function login(account) {
  const profile = ACCOUNTS[account] || ACCOUNTS.admin_001
  return parseResponse(await fetch(`${CUSTOMER_SERVICE_URL}/api/v1/auth/dev-token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_id: profile.user_id, role: profile.role }),
  }))
}

export async function apiFetch(baseUrl, path, token, options = {}) {
  return parseResponse(await fetch(`${baseUrl}${path}`, {
    ...options,
    headers: { Authorization: `Bearer ${token}`, ...(options.headers || {}) },
  }))
}

export const adminApi = {
  handoffs: (token) => apiFetch(CUSTOMER_SERVICE_URL, '/api/v1/handoffs', token),
  messages: (token, id) => apiFetch(CUSTOMER_SERVICE_URL, `/api/v1/handoffs/${id}/messages`, token),
  accept: (token, id) => apiFetch(CUSTOMER_SERVICE_URL, `/api/v1/handoffs/${id}/accept`, token, { method: 'POST', headers: teacherHeaders() }),
  reply: (token, id, text) => apiFetch(CUSTOMER_SERVICE_URL, `/api/v1/handoffs/${id}/messages`, token, {
    method: 'POST', headers: { 'Content-Type': 'application/json', ...teacherHeaders() }, body: JSON.stringify({ text }),
  }),
  resolve: (token, id) => apiFetch(CUSTOMER_SERVICE_URL, `/api/v1/handoffs/${id}/resolve`, token, { method: 'POST', headers: teacherHeaders() }),
  serviceMetrics: (token) => apiFetch(CUSTOMER_SERVICE_URL, '/api/v1/admin/metrics', token),
  aiMetrics: (token) => apiFetch(AI_SERVICE_URL, '/api/v1/admin/metrics', token),
  runs: (token) => apiFetch(AI_SERVICE_URL, '/api/v1/runs', token),
  run: (token, id) => apiFetch(AI_SERVICE_URL, `/api/v1/runs/${id}`, token),
  knowledgeList: (token) => apiFetch(AI_SERVICE_URL, '/api/v1/knowledge', token),
  uploadKnowledge: (token, file) => {
    const formData = new FormData()
    formData.append('file', file)
    return apiFetch(AI_SERVICE_URL, '/api/v1/knowledge/upload', token, { method: 'POST', headers: teacherHeaders(), body: formData })
  },
}

export function createRealtimeConnection(token, callbacks = {}) {
  let socket
  let stopped = false
  let retryTimer
  let attempts = 0
  const websocketUrl = `${CUSTOMER_SERVICE_URL.replace(/^http/, 'ws')}/api/v1/realtime`

  const clearTimers = () => {
    window.clearTimeout(retryTimer)
  }
  const connect = () => {
    if (stopped) return
    callbacks.onState?.(attempts ? 'reconnecting' : 'connecting')
    socket = new WebSocket(websocketUrl)
    socket.addEventListener('open', () => socket.send(JSON.stringify({ type: 'authenticate', token })))
    socket.addEventListener('message', (browserEvent) => {
      const event = JSON.parse(browserEvent.data)
      if (event.event_type === 'connected') {
        attempts = 0
        callbacks.onState?.('connected')
      } else {
        callbacks.onEvent?.(event)
      }
    })
    socket.addEventListener('close', () => {
      clearTimers()
      if (stopped) return callbacks.onState?.('closed')
      callbacks.onState?.('reconnecting')
      retryTimer = window.setTimeout(connect, Math.min(1000 * (2 ** attempts++), 10000))
    })
    socket.addEventListener('error', () => socket?.close())
  }
  connect()
  return { close() { stopped = true; clearTimers(); socket?.close(1000, 'client closed') } }
}
