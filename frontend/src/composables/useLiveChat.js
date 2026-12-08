// Live chat without polling: one Socket.IO connection per signed-in student or mentor.
// The backend pushes every change the moment it is saved, so the app only calls the REST API
// when something actually changed:
//   message:new     a message was posted in one of the user's chats (also their own, for other tabs)
//   message:status  tick changes for messages the user sent: 'delivered' (✓✓) or 'read' (blue ✓✓)
//   chat:state      meetings / notes / action items / mentorship status changed in a chat
//   unread          the user's unread message count (Messages badge)
// The app answers each incoming message with `seen` (delivered, or read when the chat is on screen).
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { io } from 'socket.io-client'
import { API_BASE_URL } from '@/api/client'

// The Socket.IO server lives on the backend's origin (http://localhost:5000/api -> http://localhost:5000)
const SOCKET_URL = API_BASE_URL.replace(/\/api\/?$/, '') || undefined

export const unreadCount = ref(0)
export const liveConnected = ref(false)

let socket = null
let myRole = null
const handlers = new Map() // event -> Set of page handlers ('resync' = reconnected, refetch the open chat)

function fire(event, data) {
  let anyTrue = false
  for (const h of handlers.get(event) || []) if (h(data) === true) anyTrue = true
  return anyTrue
}

/** Opens the connection for this token (students and mentors only); closes any previous one. */
export function connectLive(token, role) {
  if (!token || !['student', 'mentor'].includes(role)) return disconnectLive()
  if (socket && socket.auth?.token === token) return
  disconnectLive()
  myRole = role
  let connectedBefore = false
  socket = io(SOCKET_URL, { auth: { token }, transports: ['websocket'] })
  socket.on('connect', () => {
    liveConnected.value = true
    if (connectedBefore) fire('resync') // messages may have been missed while offline
    connectedBefore = true
  })
  socket.on('disconnect', () => { liveConnected.value = false })
  socket.on('unread', (d) => { unreadCount.value = d.unread })
  socket.on('message:new', (d) => {
    const shownAndRead = fire('message:new', d) // a page returns true when the chat is on screen
    if (d.message.from !== myRole) socket.emit('seen', { ids: [d.message.id], read: shownAndRead })
  })
  socket.on('message:status', (d) => fire('message:status', d))
  socket.on('chat:state', (d) => fire('chat:state', d))
}

export function disconnectLive() {
  if (socket) {
    socket.removeAllListeners()
    socket.disconnect()
  }
  socket = null
  myRole = null
  liveConnected.value = false
  unreadCount.value = 0
}

/** Tell the sender these incoming messages were read (e.g. the tab became visible again). */
export function markRead(ids) {
  if (socket && ids.length) socket.emit('seen', { ids, read: true })
}

/** Subscribe a page to a live event for as long as the component is mounted. */
export function useLive(event, handler) {
  onMounted(() => {
    if (!handlers.has(event)) handlers.set(event, new Set())
    handlers.get(event).add(handler)
  })
  onBeforeUnmount(() => handlers.get(event)?.delete(handler))
}

export const pageVisible = () => typeof document === 'undefined' || document.visibilityState === 'visible'

/** Calls fn whenever the tab becomes visible again (while the component is mounted). */
export function useOnVisible(fn) {
  const onChange = () => { if (pageVisible()) fn() }
  onMounted(() => document.addEventListener('visibilitychange', onChange))
  onBeforeUnmount(() => document.removeEventListener('visibilitychange', onChange))
}

/** Append new messages (skipping ones already shown) and apply receipts { id: 'sent'|'delivered'|'read' }. */
export function mergeMessages(list, incoming = [], receipts = {}) {
  const seen = new Set(list.map((m) => m.id))
  for (const m of incoming) if (!seen.has(m.id)) { list.push(m); seen.add(m.id) }
  for (const m of list) {
    const st = receipts[String(m.id)]
    if (st && st !== m.status) m.status = st
  }
  return list
}

export const lastMessageId = (list) => list.reduce((max, m) => (typeof m.id === 'number' && m.id > max ? m.id : max), 0)

/** True when the scroller is (nearly) at the bottom, so new messages may scroll it down. */
export const nearBottom = (el, slack = 80) => !el || el.scrollHeight - el.scrollTop - el.clientHeight < slack
