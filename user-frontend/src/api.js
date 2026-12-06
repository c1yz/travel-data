export const CUSTOMER_SERVICE_URL = import.meta.env.VITE_CUSTOMER_SERVICE_URL || 'http://127.0.0.1:8000'
export const TRAVEL_SERVICE_URL = import.meta.env.VITE_TRAVEL_SERVICE_URL || 'http://127.0.0.1:8010/compat/api/v1'

export const DEMO_USERS = [
  { id: '48', name: '蒋涛妍' },
  { id: '29', name: '陈安言' },
  { id: '31', name: '杨睿欣' },
  { id: '32', name: '郑霖昕' },
  { id: '24', name: '姜晨宸' },
]

async function parseResponse(response) {
  if (response.status === 204) return null
  const body = await response.json().catch(() => ({ detail: response.statusText }))
  if (!response.ok) {
    const detail = typeof body.detail === 'string' ? body.detail : body.detail?.message
    const error = new Error(detail || body.message || response.statusText)
    error.status = response.status
    throw error
  }
  return body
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

export async function login(userId) {
  return parseResponse(await fetch(`${CUSTOMER_SERVICE_URL}/api/v1/auth/dev-token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_id: userId, role: 'user' }),
  }))
}

export async function apiFetch(baseUrl, path, token, options = {}) {
  const headers = { Authorization: `Bearer ${token}`, ...(options.headers || {}) }
  return parseResponse(await fetch(`${baseUrl}${path}`, { ...options, headers }))
}

export const customerApi = {
  history: (token) => apiFetch(CUSTOMER_SERVICE_URL, '/api/v1/chat/history', token),
  send: (token, payload) => apiFetch(CUSTOMER_SERVICE_URL, '/api/v1/chat/messages', token, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...teacherHeaders() },
    body: JSON.stringify(payload),
  }),
}

export const travelApi = {
  me: (token) => apiFetch(TRAVEL_SERVICE_URL, '/me', token),
  orders: (token) => apiFetch(TRAVEL_SERVICE_URL, '/orders', token),
  order: (token, orderId) => apiFetch(TRAVEL_SERVICE_URL, `/orders/${encodeURIComponent(orderId)}`, token),
  cancel: (token, orderId) => apiFetch(TRAVEL_SERVICE_URL, `/orders/${encodeURIComponent(orderId)}/cancel`, token, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ cancelReason: '用户取消' }),
  }),
  refundRecords: (token, orderId) => apiFetch(TRAVEL_SERVICE_URL, `/orders/${encodeURIComponent(orderId)}/refund-records`, token),
}

export function createRealtimeConnection(token, callbacks = {}) {
  let socket
  let stopped = false
  let retryTimer
  let attempts = 0
  let hasConnected = false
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
        const reconnected = hasConnected
        hasConnected = true
        attempts = 0
        callbacks.onState?.('connected')
        callbacks.onConnected?.({ reconnected })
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

export function newId(prefix) {
  return `${prefix}_${Date.now()}_${Math.random().toString(16).slice(2)}`
}
