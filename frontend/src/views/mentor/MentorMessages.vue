<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Messages</h1>
        <p>Stay in touch with your mentees between sessions.</p>
      </div>
    </div>

    <div v-if="!convos" class="layout"><div class="skeleton" style="height: 520px" /><div class="skeleton" style="height: 520px" /></div>

    <EmptyState v-else-if="!convos.length" title="No conversations yet" text="Accept a mentee request to start chatting.">
      <RouterLink to="/mentor/requests" class="btn btn-primary btn-sm">View requests</RouterLink>
    </EmptyState>

    <div v-else class="layout">
      <!-- Conversation list -->
      <aside class="card list fade-up" :class="{ 'hide-sm': activeId }">
        <div class="input-icon"><Search /><input v-model="q" class="input" placeholder="Search mentees..." /></div>
        <div class="stack-sm mt-3">
          <RouterLink
            v-for="c in filtered"
            :key="c.mentee.id"
            :to="`/mentor/messages/${c.mentee.id}`"
            class="convo"
            :class="{ active: String(c.mentee.id) === activeId, ended: !c.mentee.canMessage }"
          >
            <UiAvatar :src="c.mentee.avatar" :name="c.mentee.name" :size="42" :online="c.mentee.canMessage" />
            <div class="grow min0">
              <div class="flex justify-between gap-2">
                <b class="small truncate">{{ c.mentee.name }}</b>
                <span class="tiny muted nowrap">{{ c.lastMessage?.time }}</span>
              </div>
              <p v-if="!c.mentee.canMessage" class="tiny muted truncate"><span class="badge badge-gray mini">Ended</span> {{ c.mentee.endDate }}</p>
              <p v-else-if="c.mentee.meetingRequests?.length" class="tiny meet-flag"><CalendarClock /> Meeting request</p>
              <p v-else-if="['live', 'nolink'].includes(joinStatus(c.mentee.nextMeeting, now).state)" class="tiny meet-flag live"><Video /> Meeting live now</p>
              <p v-else class="tiny muted truncate">
                <template v-if="c.lastMessage"><MessageTicks v-if="c.lastMessage.from === 'mentor'" class="preview-ticks" :status="c.lastMessage.status" />{{ c.lastMessage.text }}</template>
                <template v-else>No messages yet</template>
              </p>
            </div>
            <span v-if="c.unread && String(c.mentee.id) !== activeId" class="unread" :aria-label="`${c.unread} unread`">{{ c.unread }}</span>
          </RouterLink>
          <p v-if="!filtered.length" class="small muted center">No mentees match "{{ q }}"</p>
        </div>
      </aside>

      <!-- Chat pane -->
      <div v-if="!chat" class="skeleton" style="height: 520px" />
      <div v-else class="stack fade-up" :class="{ 'hide-sm': !activeId }">
        <div class="card mentee-head">
          <RouterLink to="/mentor/messages" class="btn btn-ghost btn-icon btn-sm back" aria-label="Back to conversations"><ArrowLeft /></RouterLink>
          <UiAvatar :src="chat.mentee.avatar" :name="chat.mentee.name" :size="52" :online="chat.mentee.canMessage" />
          <div class="grow min0">
            <b>{{ chat.mentee.name }}</b>
            <p class="small muted truncate">{{ [chat.mentee.course, chat.mentee.institute].filter(Boolean).join(' · ') }}</p>
          </div>
          <StatusBadge :status="chat.mentee.status" />
          <RouterLink to="/mentor/sessions" class="btn btn-outline btn-sm"><CalendarDays /> Sessions</RouterLink>
        </div>

        <!-- Ended mentorship: chat stays readable, but no messages or meetings -->
        <div v-if="!chat.mentee.canMessage" class="notice ended-note">
          <Ban />
          <div class="grow">
            <b class="small">Mentorship ended{{ chat.mentee.endDate ? ` on ${chat.mentee.endDate}` : '' }}</b>
            <p class="tiny">
              {{ chat.mentee.endedBy === 'mentor' ? 'Ended by you' : chat.mentee.endedBy === 'student' ? `Ended by ${firstName}` : 'This mentorship is closed' }}<template v-if="chat.mentee.endReason">: “{{ chat.mentee.endReason }}”</template>.
              You can read this conversation, but messaging and meeting booking are closed.
            </p>
          </div>
        </div>

        <!-- Meeting requests sent by the mentee from their chat -->
        <div v-for="mr in chat.mentee.meetingRequests" :key="mr.id" class="card meet-req">
          <div class="flex items-center gap-3 wrap">
            <span class="icon-box"><CalendarClock /></span>
            <div class="grow">
              <b class="small">{{ chat.mentee.name.split(' ')[0] }} requested a meeting</b>
              <p class="small muted">{{ mr.date }} · {{ mr.time }}</p>
            </div>
          </div>
          <div class="meet-actions mt-3">
            <input v-model="meetLink[mr.id]" class="input sm grow" placeholder="Google Meet link (optional)" />
            <button type="button" class="btn btn-success btn-sm" :disabled="meetBusy" @click="answer(mr, 'accepted')"><Check /> Accept</button>
            <button type="button" class="btn btn-danger-outline btn-sm" :disabled="meetBusy" @click="answer(mr, 'declined')">Decline</button>
          </div>
        </div>

        <!-- Next booked meeting: join it and manage its link -->
        <div v-if="next" class="card next-meet" :class="{ live: ['live', 'nolink'].includes(join.state) }">
          <div class="flex items-center gap-3 wrap">
            <span class="icon-box"><Video /></span>
            <div class="grow min0">
              <div class="flex items-center gap-2 wrap">
                <b class="small">{{ join.state === 'ended' ? 'Last meeting' : 'Next meeting' }}</b>
                <span v-if="['live', 'nolink'].includes(join.state)" class="badge badge-success">Live now</span>
              </div>
              <p class="small muted">{{ next.date }} · {{ next.time }}</p>
            </div>
            <a v-if="join.state === 'live'" :href="join.link" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">Join meeting <ExternalLink /></a>
            <button v-else-if="join.state !== 'ended'" type="button" class="btn btn-primary btn-sm" disabled :title="joinHint">Join meeting</button>
          </div>

          <p class="tiny muted mt-2">{{ joinHint }}</p>

          <template v-if="join.state !== 'ended'">
            <div v-if="editingLink || !next.link" class="meet-actions mt-3">
              <input v-model.trim="linkDraft" class="input sm grow" type="url" placeholder="https://meet.google.com/..." @keydown.enter.prevent="saveLink" />
              <button type="button" class="btn btn-outline btn-sm" :disabled="linkBusy || !linkDraft || linkDraft === next.link" @click="saveLink">
                <span v-if="linkBusy" class="spinner" /><template v-else>{{ next.link ? 'Save link' : 'Add link' }}</template>
              </button>
              <button v-if="editingLink" type="button" class="btn btn-ghost btn-sm" :disabled="linkBusy" @click="editingLink = false">Cancel</button>
            </div>
            <div v-else class="link-row mt-3">
              <Link2 /><span class="tiny truncate grow">{{ next.link }}</span>
              <button type="button" class="link-btn tiny" :disabled="linkBusy" @click="startEdit">Edit</button>
              <button type="button" class="link-btn tiny danger" :disabled="linkBusy" @click="removeLink">Remove</button>
            </div>
          </template>
          <RouterLink v-else to="/mentor/sessions" class="link-btn small mt-2">Add notes and action items in Sessions</RouterLink>
        </div>

        <div class="card facts">
          <div><span class="lbl"><CalendarDays /> Next session</span><p>{{ chat.mentee.nextSession || 'Not scheduled' }}</p></div>
          <div><span class="lbl"><Target /> Career goal</span><p>{{ chat.mentee.goal || '—' }}</p></div>
          <div>
            <span class="lbl"><TrendingUp /> Goal progress</span>
            <div class="flex items-center gap-2 mt-1"><div class="progress grow"><span :style="{ width: chat.mentee.progress + '%' }" /></div><b class="small">{{ chat.mentee.progress }}%</b></div>
          </div>
        </div>

        <div class="card chat-card">
          <h4>Conversation</h4>
          <div class="chat">
            <div ref="scroller" class="messages">
              <p v-if="!chat.messages.length" class="small muted center empty">Say hello to {{ chat.mentee.name.split(' ')[0] }} 👋</p>
              <TransitionGroup name="msg">
                <div v-for="(msg, i) in chat.messages" :key="msg.id || i" class="msg" :class="msg.from">
                  <UiAvatar v-if="msg.from === 'student'" :src="chat.mentee.avatar" :name="chat.mentee.name" :size="30" />
                  <div class="bubble">{{ msg.text }}<span>{{ msg.time }}<MessageTicks v-if="msg.from === 'mentor'" :status="msg.status" /></span></div>
                </div>
              </TransitionGroup>
            </div>
            <form class="composer" @submit.prevent="send">
              <input
                v-model="text" class="input" :disabled="sending || !chat.mentee.canMessage"
                :placeholder="chat.mentee.canMessage ? `Message ${firstName}...` : 'This mentorship has ended. Messaging is closed.'"
              />
              <button class="btn btn-primary btn-icon" :disabled="!text.trim() || sending || !chat.mentee.canMessage" aria-label="Send"><SendHorizontal /></button>
            </form>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Search, ArrowLeft, CalendarDays, Target, TrendingUp, SendHorizontal, CalendarClock, Check, Video, ExternalLink, Link2, Ban } from '@lucide/vue'
import { useNow, joinStatus, safeLink } from '@/composables/useMeetingJoin'
import UiAvatar from '@/components/ui/UiAvatar.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import MessageTicks from '@/components/ui/MessageTicks.vue'
import { useLive, useOnVisible, markRead, pageVisible, mergeMessages, lastMessageId, nearBottom } from '@/composables/useLiveChat'
import { mentorApi } from '@/api'
import { useToast } from '@/composables/useToast'

const route = useRoute()
const router = useRouter()
const toast = useToast()

const convos = ref(null)
const chat = ref(null)
const q = ref('')
const text = ref('')
const sending = ref(false)
const scroller = ref(null)

const activeId = computed(() => route.params.id || '')
const firstName = computed(() => chat.value?.mentee.name.split(' ')[0] || '')
const filtered = computed(() => {
  const s = q.value.trim().toLowerCase()
  return (convos.value || []).filter((c) => !s || c.mentee.name.toLowerCase().includes(s))
})

onMounted(async () => {
  try {
    convos.value = await mentorApi.getConversations()
  } catch (e) {
    convos.value = []
    return toast.error(e.message)
  }
  // on desktop, open the first conversation when none is selected
  if (!activeId.value && convos.value.length && window.matchMedia('(min-width: 1025px)').matches) {
    router.replace(`/mentor/messages/${convos.value[0].mentee.id}`)
  } else if (activeId.value) loadChat(activeId.value)
})

watch(activeId, (id) => { if (id) loadChat(id) })

async function loadChat(id) {
  chat.value = null
  text.value = ''
  unseen.length = 0
  try {
    chat.value = await mentorApi.getConversation(id) // marks it read; the badge count is pushed back
    scrollDown(false)
    const c = convos.value?.find((x) => String(x.mentee.id) === String(id))
    if (c) c.unread = 0
  } catch (e) {
    toast.error(e.message)
    router.replace('/mentor/messages')
  }
}

// ---------------- live updates (pushed by the server, nothing is polled)
const convOf = (studentId) => convos.value?.find((x) => x.mentee.studentId === studentId)
const isOpen = (studentId) => chat.value?.mentee.studentId === studentId
const unseen = [] // student messages that arrived in the open chat while the tab was hidden

// A message was posted in one of the chats (also the mentor's own, from another tab).
// Returns true when it is on screen, which marks it read (blue ticks for the student).
useLive('message:new', ({ studentId, message }) => {
  const conv = convOf(studentId)
  if (!conv) { reloadList(); return false } // a chat this page does not list yet
  conv.lastMessage = message
  const incoming = message.from === 'student'
  if (!isOpen(studentId)) {
    if (incoming) conv.unread += 1
    return false
  }
  const stick = nearBottom(scroller.value)
  mergeMessages(chat.value.messages, [message])
  if (stick) scrollDown()
  if (incoming && !pageVisible()) unseen.push(message.id)
  return incoming && pageVisible()
})

// Ticks on the mentor's own messages: delivered (two grey) or read (two blue)
useLive('message:status', ({ studentId, receipts }) => {
  if (isOpen(studentId)) mergeMessages(chat.value.messages, [], receipts)
  const last = convOf(studentId)?.lastMessage
  if (last && receipts[String(last.id)]) last.status = receipts[String(last.id)]
})

// Meetings, notes or the mentorship changed (e.g. a new meeting request, or the student ended it)
useLive('chat:state', ({ studentId }) => {
  if (isOpen(studentId)) syncChat()
  else reloadList()
})

// Reconnected after being offline: catch up once
useLive('resync', () => { reloadList(); syncChat() })

// Back to the tab: messages that arrived while it was hidden are read now
useOnVisible(() => {
  if (!unseen.length) return
  markRead(unseen.splice(0))
  const conv = chat.value && convOf(chat.value.mentee.studentId)
  if (conv) conv.unread = 0
})

// Fetch what changed in the open chat since the last message shown (one request, only when needed)
async function syncChat() {
  const c = chat.value
  if (!c) return
  try {
    const res = await mentorApi.getConversationUpdates(c.mentee.id, lastMessageId(c.messages), pageVisible())
    if (chat.value !== c) return // another chat was opened meanwhile
    const stick = nearBottom(scroller.value)
    const before = c.messages.length
    mergeMessages(c.messages, res.messages, res.receipts)
    c.mentee = res.mentee
    const conv = convOf(c.mentee.studentId)
    if (conv) { conv.mentee = res.mentee; conv.lastMessage = c.messages.at(-1) || conv.lastMessage; if (pageVisible()) conv.unread = 0 }
    if (c.messages.length > before && stick) scrollDown()
  } catch { /* the next event or reconnect catches up */ }
}

// The conversation list: previews, unread counts, new mentees and ended mentorships
async function reloadList() {
  try {
    const list = await mentorApi.getConversations()
    if (pageVisible()) list.forEach((x) => { if (String(x.mentee.id) === activeId.value) x.unread = 0 })
    convos.value = list
  } catch { /* keep the current list */ }
}

function scrollDown(smooth = true) {
  nextTick(() => { if (scroller.value) scroller.value.scrollTo({ top: scroller.value.scrollHeight, behavior: smooth ? 'smooth' : 'auto' }) })
}

// Next booked meeting: Join opens 10 min before the start and closes at the end (clock ticks while open)
const now = useNow()
const next = computed(() => chat.value?.mentee.nextMeeting || null)
const join = computed(() => joinStatus(next.value, now.value))
const joinHint = computed(() => {
  const first = chat.value?.mentee.name.split(' ')[0] || 'your mentee'
  switch (join.value.state) {
    case 'early': return `${join.value.text}. You can join from 10 minutes before the start.` + (join.value.link ? '' : ` Add a link so you and ${first} can join.`)
    case 'nolink': return `${join.value.text}. Add a meeting link so you and ${first} can join.`
    case 'live': return `${join.value.text}.`
    case 'ended': return 'This meeting has ended.'
    default: return ''
  }
})
const editingLink = ref(false)
const linkDraft = ref('')
const linkBusy = ref(false)
watch(() => next.value?.id, () => { editingLink.value = false; linkDraft.value = next.value?.link || '' })

function startEdit() { linkDraft.value = next.value.link || ''; editingLink.value = true }

function applyConversation(res) {
  chat.value = res
  const c = convos.value?.find((x) => String(x.mentee.id) === String(res.mentee.id))
  if (c) { c.mentee = res.mentee; c.lastMessage = res.messages.at(-1) || c.lastMessage }
  scrollDown()
}

async function updateLink(link, okMsg) {
  linkBusy.value = true
  try {
    applyConversation(await mentorApi.setMeetingLink(next.value.id, link))
    editingLink.value = false
    linkDraft.value = next.value?.link || ''
    toast.success(okMsg)
  } catch (e) {
    toast.error(e.message)
    if (e.status === 409 || e.status === 404) loadChat(activeId.value) // meeting ended or changed meanwhile
  } finally {
    linkBusy.value = false
  }
}
function saveLink() {
  if (!linkDraft.value) return
  if (!safeLink(linkDraft.value)) return toast.error('Enter a valid link starting with https://')
  updateLink(linkDraft.value, 'Meeting link saved and shared in the chat')
}
function removeLink() { updateLink(null, 'Meeting link removed') }

// Answering a mentee's meeting request (accept books it; both answers are posted in the chat)
const meetLink = ref({})
const meetBusy = ref(false)
async function answer(mr, status) {
  meetBusy.value = true
  try {
    const link = (meetLink.value[mr.id] || '').trim()
    const res = await mentorApi.respondMeeting(mr.id, status, status === 'accepted' && link ? { link } : {})
    applyConversation(res)
    toast.success(status === 'accepted' ? 'Meeting booked' : 'Meeting request declined')
  } catch (e) {
    toast.error(e.message)
    if (e.status === 409) refreshAfterEnd(chat.value.mentee.id)
  } finally {
    meetBusy.value = false
  }
}

function updatePreview(id, msg) {
  const c = convos.value?.find((x) => String(x.mentee.id) === String(id))
  if (c) c.lastMessage = msg
}

async function send() {
  const t = text.value.trim()
  if (!t || !chat.value) return
  const id = chat.value.mentee.id
  sending.value = true
  try {
    const msg = await mentorApi.sendMessage(id, t)
    text.value = ''
    mergeMessages(chat.value.messages, [msg]) // the live event may have added it already
    updatePreview(id, msg)
    scrollDown()
  } catch (e) {
    toast.error(e.message)
    if (e.status === 409) refreshAfterEnd(id) // ended meanwhile (e.g. by the student)
  } finally {
    sending.value = false
  }
}

// The mentorship was ended elsewhere: reload this chat and the list so both show it as ended.
async function refreshAfterEnd(id) {
  try {
    convos.value = await mentorApi.getConversations()
    if (String(activeId.value) === String(id)) chat.value = await mentorApi.getConversation(id)
  } catch { /* keep the current view */ }
}
</script>

<style scoped>
.layout { display: grid; grid-template-columns: 320px 1fr; gap: 20px; align-items: start; }
.list { position: sticky; top: 88px; }
.convo { display: flex; gap: 12px; align-items: center; padding: 10px; border-radius: 10px; color: inherit; text-decoration: none; border: 1px solid transparent; transition: all 0.2s var(--ease); }
.convo:hover { background: var(--surface-2); }
.convo.active { background: var(--primary-50); border-color: var(--primary-100); }
.convo.ended:not(.active) { opacity: 0.75; }
.preview-ticks { margin: 0 3px 0 0; vertical-align: -3px; }
.preview-ticks:not(.read) { color: var(--muted); }
.unread { min-width: 20px; height: 20px; padding: 0 6px; border-radius: 10px; background: var(--primary); color: #fff; font-size: 11px; font-weight: 700; display: grid; place-items: center; flex-shrink: 0; }
.badge.mini { font-size: 10px; padding: 1px 6px; vertical-align: 1px; }
.ended-note { display: flex; align-items: flex-start; gap: 10px; }
.ended-note > svg { width: 18px; height: 18px; flex-shrink: 0; margin-top: 2px; color: var(--muted); }
.min0 { min-width: 0; }
.nowrap { white-space: nowrap; }
.center { text-align: center; }
.mentee-head { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.back { display: none; }
.meet-req { border-color: var(--primary-100); background: #fdfaf4; }
.meet-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.input.sm { height: 34px; font-size: 13px; min-width: 200px; }
.meet-flag { display: flex; align-items: center; gap: 4px; color: var(--primary-text); font-weight: 650; }
.meet-flag svg { width: 12px; height: 12px; }
.meet-flag.live { color: var(--success); }
.next-meet.live { border-color: var(--success); box-shadow: 0 0 0 3px rgba(46, 125, 50, 0.08); }
.link-row { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border: 1px solid var(--border); border-radius: 10px; min-width: 0; }
.link-row svg { width: 14px; height: 14px; color: var(--muted); flex-shrink: 0; }
.link-btn.danger { color: var(--danger); }
.facts { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }
.lbl { display: flex; align-items: center; gap: 6px; font-size: 11.5px; font-weight: 650; color: var(--muted); }
.lbl svg { width: 13px; height: 13px; color: var(--primary); }
.facts p { font-size: 12.5px; margin-top: 4px; color: var(--text-2); }
.chat { display: flex; flex-direction: column; margin-top: 14px; }
.messages { height: 360px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; padding: 4px 4px 12px; }
.empty { margin: auto 0; }
.msg { display: flex; gap: 8px; align-items: flex-end; max-width: 80%; }
.msg.mentor { align-self: flex-end; }
.bubble { padding: 10px 14px; border-radius: 16px; font-size: 13.5px; background: var(--surface-2); border-bottom-left-radius: 4px; }
.bubble > span { display: block; font-size: 10.5px; color: var(--muted); margin-top: 4px; }
.mentor .bubble { background: var(--primary-600); color: #fff; border-radius: 16px 16px 4px 16px; }
.mentor .bubble > span { color: rgba(255, 255, 255, 0.82); text-align: right; }
.typing { display: flex; gap: 4px; padding: 14px; }
.typing i { width: 7px; height: 7px; border-radius: 50%; background: var(--muted); animation: blink 1.2s infinite; }
.typing i:nth-child(2) { animation-delay: 0.15s; }
.typing i:nth-child(3) { animation-delay: 0.3s; }
@keyframes blink { 0%, 80%, 100% { opacity: 0.3; transform: translateY(0); } 40% { opacity: 1; transform: translateY(-3px); } }
.msg-enter-active { transition: all 0.35s var(--ease); }
.msg-enter-from { opacity: 0; transform: translateY(10px) scale(0.97); }
.composer { display: flex; gap: 8px; padding-top: 12px; border-top: 1px solid var(--border); }
@media (max-width: 1024px) {
  .layout { grid-template-columns: 1fr; }
  .list { position: static; }
  .hide-sm { display: none; }
  .back { display: inline-flex; }
}
@media (max-width: 600px) { .facts { grid-template-columns: 1fr; } .msg { max-width: 92%; } }
</style>
