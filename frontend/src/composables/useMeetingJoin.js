// When a booked meeting can be joined. The backend sends absolute times with the IST offset
// (startsAt, endsAt, joinFrom = 10 min before the start), so the browser's own time zone does not matter.
import { ref, onMounted, onBeforeUnmount } from 'vue'

// A clock that ticks so Join buttons switch on/off while the page stays open.
export function useNow(intervalMs = 15000) {
  const now = ref(new Date())
  let timer
  onMounted(() => { timer = setInterval(() => { now.value = new Date() }, intervalMs) })
  onBeforeUnmount(() => clearInterval(timer))
  return now
}

// Only http(s) links are ever rendered as a href (never javascript: or similar).
export const safeLink = (url) => (typeof url === 'string' && /^https?:\/\/\S+$/i.test(url.trim()) ? url.trim() : null)

function timeLeft(ms) {
  const min = Math.max(1, Math.ceil(ms / 60000))
  if (min < 60) return `${min} min`
  const h = Math.floor(min / 60)
  if (h < 24) return min % 60 ? `${h} h ${min % 60} min` : `${h} h`
  const d = Math.round(h / 24)
  return `${d} day${d > 1 ? 's' : ''}`
}

/**
 * state:
 *   'none'   – no meeting / no times
 *   'early'  – before the join window (button disabled)
 *   'nolink' – join window is open but there is no (valid) link yet
 *   'live'   – join window is open and the link can be used
 *   'ended'  – the meeting is over
 */
export function joinStatus(meeting, now) {
  if (!meeting?.startsAt || !meeting?.endsAt) return { state: 'none', link: null, text: '' }
  const t = now.getTime()
  const start = Date.parse(meeting.startsAt)
  const end = Date.parse(meeting.endsAt)
  const from = Date.parse(meeting.joinFrom || meeting.startsAt)
  const link = safeLink(meeting.link)
  if (Number.isNaN(start) || Number.isNaN(end)) return { state: 'none', link, text: '' }
  if (t >= end) return { state: 'ended', link, text: 'This meeting has ended' }
  const text = t >= start ? 'In progress now' : `Starts in ${timeLeft(start - t)}`
  if (t < from) return { state: 'early', link, text }
  return { state: link ? 'live' : 'nolink', link, text }
}
