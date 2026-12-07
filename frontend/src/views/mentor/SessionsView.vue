<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Mentoring sessions</h1>
        <p>Pick a scheduled meeting with a mentee to save notes and assign action items.</p>
      </div>
    </div>

    <div class="layout">
      <form class="card stack" @submit.prevent="save">
        <h3>Session details</h3>
        <div class="grid grid-2">
          <div class="field">
            <label class="label" for="s-mentee">Mentee</label>
            <select id="s-mentee" v-model="menteeId" class="select" :disabled="!mentees.length">
              <option v-if="!mentees.length" :value="null">No active mentees</option>
              <option v-for="m in mentees" :key="m.id" :value="m.id">{{ m.name }}</option>
            </select>
          </div>
          <div class="field">
            <label class="label" for="s-date">Meeting date</label>
            <select id="s-date" v-model="sessionId" class="select" :disabled="!meetings.length">
              <option v-if="!meetings.length" :value="null">No meetings scheduled</option>
              <option v-for="s in meetings" :key="s.id" :value="s.id" :disabled="s.upcoming">{{ meetingLabel(s) }}</option>
            </select>
          </div>
        </div>

        <p v-if="!loading && menteeId && !meetings.length" class="notice small">
          No meetings have been scheduled with {{ menteeName }} yet. A meeting appears here once it is booked.
        </p>
        <p v-else-if="!loading && meetings.length && !selected" class="notice small">
          All meetings with {{ menteeName }} are still upcoming. You can add notes and action items once a meeting has taken place.
        </p>

        <template v-if="selected">
          <div class="field">
            <label class="label" for="s-title">Title</label>
            <input id="s-title" v-model="form.title" class="input" placeholder="e.g. Resume review" />
          </div>
          <div class="field">
            <label class="label" for="s-summary">Session summary</label>
            <textarea id="s-summary" v-model="form.summary" class="textarea" maxlength="500" rows="4" placeholder="What did you discuss?" />
            <span class="tiny muted" style="text-align: right">{{ form.summary.length }}/500</span>
          </div>

          <div v-if="selected.actionItems.length" class="field">
            <span class="label">Assigned action items</span>
            <ul class="assigned">
              <li v-for="a in selected.actionItems" :key="a.id">
                <CheckCircle2 v-if="a.done" class="ok" /><Circle v-else class="todo" />
                <span class="small grow" :class="{ done: a.done }">{{ a.text }}</span>
                <StatusBadge :status="a.status" />
              </li>
            </ul>
          </div>

          <div class="field">
            <span class="label">{{ selected.actionItems.length ? 'Assign more action items' : 'Action items / next steps' }}</span>
            <TransitionGroup tag="div" name="list" class="stack-sm">
              <div v-for="(a, i) in form.items" :key="a.k" class="item">
                <input v-model="a.done" type="checkbox" title="Already done" />
                <input v-model="a.text" class="input sm" placeholder="Action item" />
                <button type="button" class="btn btn-ghost btn-icon btn-sm" aria-label="Remove" @click="form.items.splice(i, 1)"><Trash2 /></button>
              </div>
            </TransitionGroup>
            <button v-if="remaining > 0" type="button" class="link-btn small" @click="addItem"><Plus /> Add action item</button>
            <span v-else class="tiny muted">A session can have at most {{ MAX_ITEMS }} action items.</span>
          </div>

          <div class="flex justify-end">
            <button class="btn btn-primary" :disabled="!form.summary.trim() || saving">
              <span v-if="saving" class="spinner" /><template v-else>{{ selected.summary ? 'Save changes' : 'Save session' }}</template>
            </button>
          </div>
        </template>
      </form>

      <aside class="card">
        <div class="card-head"><h3>Session history</h3><span class="small muted">{{ history.length }}</span></div>
        <div v-if="loading" class="stack-sm"><div v-for="i in 3" :key="i" class="skeleton" style="height: 70px" /></div>
        <p v-else-if="!history.length" class="small muted">No sessions yet.</p>
        <TransitionGroup v-else tag="ol" name="list" class="timeline">
          <li v-for="s in history" :key="s.id" :class="{ active: s.id === sessionId, pick: canPick(s) }" @click="pick(s)">
            <span class="node" />
            <div class="flex items-center justify-between gap-2">
              <b class="small">{{ s.date }}</b>
              <StatusBadge :status="s.upcoming && s.status === 'Booked' ? 'Upcoming' : s.status" />
            </div>
            <p class="tiny muted">{{ s.mentee }} · {{ s.time }}</p>
            <p v-if="s.title" class="small bold mt-1">{{ s.title }}</p>
            <p v-if="s.summary" class="small muted">{{ s.summary }}</p>
            <p v-if="s.actionItems.length" class="tiny muted mt-1">{{ s.actionItems.filter((a) => a.done).length }}/{{ s.actionItems.length }} action items done</p>
          </li>
        </TransitionGroup>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, nextTick, onMounted } from 'vue'
import { Plus, Trash2, CheckCircle2, Circle } from '@lucide/vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { mentorApi } from '@/api'
import { useToast } from '@/composables/useToast'

const MAX_ITEMS = 20

const toast = useToast()
const history = ref([]) // every session of this mentor, newest first
const mentees = ref([]) // active mentees: [{ id: mentorship id, name }]
const loading = ref(true)
const saving = ref(false)
const menteeId = ref(null)
const sessionId = ref(null)
let k = 0
const newItem = () => ({ k: ++k, text: '', done: false })
const form = reactive({ title: '', summary: '', items: [newItem()] })

const menteeName = computed(() => mentees.value.find((m) => m.id === menteeId.value)?.name || 'this mentee')
// Only the meetings actually scheduled with the selected mentee (cancelled ones are left out).
const meetings = computed(() => history.value.filter((s) => s.menteeId === menteeId.value && s.status !== 'Cancelled'))
const selected = computed(() => meetings.value.find((s) => s.id === sessionId.value && !s.upcoming) || null)
const remaining = computed(() => MAX_ITEMS - (selected.value?.actionItems.length || 0) - form.items.length)

function meetingLabel(s) {
  const bits = [`${s.date} · ${s.time}`]
  if (s.upcoming) bits.push('(upcoming)')
  else if (s.actionItems.length) bits.push(`· ${s.actionItems.length} action item${s.actionItems.length > 1 ? 's' : ''}`)
  return bits.join(' ')
}

// Most recent meeting that has already taken place.
const defaultMeeting = () => meetings.value.find((s) => !s.upcoming)?.id ?? null

watch(menteeId, () => { sessionId.value = defaultMeeting() })
watch(sessionId, () => {
  const s = selected.value
  form.title = s?.title || ''
  form.summary = s?.summary || ''
  form.items = [newItem()]
})

onMounted(async () => {
  try {
    const r = await mentorApi.getSessions()
    history.value = r.list
    mentees.value = r.menteeOptions
    menteeId.value = mentees.value[0]?.id ?? null
  } catch (e) {
    toast.error(e.message)
  } finally {
    loading.value = false
  }
})

function addItem() { form.items.push(newItem()) }

const canPick = (s) => !s.upcoming && s.status !== 'Cancelled' && mentees.value.some((m) => m.id === s.menteeId)
function pick(s) {
  if (!canPick(s)) return
  if (menteeId.value !== s.menteeId) {
    menteeId.value = s.menteeId
    // the mentee watcher picks the default meeting first; then select the clicked one
    nextTick(() => { sessionId.value = s.id })
  } else {
    sessionId.value = s.id
  }
}

async function save() {
  if (!selected.value) return
  saving.value = true
  try {
    const s = await mentorApi.updateSession(selected.value.id, {
      title: form.title.trim() || 'Mentoring session',
      summary: form.summary.trim(),
      actionItems: form.items.filter((i) => i.text.trim()).map(({ text, done }) => ({ text: text.trim(), done }))
    })
    const i = history.value.findIndex((h) => h.id === s.id)
    if (i >= 0) history.value.splice(i, 1, s)
    form.title = s.title || ''
    form.summary = s.summary || ''
    form.items = [newItem()]
    toast.success('Session saved')
  } catch (e) {
    toast.error(e.message)
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.layout { display: grid; grid-template-columns: 1fr 360px; gap: 20px; align-items: start; }
.item { display: flex; align-items: center; gap: 10px; }
.input.sm { height: 36px; font-size: 13px; }
.assigned { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.assigned li { display: flex; align-items: center; gap: 10px; padding: 8px 12px; border: 1px solid var(--border); border-radius: 10px; }
.assigned svg { width: 18px; height: 18px; flex-shrink: 0; }
.assigned .ok { color: var(--success); }
.assigned .todo { color: var(--muted); }
.assigned .done { text-decoration: line-through; color: var(--muted); }
.timeline { list-style: none; margin: 0; padding: 0 0 0 22px; position: relative; display: flex; flex-direction: column; gap: 18px; }
.timeline::before { content: ''; position: absolute; left: 5px; top: 6px; bottom: 6px; width: 2px; background: var(--primary-100); }
.timeline li { position: relative; border-radius: 8px; }
.timeline li.pick { cursor: pointer; }
.timeline li.pick:hover, .timeline li.active { background: var(--primary-50, rgba(0, 0, 0, 0.03)); box-shadow: 0 0 0 6px var(--primary-50, rgba(0, 0, 0, 0.03)); }
.node { position: absolute; left: -22px; top: 4px; width: 12px; height: 12px; border-radius: 50%; background: var(--primary); box-shadow: 0 0 0 3px #fff; }
@media (max-width: 1024px) { .layout { grid-template-columns: 1fr; } }
</style>
