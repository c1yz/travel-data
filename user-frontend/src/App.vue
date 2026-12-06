<script setup>
import DOMPurify from 'dompurify'
import { marked } from 'marked'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { createRealtimeConnection, customerApi, DEMO_USERS, clearTeacherToken, hasTeacherToken, login, newId, teacherLogin, travelApi } from './api'

marked.setOptions({ gfm: true, breaks: true })

const ORDER_STATUS_LABELS = {
  pending_payment: '待支付',
  paid: '已支付',
  in_progress: '进行中',
  finished: '已结束',
  cancelled: '已取消',
}

const ORDER_TYPE_LABELS = {
  hotel_room: '酒店房型',
  scenic_ticket: '景点票种',
  flight_cabin: '航班舱位',
  train_seat: '火车席位',
  bus_seat: '汽车席位',
  transfer_service: '接送服务',
}

const REFUND_STATUS_LABELS = {
  pending: '待处理',
  approved: '审核通过',
  rejected: '审核驳回',
  success: '退款完成',
}

const PRESET_ENTRIES = [
  { key: 'hotel', tag: 'HOTEL', title: '酒店', description: '按城市和入住日期查找酒店与房型', question: '上海明天有哪些酒店？' },
  { key: 'scenic', tag: 'SCENIC', title: '景点', description: '查询景点门票、票种与价格', question: '长沙明天有什么景点？' },
  { key: 'flight', tag: 'FLIGHT', title: '机票', description: '查询两地之间指定日期的航班', question: '明天从北京到上海的机票有哪些？' },
  { key: 'train', tag: 'TRAIN', title: '火车票', description: '查询车次、席别与余票', question: '明天从西安到成都的火车票有哪些？' },
  { key: 'bus', tag: 'BUS', title: '汽车票', description: '查询城际班次与票价', question: '明天从北京到天津的汽车票有哪些？' },
  { key: 'transfer', tag: 'TRANSFER', title: '接送', description: '查询机场/车站接送服务', question: '北京明天有哪些接送服务？' },
]

const session = reactive({ token: localStorage.getItem('customer_token') || '', user: null })
const storedUserId = localStorage.getItem('customer_id')
const selectedUser = ref(DEMO_USERS.some((user) => user.id === storedUserId) ? storedUserId : DEMO_USERS[0].id)
const route = ref(`${location.pathname}${location.search}`)
const loading = ref(false)
const error = ref('')
const notice = ref('')
const orders = ref([])
const order = ref(null)
const refundRecords = ref([])
const messages = ref([])
const historyMessages = ref([])
const expandedConversationIds = ref(new Set())
const conversationId = ref(null)
const conversationMode = ref('AI')
const draft = ref('')
const chatState = ref('closed')
const aiProcessingState = ref('idle')
const aiProcessingMessage = ref('')
const choiceSending = ref(false)
const pendingConsult = ref(null)
const pendingPreset = ref(null)
const teacherMode = ref(sessionStorage.getItem('travel_teacher_mode') === '1' && hasTeacherToken())
const teacherDialogOpen = ref(false)
const teacherPassword = ref('')
const teacherError = ref('')
const teacherInput = ref(null)
const pendingSend = ref(null)
const messageList = ref(null)
let realtime

const path = computed(() => route.value.split('?')[0])
const orderMatch = computed(() => path.value.match(/^\/me\/orders\/([^/]+)(?:\/(cancel))?$/))
const orderId = computed(() => orderMatch.value?.[1] || '')
const operation = computed(() => orderMatch.value?.[2] || '')
const serviceLabel = computed(() => conversationModeLabel(conversationMode.value))
const membershipLabel = computed(() => ({ normal: '普通会员', vip: 'VIP 会员' }[session.user?.statusCode] || '普通会员'))
const canCancel = computed(() => order.value?.statusCode === 'pending_payment')
const historyGroups = computed(() => {
  const groups = new Map()
  for (const message of historyMessages.value) {
    if (!groups.has(message.conversation_id)) {
      groups.set(message.conversation_id, {
        id: message.conversation_id,
        messages: []
      })
    }
    groups.get(message.conversation_id).messages.push(message)
  }
  return [...groups.values()]
    .map((group) => ({
      ...group,
      title: messageText(group.messages[0]),
      preview: messageText(group.messages[group.messages.length - 1])
    }))
    .reverse()
})
const pageTitle = computed(() => {
  if (path.value === '/mall') return '旅行服务'
  if (path.value === '/chat' || path.value === '/') return '智能客服'
  if (path.value === '/history') return '历史会话'
  if (path.value === '/me/orders') return '我的订单'
  if (path.value === '/me') return '我的'
  if (operation.value === 'cancel') return '取消订单'
  return '订单详情'
})

function navigate(to, { keepNotice = false } = {}) {
  if (!keepNotice) notice.value = ''
  history.pushState({}, '', to)
  route.value = `${location.pathname}${location.search}`
}

function requestTeacher(pending = null) {
  pendingSend.value = pending
  teacherPassword.value = ''
  teacherError.value = ''
  teacherDialogOpen.value = true
  nextTick(() => teacherInput.value?.focus())
}

function closeTeacherDialog() {
  teacherDialogOpen.value = false
  pendingSend.value = null
  teacherPassword.value = ''
  teacherError.value = ''
}

function exitTeacherMode() {
  teacherMode.value = false
  sessionStorage.removeItem('travel_teacher_mode')
  clearTeacherToken()
}

async function submitTeacher() {
  teacherError.value = ''
  try {
    await teacherLogin(teacherPassword.value)
  } catch (cause) {
    teacherError.value = cause.status === 403 ? '教师密码不正确' : cause.message
    return
  }
  teacherMode.value = true
  sessionStorage.setItem('travel_teacher_mode', '1')
  teacherDialogOpen.value = false
  teacherPassword.value = ''
  const pending = pendingSend.value
  pendingSend.value = null
  if (pending) sendPayload(pending.type, pending.content)
}

function conversationModeLabel(mode) {
  return {
    AI: 'AI 客服',
    QUEUED: '等待人工',
    HUMAN: '人工服务中',
    CLOSED: '已结束',
  }[mode] || mode
}

function orderStatusLabel(code) {
  return ORDER_STATUS_LABELS[code] || code
}

function orderTypeLabel(code) {
  return ORDER_TYPE_LABELS[code] || code
}

function refundStatusLabel(code) {
  return REFUND_STATUS_LABELS[code] || code
}

function formatDate(value) {
  if (!value) return ''
  return new Date(String(value).replace(' ', 'T')).toLocaleDateString()
}

function formatDateTime(value) {
  if (!value) return ''
  return new Date(String(value).replace(' ', 'T')).toLocaleString()
}

function unwrap(result) {
  if (!result.success) throw new Error(result.message || '请求失败')
  return result.data
}

function unwrapList(result) {
  return unwrap(result).list || []
}

function messageText(message) {
  const content = message.content || {}
  if (content.text) return content.text
  if (Array.isArray(content.blocks)) return content.blocks.map((block) => block.content).join('\n\n')
  if (content.object_type === 'order') return `已发送订单 ${content.object_id}`
  return '暂不支持的消息'
}

function messageHtml(message) {
  return DOMPurify.sanitize(marked.parse(messageText(message)), {
    USE_PROFILES: { html: true }
  })
}

function toggleHistoryGroup(conversationId) {
  const next = new Set(expandedConversationIds.value)
  if (next.has(conversationId)) next.delete(conversationId)
  else next.add(conversationId)
  expandedConversationIds.value = next
}

function appendMessage(message) {
  messages.value.push(message)
  nextTick(() => messageList.value?.scrollTo({ top: messageList.value.scrollHeight, behavior: 'smooth' }))
}

function updateAiProcessing(state = 'idle', message = '') {
  aiProcessingState.value = state
  aiProcessingMessage.value = message
  nextTick(() => messageList.value?.scrollTo({ top: messageList.value.scrollHeight, behavior: 'smooth' }))
}

function handleRealtimeEvent(message) {
  if (!message || !message.content) return

  if (message.conversation_mode) {
    conversationMode.value = message.conversation_mode
  }
  appendMessage(message)
  if (path.value === '/history') {
    loadHistory().catch((cause) => {
      error.value = `历史会话刷新失败：${cause.message}`
    })
  }
  if (message.role === 'AI' && message.content?.kind === 'error') {
    updateAiProcessing('failed', messageText(message))
  } else {
    updateAiProcessing()
  }
}

async function establishSession() {
  error.value = ''
  loading.value = true
  updateAiProcessing()
  try {
    const result = await login(selectedUser.value)
    session.token = result.access_token
    session.user = unwrap(await travelApi.me(session.token))
    localStorage.setItem('customer_token', session.token)
    localStorage.setItem('customer_id', selectedUser.value)
    realtime?.close()
    realtime = createRealtimeConnection(session.token, {
      onState: (state) => { chatState.value = state },
      onEvent: handleRealtimeEvent,
    })
    await loadPage()
  } catch (cause) {
    error.value = cause.message
  } finally {
    loading.value = false
  }
}

async function loadHistory() {
  if (!session.token) return
  const data = await customerApi.history(session.token)
  conversationId.value = data.conversation_id
  conversationMode.value = data.conversation_mode
  historyMessages.value = data.messages
  messages.value = data.messages.filter((message) => message.conversation_id === conversationId.value)
  if (!expandedConversationIds.value.size && conversationId.value) {
    expandedConversationIds.value = new Set([conversationId.value])
  }
  await nextTick()
  messageList.value?.scrollTo({ top: messageList.value.scrollHeight })
}

async function loadChat() {
  const [historyResult, orderResult] = await Promise.allSettled([
    loadHistory(),
    travelApi.orders(session.token),
  ])

  const failures = []
  if (historyResult.status === 'rejected') {
    failures.push(`聊天记录加载失败：${historyResult.reason?.message || '未知错误'}`)
  }

  if (orderResult.status === 'fulfilled') {
    try {
      orders.value = unwrapList(orderResult.value)
    } catch (cause) {
      failures.push(`订单加载失败：${cause.message}`)
    }
  } else {
    failures.push(`订单加载失败：${orderResult.reason?.message || '未知错误'}`)
  }

  if (failures.length) error.value = failures.join('；')
}

async function loadOrder() {
  const [orderResult, refundResult] = await Promise.all([
    travelApi.order(session.token, orderId.value),
    travelApi.refundRecords(session.token, orderId.value),
  ])
  order.value = unwrap(orderResult)
  refundRecords.value = unwrapList(refundResult)
}

async function loadPage() {
  if (!session.token) return
  error.value = ''
  loading.value = true
  try {
    if (path.value === '/mall') {
      order.value = null
    }
    else if (path.value === '/' || path.value === '/chat') {
      await loadChat()
      if (pendingPreset.value) {
        const question = pendingPreset.value
        pendingPreset.value = null
        await sendPayload('text', { text: question })
      }
      if (pendingConsult.value) {
        const { objectType, objectId } = pendingConsult.value
        pendingConsult.value = null
        await sendPayload('object', { object_type: objectType, object_id: objectId })
      }
    }
    else if (path.value === '/history') await loadHistory()
    else if (path.value === '/me' || path.value === '/me/orders') orders.value = unwrapList(await travelApi.orders(session.token))
    else if (orderId.value) await loadOrder()
    else navigate('/mall')
  } catch (cause) {
    error.value = cause.message
  } finally {
    loading.value = false
  }
}

async function sendPayload(type, content) {
  if (!teacherMode.value) {
    requestTeacher({ type, content })
    return
  }
  if (conversationMode.value === 'AI') {
    updateAiProcessing('active', 'AI 正在处理你的问题')
  } else {
    updateAiProcessing()
  }
  const optimistic = {
    message_id: newId('msg'),
    role: 'USER',
    type,
    content,
    delivery_status: 'sending',
  }
  appendMessage(optimistic)
  try {
    await customerApi.send(session.token, {
      message_id: optimistic.message_id,
      type,
      content,
    })
    const current = messages.value.find((item) => item.message_id === optimistic.message_id)
    if (current?.delivery_status === 'sending') current.delivery_status = 'sent'
  } catch (cause) {
    const current = messages.value.find((item) => item.message_id === optimistic.message_id)
    if (current?.delivery_status === 'sending') current.delivery_status = 'failed'
    if (cause.status === 403) {
      clearTeacherToken()
      teacherMode.value = false
      sessionStorage.removeItem('travel_teacher_mode')
      updateAiProcessing()
      requestTeacher({ type, content })
      return
    }
    updateAiProcessing()
    error.value = cause.message
  }
}

async function sendMessage() {
  const text = draft.value.trim()
  if (!text || loading.value) return
  draft.value = ''
  await sendPayload('text', { text })
}

function consultObject(objectType, objectId) {
  pendingConsult.value = { objectType, objectId }
  navigate('/chat')
}

function consultPreset(question) {
  pendingPreset.value = question
  navigate('/chat')
}

async function submitCancel() {
  if (!confirm(`确认取消订单 ${order.value?.orderNo || orderId.value}？此操作会立即生效。`)) return
  await runWrite(async () => unwrap(await travelApi.cancel(session.token, orderId.value)), '订单已取消', `/me/orders/${orderId.value}`)
}

async function runWrite(action, successMessage, target) {
  loading.value = true
  error.value = ''
  try {
    await action()
    notice.value = successMessage
    navigate(target, { keepNotice: true })
  } catch (cause) {
    error.value = cause.message
  } finally {
    loading.value = false
  }
}

function actionHref(message) {
  return message.content?.page_action?.href
}

function messageChoices(message) {
  const choices = message.content?.choices
  if (!Array.isArray(choices)) return []
  return choices.filter((choice) => (
    choice?.object_type === 'order'
    && typeof choice?.object_id === 'string'
    && typeof choice?.label === 'string'
  ))
}

async function selectChoice(choice) {
  if (choiceSending.value) return
  choiceSending.value = true
  try {
    const content = {
      object_type: choice.object_type,
      object_id: choice.object_id,
    }
    if (typeof choice.query_text === 'string') {
      content.query_text = choice.query_text
    }
    await sendPayload('object', content)
  } finally {
    choiceSending.value = false
  }
}

onMounted(async () => {
  window.addEventListener('popstate', () => { route.value = `${location.pathname}${location.search}` })
  await establishSession()
})
onBeforeUnmount(() => realtime?.close())
watch(route, loadPage)
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <button class="brand" @click="navigate('/mall')"><span>途遇</span> 旅行</button>
      <nav aria-label="主导航">
        <button :class="{ active: path === '/mall' }" :aria-current="path === '/mall' ? 'page' : undefined" @click="navigate('/mall')">服务</button>
        <button :class="{ active: path === '/chat' || path === '/' }" :aria-current="path === '/chat' || path === '/' ? 'page' : undefined" @click="navigate('/chat')">客服</button>
        <button :class="{ active: path === '/history' }" :aria-current="path === '/history' ? 'page' : undefined" @click="navigate('/history')">历史</button>
        <button :class="{ active: path.startsWith('/me') }" :aria-current="path.startsWith('/me') ? 'page' : undefined" @click="navigate('/me')">我的</button>
      </nav>
      <div class="account">
        <button type="button" :class="['mode-badge', { teacher: teacherMode }]" @click="teacherMode ? exitTeacherMode() : requestTeacher()">
          {{ teacherMode ? '教师模式' : '展示模式' }}
        </button>
        <select v-model="selectedUser" aria-label="切换体验账号" @change="establishSession">
          <option v-for="user in DEMO_USERS" :key="user.id" :value="user.id">{{ user.name }}</option>
        </select>
      </div>
    </header>

    <main :class="['page', { 'chat-page': path === '/chat' || path === '/' }]">
      <div v-if="error" class="alert error" role="alert">{{ error }} <button aria-label="关闭错误提示" @click="error = ''">×</button></div>
      <div v-if="notice" class="alert success" role="status">{{ notice }} <button aria-label="关闭成功提示" @click="notice = ''">×</button></div>

      <template v-if="path === '/mall'">
        <section class="mall-hero">
          <div>
            <p class="eyebrow">TRAVEL SERVICE</p>
            <h1>选一类服务，直接问</h1>
            <p>酒店、景点、机票、火车票、汽车票、接送都支持在线咨询；告诉我城市和日期，我会查询库存与价格。</p>
          </div>
          <span>{{ PRESET_ENTRIES.length }} 类服务</span>
        </section>
        <section class="mall-grid" aria-label="旅行服务入口">
          <article v-for="entry in PRESET_ENTRIES" :key="entry.key" class="mall-card">
            <div class="mall-card-body">
              <p>{{ entry.tag }}</p>
              <h2>{{ entry.title }}</h2>
              <p class="entry-desc">{{ entry.description }}</p>
              <div class="mall-card-footer">
                <button @click="consultPreset(entry.question)">咨询{{ entry.title }} <span>→</span></button>
              </div>
            </div>
          </article>
        </section>
      </template>

      <template v-else-if="path === '/chat' || path === '/'">
        <section class="chat-layout">
          <div class="chat-workspace">
            <section class="chat-intro">
              <div><p class="eyebrow">AI CUSTOMER SERVICE</p><h1>有问题，直接问</h1><p>我会查询订单和规则，说明结果，并带你到正确的业务页面。</p></div>
              <div class="chat-status">
                <span :class="['service-mode', conversationMode.toLowerCase()]">{{ serviceLabel }}</span>
                <span :class="['connection', chatState]">{{ chatState === 'connected' ? '在线' : '连接中' }}</span>
              </div>
            </section>
            <section ref="messageList" class="messages" aria-label="对话消息" aria-live="polite">
              <div v-if="!messages.length" class="empty-chat">
                <strong>可以试试</strong>
                <button @click="draft = '我有哪些订单？'; sendMessage()">我有哪些订单？</button>
                <button @click="draft = '我想取消订单'; sendMessage()">我想取消订单</button>
                <button @click="draft = '你们平台的退款规则是什么？'; sendMessage()">你们平台的退款规则是什么？</button>
                <button @click="draft = '上海明天有哪些酒店？'; sendMessage()">上海明天有哪些酒店？</button>
              </div>
              <article v-for="(message, index) in messages" :key="index" :class="['message', message.role.toLowerCase()]">
                <span class="avatar">{{ message.role === 'USER' ? '我' : message.role === 'HUMAN' ? '人' : 'AI' }}</span>
                <div class="bubble">
                  <div v-if="message.role === 'USER'" class="message-text">{{ messageText(message) }}</div>
                  <div v-else class="message-text markdown-body" v-html="messageHtml(message)"></div>
                  <small v-if="message.delivery_status === 'sending'" class="delivery-state">发送中</small>
                  <small v-else-if="message.delivery_status === 'failed'" class="delivery-state failed">发送失败</small>
                  <div v-if="messageChoices(message).length" class="choice-list" aria-label="请选择咨询对象">
                    <button
                      v-for="choice in messageChoices(message)"
                      :key="`${choice.object_type}:${choice.object_id}`"
                      :disabled="choiceSending"
                      @click="selectChoice(choice)"
                    >
                      <span><strong>{{ choice.label }}</strong><small>{{ choice.description }}</small></span>
                      <b>→</b>
                    </button>
                  </div>
                  <button v-if="actionHref(message)" class="action-card" @click="navigate(actionHref(message))">
                    <span><strong>{{ message.content.page_action.label }}</strong><small>{{ message.content.page_action.description }}</small></span><b>→</b>
                  </button>
                </div>
              </article>
              <article
                v-if="aiProcessingMessage"
                :class="['message', 'ai-processing', aiProcessingState]"
                role="status"
                aria-live="polite"
              >
                <span class="avatar">AI</span>
                <div class="bubble processing-bubble">
                  <span v-if="aiProcessingState === 'active'" class="processing-dots" aria-hidden="true">
                    <i></i><i></i><i></i>
                  </span>
                  <span v-else class="processing-failed-mark" aria-hidden="true">!</span>
                  <span>{{ aiProcessingMessage }}</span>
                </div>
              </article>
            </section>
            <form class="composer" @submit.prevent="sendMessage">
              <textarea v-model="draft" rows="2" aria-label="输入客服问题" :placeholder="teacherMode ? '描述你的问题；业务操作会在对应页面确认' : '展示模式：发送前需要教师密码'" @keydown.enter.exact.prevent="sendMessage" />
              <button :disabled="!draft.trim()">发送</button>
            </form>
          </div>
          <aside class="chat-rail" aria-label="行程信息">
            <section class="rail-card">
              <p class="eyebrow">TRAVELER</p>
              <h2>{{ session.user?.nickname || '旅行者' }}</h2>
              <p class="rail-meta">{{ membershipLabel }} · {{ selectedUser }}</p>
            </section>
            <section class="rail-card">
              <div class="rail-title"><h2>最近订单</h2><span>{{ orders.length }}</span></div>
              <button v-for="item in orders" :key="item.orderId" class="rail-order" @click="navigate(`/me/orders/${item.orderId}`)">
                <span><strong>{{ item.orderNo }}</strong><small>{{ orderTypeLabel(item.orderTypeCode) }}</small></span>
                <b>{{ orderStatusLabel(item.statusCode) }}</b>
              </button>
              <p v-if="!orders.length" class="muted">暂无订单</p>
            </section>
            <button class="rail-link" @click="navigate('/me')">查看全部订单 →</button>
          </aside>
        </section>
      </template>

      <template v-else-if="path === '/history'">
        <section class="history-hero">
          <div>
            <p class="eyebrow">CONVERSATION ARCHIVE</p>
            <h1>历史会话</h1>
            <p>按照会话开始时间整理，展开即可回看当时的完整咨询记录。</p>
          </div>
          <span>{{ historyGroups.length }} 次会话</span>
        </section>

        <section class="history-list" aria-label="历史会话列表">
          <article
            v-for="(group, index) in historyGroups"
            :key="group.id"
            :class="['history-group', { expanded: expandedConversationIds.has(group.id) }]"
          >
            <button
              class="history-group-head"
              :aria-expanded="expandedConversationIds.has(group.id)"
              @click="toggleHistoryGroup(group.id)"
            >
              <span class="history-index">{{ String(index + 1).padStart(2, '0') }}</span>
              <span class="history-summary">
                <span>
                  <strong>{{ group.title }}</strong>
                  <b v-if="group.id === conversationId">当前会话</b>
                </span>
                <small>{{ group.preview }}</small>
              </span>
              <span class="history-count">{{ group.messages.length }} 条 <b>⌄</b></span>
            </button>

            <div v-if="expandedConversationIds.has(group.id)" class="history-transcript">
              <article
                v-for="(message, msgIndex) in group.messages"
                :key="msgIndex"
                :class="['history-message', message.role.toLowerCase()]"
              >
                <span>{{ message.role === 'USER' ? '我' : message.role === 'HUMAN' ? '人工客服' : 'AI 客服' }}</span>
                <div>
                  <p>{{ messageText(message) }}</p>
                </div>
              </article>
            </div>
          </article>

          <div v-if="!historyGroups.length" class="empty-state">
            <h2>还没有历史会话</h2>
            <p>完成第一次咨询后，会话记录会显示在这里。</p>
          </div>
        </section>
      </template>

      <template v-else-if="path === '/me' || path === '/me/orders'">
        <section class="profile-card">
          <div class="profile-avatar">{{ session.user?.nickname?.slice(0, 1) || '我' }}</div>
          <div><p class="eyebrow">MEMBER CENTER</p><h1>{{ session.user?.nickname || '我的' }}</h1><p>{{ membershipLabel }} · {{ selectedUser }}</p></div>
        </section>
        <header class="section-header"><div><h2>我的订单</h2><p>查看订单详情，并在具体订单内处理取消。</p></div><span>{{ orders.length }} 笔</span></header>
        <section class="card-list">
          <article v-for="item in orders" :key="item.orderId" class="order-card">
            <div class="order-meta"><span>{{ item.orderNo }}</span><b :class="['status-pill', item.statusCode]">{{ orderStatusLabel(item.statusCode) }}</b></div>
            <h3>{{ orderTypeLabel(item.orderTypeCode) }}</h3>
            <div class="order-footer"><span>{{ formatDate(item.createdAt) }}</span><strong>¥{{ Number(item.payableAmount).toFixed(2) }}</strong></div>
            <div class="order-actions">
              <button class="order-detail" @click="navigate(`/me/orders/${item.orderId}`)">订单详情</button>
              <button class="consult-order" @click="consultObject('order', String(item.orderId))">咨询订单 <span>→</span></button>
            </div>
          </article>
          <div v-if="!orders.length" class="empty-state"><h2>暂无订单</h2><p>当前账号还没有订单记录。</p></div>
        </section>
      </template>

      <template v-else-if="order">
        <header class="page-header"><div><button class="back" @click="navigate(operation ? `/me/orders/${order.orderId}` : '/me')">← 返回</button><p class="eyebrow">{{ order.orderNo }}</p><h1>{{ pageTitle }}</h1></div><span :class="['status-pill', order.statusCode]">{{ orderStatusLabel(order.statusCode) }}</span></header>

        <section v-if="!operation" class="detail-grid">
          <article class="panel wide"><h2>订单明细</h2><div v-for="item in order.items" :key="item.orderItemId" class="line-item"><span><strong>{{ item.productName }}</strong><small>{{ orderTypeLabel(item.productTypeCode) }} · {{ item.travelerName || '未填写出行人' }} · {{ formatDateTime(item.travelTime) }}</small></span><b>¥{{ Number(item.saleAmount).toFixed(2) }}</b></div><div class="total"><span>实付款</span><strong>¥{{ Number(order.payableAmount).toFixed(2) }}</strong></div><div v-if="Number(order.refundedAmount) > 0" class="total"><span>已退款</span><strong>¥{{ Number(order.refundedAmount).toFixed(2) }}</strong></div></article>
          <article class="panel wide"><h2>退款记录</h2><div v-for="record in refundRecords" :key="record.refundId" class="refund-row"><span :class="['status-pill', record.statusCode]">{{ refundStatusLabel(record.statusCode) }}</span><div><strong>¥{{ Number(record.amount).toFixed(2) }}</strong><p>{{ record.refundNo }}</p><small>{{ formatDateTime(record.processedAt || record.createdAt) }}</small></div></div><p v-if="!refundRecords.length" class="muted">该订单暂无退款记录。</p></article>
          <article class="panel actions wide"><h2>订单操作</h2><button v-if="canCancel" class="danger-outline" @click="navigate(`/me/orders/${order.orderId}/cancel`)">取消订单</button><span v-else class="muted">当前没有其他可用操作</span></article>
        </section>

        <section v-else class="operation-layout">
          <article class="panel order-summary"><span>{{ orderStatusLabel(order.statusCode) }}</span><h2>{{ orderTypeLabel(order.orderTypeCode) }}</h2><p>订单 {{ order.orderNo }} · ¥{{ Number(order.payableAmount).toFixed(2) }}</p></article>
          <article class="panel operation-panel"><h2>确认取消</h2><p>{{ canCancel ? '提交前已重新读取订单状态。取消成功后不可恢复。' : '订单当前状态不能取消。' }}</p><button class="danger" :disabled="loading || !canCancel" @click="submitCancel">确认取消订单</button></article>
        </section>
      </template>
    </main>

    <div v-if="teacherDialogOpen" class="mode-modal" @click.self="closeTeacherDialog">
      <form class="mode-card" @submit.prevent="submitTeacher">
        <p class="eyebrow">TEACHER MODE</p>
        <h2>进入教师模式</h2>
        <p class="mode-desc">展示模式下只能浏览界面。输入教师密码后，才能发起对话。</p>
        <input ref="teacherInput" v-model="teacherPassword" type="password" placeholder="教师密码" autocomplete="off" />
        <p v-if="teacherError" class="mode-error">{{ teacherError }}</p>
        <div class="mode-actions">
          <button type="button" class="mode-cancel" @click="closeTeacherDialog">取消</button>
          <button type="submit" class="mode-submit">进入教师模式</button>
        </div>
      </form>
    </div>
  </div>
</template>
