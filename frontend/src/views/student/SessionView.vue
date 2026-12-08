<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Mentorship session</h1>
        <p>Have a great conversation and track your takeaways.</p>
      </div>
    </div>

    <div v-if="loading" class="layout"><div class="skeleton" style="height: 520px" /><div class="skeleton" style="height: 520px" /></div>

    <div v-else-if="!s" class="card">
      <EmptyState title="No active mentorship yet" text="Messaging opens once a mentor accepts your request.">
        <RouterLink to="/student/mentors" class="btn btn-primary btn-sm">Find mentors</RouterLink>
      </EmptyState>
    </div>

    <div v-else class="layout">
      <div class="stack">
        <!-- All the student's chats (one per mentor); ended ones stay readable -->
        <div v-if="s.conversations.length > 1" class="convo-tabs fade-up" role="tablist" aria-label="Conversations">
          <RouterLink
            v-for="c in s.conversations" :key="c.mentorshipId"
            :to="{ path: '/student/messages', query: { mentorship: c.mentorshipId } }"
            class="convo-tab" :class="{ active: c.mentorshipId === s.id, ended: c.status !== 'active' }"
            role="tab" :aria-selected="c.mentorshipId === s.id"
          >
            <UiAvatar :src="c.avatar" :name="c.mentorName" :size="26" />
            <span class="small bold truncate">{{ c.mentorName }}</span>
            <StatusBadge :status="c.status" />
            <span v-if="c.unread && c.mentorshipId !== s.id" class="unread">{{ c.unread }}</span>
          </RouterLink>
        </div>

        <div class="card mentor-head fade-up">
          <UiAvatar :src="s.mentor.avatar" :name="s.mentor.name" :size="52" :online="s.canMessage" />
          <div class="grow">
            <b>{{ s.mentor.name }}</b>
            <p class="small muted">{{ s.mentor.title }} at {{ s.mentor.company }}</p>
          </div>
          <StatusBadge :status="s.status" />
          <RouterLink :to="`/student/mentors/${s.mentor.id}`" class="btn btn-outline btn-sm">View profile</RouterLink>
        </div>

        <!-- Ended mentorship: chat stays readable, but no messages or meeting requests -->
        <div v-if="!s.canMessage" class="notice ended-note fade-up">
          <Ban />
          <div class="grow">
            <b class="small">Mentorship ended{{ s.endDate ? ` on ${s.endDate}` : '' }}</b>
            <p class="tiny">
              {{ s.endedBy === 'student' ? 'Ended by you' : s.endedBy === 'mentor' ? `Ended by ${firstName}` : 'This mentorship is closed' }}<template v-if="s.endReason">: “{{ s.endReason }}”</template>.
              You can read this conversation, but messaging and meeting requests are closed.
            </p>
          </div>
        </div>

        <div class="card fade-up" style="animation-delay: 0.06s">
          <div class="card-head"><h4>{{ s.session.status === 'booked' ? 'Upcoming session' : 'Latest session' }}</h4></div>
          <p v-if="!s.session.date" class="small muted">No session booked yet. Request a meeting from the chat below.</p>
          <div v-else class="session-row">
            <div class="flex items-center gap-3"><span class="icon-box"><CalendarDays /></span><div><b>{{ s.session.date }}</b><p class="small muted">{{ s.session.time }}</p></div></div>
            <div class="flex items-center gap-3"><span class="icon-box teal"><Video /></span><div class="grow min0"><b>Google Meet</b><p class="small muted truncate">{{ meetText }}</p></div></div>
            <a v-if="isBooked && join.state === 'live'" :href="join.link" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">Join meeting <ExternalLink /></a>
            <button v-else-if="isBooked && join.state !== 'ended'" type="button" class="btn btn-primary btn-sm" disabled :title="meetText">Join meeting</button>
          </div>
        </div>

        <div class="card chat-card fade-up" style="animation-delay: 0.12s">
          <div class="flex items-center justify-between gap-2 wrap">
            <h4>Conversation</h4>
            <button v-if="s.canMessage" type="button" class="btn btn-soft btn-sm" :disabled="!canRequestMeeting" :title="requestBlockedReason" @click="meetOpen = !meetOpen">
              <CalendarPlus /> Request a meeting
            </button>
          </div>

          <!-- Meeting requests to the current mentor -->
          <div v-if="pendingMeeting" class="notice notice-warning meet-banner mt-3">
            <Hourglass />
            <div class="grow"><b class="small">Meeting requested</b><p class="tiny">{{ pendingMeeting.slot }} (IST) · waiting for {{ firstName }} to confirm</p></div>
            <button type="button" class="btn btn-ghost btn-sm" :disabled="meetBusy" @click="withdraw(pendingMeeting.id)">Withdraw</button>
          </div>
          <div v-else-if="meetingScheduled" class="notice meet-banner mt-3">
            <CalendarCheck />
            <p class="tiny grow">{{ requestBlockedReason }}</p>
          </div>
          <div v-else-if="declinedMeeting" class="notice meet-banner mt-3">
            <CalendarX />
            <p class="tiny grow">{{ firstName }} couldn't make {{ declinedMeeting.slot }}. Pick another slot.</p>
          </div>

          <Transition name="fade">
            <form v-if="meetOpen && canRequestMeeting" class="meet-picker mt-3" @submit.prevent="requestMeeting">
              <template v-if="s.slots.length">
                <select v-model="meetSlot" class="select grow" aria-label="Meeting slot">
                  <option v-for="sl in s.slots" :key="sl" :value="sl">{{ sl }} (IST)</option>
                </select>
                <button class="btn btn-primary btn-sm" :disabled="!meetSlot || meetBusy"><span v-if="meetBusy" class="spinner" /><template v-else>Send request</template></button>
              </template>
              <p v-else class="small muted grow">{{ firstName }} has no open slots in the next two weeks. Ask them in the chat.</p>
              <button type="button" class="btn btn-ghost btn-icon btn-sm" aria-label="Close" @click="meetOpen = false"><X /></button>
            </form>
          </Transition>

          <div class="chat">
            <div ref="scroller" class="messages">
              <p v-if="!s.messages.length" class="small muted center">Say hello to {{ s.mentor.name.split(' ')[0] }} 👋</p>
              <TransitionGroup name="msg">
                <div v-for="(msg, i) in s.messages" :key="msg.id || i" class="msg" :class="msg.from">
                  <UiAvatar v-if="msg.from === 'mentor'" :src="s.mentor.avatar" :name="s.mentor.name" :size="30" />
                  <div class="bubble">{{ msg.text }}<span>{{ msg.time }}<MessageTicks v-if="msg.from === 'student'" :status="msg.status" /></span></div>
                </div>
              </TransitionGroup>
            </div>
            <form class="composer" @submit.prevent="send">
              <input
                v-model="text" class="input" :disabled="sending || !s.canMessage"
                :placeholder="s.canMessage ? 'Type a message...' : 'This mentorship has ended. Messaging is closed.'"
              />
              <button class="btn btn-primary btn-icon" :disabled="!text.trim() || sending || !s.canMessage" aria-label="Send"><SendHorizontal /></button>
            </form>
          </div>
        </div>
      </div>

      <aside class="stack">
        <div class="card fade-up" style="animation-delay: 0.08s">
          <div class="card-head"><h4>Recommended resources</h4><RouterLink to="/student/resources" class="link-btn small">View all</RouterLink></div>
          <div class="stack-sm">
            <div v-for="r in recs" :key="r.title" class="res">
              <span class="icon-box" :class="r.cls"><component :is="r.icon" /></span>
              <div><b class="small">{{ r.title }}</b><p class="tiny muted">{{ r.meta }}</p></div>
            </div>
          </div>
        </div>

        <div class="card fade-up" style="animation-delay: 0.14s">
          <div class="card-head"><h4>Post-session action items</h4><span class="small muted">{{ doneCount }}/{{ s.actionItems.length }}</span></div>
          <div class="progress"><span :style="{ width: (s.actionItems.length ? (doneCount / s.actionItems.length) * 100 : 0) + '%' }" /></div>
          <p v-if="!s.actionItems.length" class="small muted mt-3">Your mentor adds action items after each session.</p>
          <div class="stack-sm mt-3">
            <label v-for="a in s.actionItems" :key="a.id" class="todo" :class="{ done: a.done }">
              <input v-model="a.done" type="checkbox" :disabled="!s.canMessage" @change="saveItems" />
              <span>{{ a.text }}</span>
            </label>
          </div>
          <template v-if="s.session.date && s.canMessage">
            <button class="btn btn-block mt-4" :class="s.completed ? 'btn-soft' : 'btn-success'" :disabled="!canComplete || completing" :title="completeHint" @click="complete">
              <span v-if="completing" class="spinner" /><template v-else><CircleCheck /> {{ s.completed ? 'Session completed' : 'Mark session complete' }}</template>
            </button>
            <p v-if="completeHint" class="tiny muted mt-2 center">{{ completeHint }}</p>
          </template>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { useNow, joinStatus } from '@/composables/useMeetingJoin'
import { CalendarDays, Video, ExternalLink, SendHorizontal, FileText, PlayCircle, CircleCheck, CalendarPlus, CalendarX, CalendarCheck, Hourglass, X, Ban } from '@lucide/vue'
import UiAvatar from '@/components/ui/UiAvatar.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import MessageTicks from '@/components/ui/MessageTicks.vue'
import { useLive, useOnVisible, markRead, pageVisible, mergeMessages, lastMessageId, nearBottom } from '@/composables/useLiveChat'
import { studentApi } from '@/api'
import { useToast } from '@/composables/useToast'

const toast = useToast()
const s = ref(null)
const text = ref('')
const loading = ref(true)
const sending = ref(false)
const scroller = ref(null)

const recs = [
  { title: 'A guide to product internships', meta: 'Article · 5 min read', icon: FileText, cls: '' },
  { title: 'Product management roadmap', meta: 'Video · 8 min', icon: PlayCircle, cls: 'teal' }
]
const doneCount = computed(() => s.value.actionItems.filter((a) => a.done).length)

// Joining the booked meeting: opens 10 min before the start, closes at the end
const now = useNow()
const isBooked = computed(() => s.value?.session.status === 'booked')
const join = computed(() => joinStatus(isBooked.value ? s.value.session : null, now.value))
const meetText = computed(() => {
  const j = join.value
  if (!isBooked.value) return s.value?.session.link ? 'Meeting is over' : 'No link for this meeting'
  if (j.state === 'ended') return 'This meeting has ended'
  if (!j.link) return `${j.text}. Link not shared yet`
  if (j.state === 'early') return `${j.text}. You can join from 10 minutes before`
  return j.text
})

// Asking the current mentor for another meeting (instead of a new mentorship request)
const route = useRoute()
const meetOpen = ref(false)
const meetSlot = ref('')
const meetBusy = ref(false)
const firstName = computed(() => s.value?.mentor.name.split(' ')[0] || 'Your mentor')
const pendingMeeting = computed(() => s.value?.meetingRequests.find((m) => m.status === 'requested') || null)
// A booked meeting that has not ended blocks new requests (the clock re-enables the button once it ends).
const meetingScheduled = computed(() => !!s.value?.hasUpcomingMeeting && isBooked.value && join.value.state !== 'ended')
const canRequestMeeting = computed(() => !!s.value?.canMessage && !pendingMeeting.value && !meetingScheduled.value)
const requestBlockedReason = computed(() => {
  if (s.value && !s.value.canMessage) return 'This mentorship has ended. Meeting requests are closed.'
  if (pendingMeeting.value) return 'You already have a meeting request waiting for your mentor.'
  if (meetingScheduled.value) return `You have a meeting scheduled on ${s.value.session.date}, ${s.value.session.time}. You can request another one after it.`
  return ''
})
const declinedMeeting = computed(() => s.value?.meetingRequests.filter((m) => m.status === 'declined').at(-1) || null)

function applyMentorship(res) {
  s.value = res
  if (!res.slots.includes(meetSlot.value)) meetSlot.value = res.slots[0] || ''
  scrollDown()
}

async function requestMeeting() {
  meetBusy.value = true
  try {
    applyMentorship(await studentApi.requestMeeting(meetSlot.value, s.value.id))
    meetOpen.value = false
    toast.success(`Meeting request sent to ${firstName.value}`)
  } catch (e) {
    toast.error(e.message)
    if (e.status === 409) reloadIfEnded()
  } finally {
    meetBusy.value = false
  }
}

async function withdraw(id) {
  meetBusy.value = true
  try {
    applyMentorship(await studentApi.cancelMeeting(id))
    toast.success('Meeting request withdrawn')
  } catch (e) {
    toast.error(e.message)
  } finally {
    meetBusy.value = false
  }
}

// ?mentorship=<id> opens that chat (ended ones too); without it the active chat, else the latest ended one
async function load() {
  loading.value = true
  text.value = ''
  meetOpen.value = false
  unseen.length = 0
  try {
    s.value = await studentApi.getMentorship(route.query.mentorship) // marks it read; the badge count is pushed back
    if (s.value) {
      // arriving from a mentor's profile with a slot picked: open the picker on it
      const wanted = route.query.slot
      meetSlot.value = s.value.slots.includes(wanted) ? wanted : s.value.slots[0] || ''
      meetOpen.value = !!wanted && canRequestMeeting.value
    }
  } catch (e) {
    toast.error(e.message)
  } finally {
    loading.value = false
  }
  scrollDown()
}
onMounted(load)
watch(() => route.query.mentorship, load)

// ---------------- live updates (pushed by the server, nothing is polled)
const unseen = [] // mentor messages that arrived while the tab was hidden
const isOpen = (mentorId) => !!s.value && !loading.value && s.value.mentor.id === mentorId

// A message was posted in one of the student's chats (also their own, from another tab).
// Returns true when it is on screen, which marks it read (blue ticks for the mentor).
useLive('message:new', ({ mentorId, message }) => {
  const incoming = message.from === 'mentor'
  if (!isOpen(mentorId)) {
    const tab = s.value?.conversations?.find((c) => c.mentorId === mentorId)
    if (tab && incoming) tab.unread += 1
    return false
  }
  const stick = nearBottom(scroller.value)
  mergeMessages(s.value.messages, [message])
  if (stick) scrollDown()
  if (incoming && !pageVisible()) unseen.push(message.id)
  return incoming && pageVisible()
})

// Ticks on the student's own messages: delivered (two grey) or read (two blue)
useLive('message:status', ({ mentorId, receipts }) => {
  if (isOpen(mentorId)) mergeMessages(s.value.messages, [], receipts)
})

// Meetings, notes, action items or the mentorship changed (e.g. the mentor booked a meeting)
useLive('chat:state', () => syncChat())
// Reconnected after being offline: catch up once
useLive('resync', () => syncChat())

// Back to the tab: messages that arrived while it was hidden are read now
useOnVisible(() => { if (unseen.length) markRead(unseen.splice(0)) })

// Fetch what changed since the last message shown, plus the chat's state (one request, only when needed)
async function syncChat() {
  const cur = s.value
  if (!cur || loading.value) return
  let res
  try {
    res = await studentApi.getMentorshipUpdates(cur.id, lastMessageId(cur.messages), pageVisible())
  } catch { return } // the next event or reconnect catches up
  if (s.value !== cur || !res) return // another chat was opened meanwhile
  const stick = nearBottom(scroller.value)
  const before = cur.messages.length
  mergeMessages(cur.messages, res.messages, res.receipts)
  // keep ticked-but-unsaved action items as they are; take everything else from the server
  const { actionItems, ...state } = res.state
  Object.assign(cur, state)
  if (!savingItems) cur.actionItems = actionItems
  if (!cur.slots.includes(meetSlot.value)) meetSlot.value = cur.slots[0] || ''
  if (!cur.canMessage) meetOpen.value = false
  if (cur.messages.length > before && stick) scrollDown()
}

// A write was refused because the mentorship ended meanwhile (e.g. the mentor ended it): show it as ended.
async function reloadIfEnded() {
  try {
    const res = await studentApi.getMentorship(s.value.id)
    if (res && !res.canMessage) s.value = res
  } catch { /* keep the current view */ }
}

function scrollDown() {
  nextTick(() => { if (scroller.value) scroller.value.scrollTo({ top: scroller.value.scrollHeight, behavior: 'smooth' }) })
}

async function send() {
  const t = text.value.trim()
  if (!t) return
  sending.value = true
  try {
    const msg = await studentApi.sendMessage(t, s.value.id)
    text.value = ''
    mergeMessages(s.value.messages, [msg]) // the live event may have added it already
    scrollDown()
  } catch (e) {
    toast.error(e.message)
    if (e.status === 409) reloadIfEnded()
  } finally {
    sending.value = false
  }
}

let savingItems = false
async function saveItems() {
  savingItems = true
  try {
    const res = await studentApi.updateMentorship({ mentorshipId: s.value.id, actionItems: s.value.actionItems.map(({ id, done }) => ({ id, done })) })
    s.value.actionItems = res.actionItems
  } catch (e) {
    toast.error(e.message)
  } finally {
    savingItems = false
  }
}
// A session can only be marked complete once its end time has passed (the clock re-enables the button).
const completing = ref(false)
const canComplete = computed(() => !s.value.completed && isBooked.value && join.value.state === 'ended')
const completeHint = computed(() => {
  if (s.value.completed || canComplete.value) return ''
  if (!isBooked.value) return 'Only booked sessions can be marked complete.'
  return `You can mark this session complete after it ends (${s.value.session.date}, ${s.value.session.time}).`
})

async function complete() {
  if (!canComplete.value) return
  completing.value = true
  try {
    const res = await studentApi.updateMentorship({ mentorshipId: s.value.id, completed: true, sessionId: s.value.session.id })
    s.value = { ...res, messages: res.messages || s.value.messages }
    toast.success('Session marked as complete')
  } catch (e) {
    toast.error(e.message)
  } finally {
    completing.value = false
  }
}
</script>

<style scoped>
.layout { display: grid; grid-template-columns: 1fr 340px; gap: 20px; align-items: start; }
.mentor-head { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.min0 { min-width: 0; }
.session-row { display: grid; grid-template-columns: auto 1fr auto; gap: 18px; align-items: center; }
.icon-box.teal { background: var(--info-bg); color: var(--info); }
.chat { display: flex; flex-direction: column; margin-top: 14px; }
.messages { height: 300px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; padding: 4px 4px 12px; }
.msg { display: flex; gap: 8px; align-items: flex-end; max-width: 80%; }
.msg.student { align-self: flex-end; }
.bubble { padding: 10px 14px; border-radius: 16px; font-size: 13.5px; background: var(--surface-2); border-bottom-left-radius: 4px; }
.bubble > span { display: block; font-size: 10.5px; color: var(--muted); margin-top: 4px; }
.student .bubble { background: var(--primary-600); color: #fff; border-radius: 16px 16px 4px 16px; }
.student .bubble > span { color: rgba(255, 255, 255, 0.82); text-align: right; }
.typing { display: flex; gap: 4px; padding: 14px; }
.typing i { width: 7px; height: 7px; border-radius: 50%; background: var(--muted); animation: blink 1.2s infinite; }
.typing i:nth-child(2) { animation-delay: 0.15s; }
.typing i:nth-child(3) { animation-delay: 0.3s; }
@keyframes blink { 0%, 80%, 100% { opacity: 0.3; transform: translateY(0); } 40% { opacity: 1; transform: translateY(-3px); } }
.msg-enter-active { transition: all 0.35s var(--ease); }
.msg-enter-from { opacity: 0; transform: translateY(10px) scale(0.97); }
.meet-banner { display: flex; align-items: center; gap: 10px; }
.ended-note { display: flex; align-items: flex-start; gap: 10px; }
.ended-note > svg { width: 18px; height: 18px; flex-shrink: 0; margin-top: 2px; color: var(--muted); }
.convo-tabs { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 2px; }
.convo-tab {
  display: flex; align-items: center; gap: 8px; flex-shrink: 0; max-width: 260px; padding: 6px 12px 6px 6px;
  border: 1px solid var(--border); border-radius: 999px; background: var(--surface); color: inherit; text-decoration: none;
  transition: all 0.2s var(--ease);
}
.convo-tab:hover { background: var(--surface-2); }
.convo-tab.active { background: var(--primary-50); border-color: var(--primary-100); }
.convo-tab.ended:not(.active) { opacity: 0.75; }
.unread { min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; background: var(--primary); color: #fff; font-size: 10.5px; font-weight: 700; display: grid; place-items: center; }
.meet-picker { display: flex; align-items: center; gap: 8px; padding: 10px; border: 1px solid var(--primary-100); border-radius: 12px; background: var(--primary-50); }
.composer { display: flex; gap: 8px; padding-top: 12px; border-top: 1px solid var(--border); }
.res { display: flex; gap: 12px; align-items: center; padding: 10px; border-radius: 10px; transition: background 0.2s; cursor: pointer; }
.res:hover { background: var(--surface-2); }
.todo { display: flex; align-items: center; gap: 10px; font-size: 13px; cursor: pointer; padding: 6px 0; }
.todo span { transition: color 0.2s; position: relative; }
.todo.done span { color: var(--muted); text-decoration: line-through; }
@media (max-width: 1024px) { .layout { grid-template-columns: 1fr; } }
@media (max-width: 600px) { .session-row { grid-template-columns: 1fr; } .msg { max-width: 92%; } }
</style>
