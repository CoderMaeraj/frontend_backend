// All API calls used by the app, with the backend endpoint of each one.
import { http } from './client'
import resCareer from '@/assets/img/res-career.jpg'
import resResume from '@/assets/img/res-resume.jpg'
import resHigher from '@/assets/img/res-higher.jpg'
import resStartup from '@/assets/img/res-startup.jpg'

const fail = (msg) => { throw new Error(msg) }

// The backend names a resource's image; the files are bundled with the frontend.
const THUMBS = { career: resCareer, resume: resResume, higher: resHigher, startup: resStartup }


/* ---------------- Auth (backend/routes/auth.py) ---------------- */
export const authApi = {
  // POST /auth/login  { email, password, remember } -> { token, user }
  login: (data) => http({ url: '/auth/login', method: 'POST', data }),

  // POST /auth/register  { name, email, password, role: 'student' | 'mentor' } -> { token, user }
  register: (data) => http({ url: '/auth/register', method: 'POST', data }),

  // GET /auth/me -> { user }
  me: () => http({ url: '/auth/me' })
}


/* ---------------- Account & form options, students and mentors (backend/routes/account.py) ---------------- */
export const accountApi = {
  // GET /options -> { careerGoals: [{ name, description }], skills: [name], academicLevels: [name] }
  getOptions: () => http({ url: '/options' }),

  // PATCH /account  { name?, email? } -> { user }
  update: (data) => http({ url: '/account', method: 'PATCH', data }),

  // PUT /account/password  { currentPassword, newPassword } -> { message }
  changePassword: (currentPassword, newPassword) =>
    http({ url: '/account/password', method: 'PUT', data: { currentPassword, newPassword } })
}


/* ---------------- Shared (backend/routes/public.py) ---------------- */
export const commonApi = {
  // GET /resources?category=
  getResources: async (params = {}) =>
    (await http({ url: '/resources', params })).map((r) => ({ ...r, thumb: THUMBS[r.thumb] })),

  // GET /public/stats -> { mentors, areas, sessions, feedback }
  getPublicStats: () => http({ url: '/public/stats' }),

  // GET /public/mentors (featured mentors on landing page)
  getFeaturedMentors: () => http({ url: '/public/mentors' })
}


/* ---------------- Student (backend/routes/student.py) ---------------- */
export const studentApi = {
  // GET /student/profile
  getProfile: () => http({ url: '/student/profile' }),

  // PUT /student/profile  { academicLevel, programme, dualDegree, bio, careerGoal, linkedin, skills }
  //   -> updated profile incl. { profileCompletion, profileComplete }
  updateProfile: (data) => http({ url: '/student/profile', method: 'PUT', data }),

  // GET /mentors?q=&domain=&availability=&sort=&goal=   (approved mentors only)
  getMentors: (params = {}) => http({ url: '/mentors', params }),

  // GET /mentors/:id
  getMentor: (id) => http({ url: `/mentors/${id}` }),

  // GET /student/requests
  getRequests: () => http({ url: '/student/requests' }),

  // POST /student/requests  { mentorId, goal, message, slot }
  sendRequest: (data) => http({ url: '/student/requests', method: 'POST', data }),

  // PATCH /student/requests/:id/cancel
  cancelRequest: (id) => http({ url: `/student/requests/${id}/cancel`, method: 'PATCH' }),

  // GET /student/mentorship -> active mentorship (mentor, session, chat, action items) or null
  getMentorship: () => http({ url: '/student/mentorship' }),

  // POST /student/mentorship/messages  { text }
  sendMessage: (text) => http({ url: '/student/mentorship/messages', method: 'POST', data: { text } }),

  // PATCH /student/mentorship  { actionItems: [{ id, done }] } | { completed: true }
  updateMentorship: (data) => http({ url: '/student/mentorship', method: 'PATCH', data })
}


/* ---------------- Mentor (backend/routes/mentor.py) ---------------- */
export const mentorApi = {
  // GET /mentor/dashboard   (approved mentors)
  getDashboard: () => http({ url: '/mentor/dashboard' }),

  // GET /mentor/profile
  getProfile: () => http({ url: '/mentor/profile' }),

  // PUT /mentor/profile  { name, workRole, company, workJoiningYear, bio, linkedin, skills, mentoringArea,
  //                       careerPath: [{ title, organization, startYear, endYear }] }
  //   -> updated profile incl. { profileCompletion, profileComplete, approvalStatus }
  updateProfile: (data) => http({ url: '/mentor/profile', method: 'PUT', data }),

  // GET /mentor/availability
  getAvailability: () => http({ url: '/mentor/availability' }),

  // PUT /mentor/availability  { available, maxMentees, timezone, schedule }
  updateAvailability: (data) => http({ url: '/mentor/availability', method: 'PUT', data }),

  // GET /mentor/requests
  getRequests: () => http({ url: '/mentor/requests' }),

  // GET /mentor/students/:id  (profile of a student who sent a request / is a mentee)
  getStudentProfile: (id) => http({ url: `/mentor/students/${id}` }),

  // PATCH /mentor/requests/:id  { status: 'accepted' | 'declined', reason }
  respond: (id, status, reason = '') => http({ url: `/mentor/requests/${id}`, method: 'PATCH', data: { status, reason } }),

  // GET /mentor/mentees -> { list, capacity }
  getMentees: () => http({ url: '/mentor/mentees' }),

  // GET /mentor/conversations -> [{ mentee, lastMessage, unread }]
  getConversations: () => http({ url: '/mentor/conversations' }),

  // GET /mentor/conversations/:menteeId -> { mentee, messages }
  getConversation: (menteeId) => http({ url: `/mentor/conversations/${menteeId}` }),

  // POST /mentor/conversations/:menteeId/messages  { text }
  sendMessage: (menteeId, text) => http({ url: `/mentor/conversations/${menteeId}/messages`, method: 'POST', data: { text } }),

  // GET /mentor/sessions -> { list, mentees, menteeOptions: [{ id, name }] }
  getSessions: () => http({ url: '/mentor/sessions' }),

  // POST /mentor/sessions  { menteeId, date, title, summary, actionItems: [{ text, done }] }
  recordSession: (data) => http({ url: '/mentor/sessions', method: 'POST', data })
}


/* ---------------- Admin (backend/routes/admin.py) ---------------- */
export const adminApi = {
  // GET /admin/mentor-applications?status=   (all applications when status is empty)
  getApplications: (status) => http({ url: '/admin/mentor-applications', params: { status } }),

  // The backend has no single-application endpoint: the list carries the full details.
  getApplication: async (id) =>
    (await http({ url: '/admin/mentor-applications' })).find((a) => String(a.id) === String(id)) || fail('Application not found'),

  // PATCH /admin/mentor-applications/:id  { status: 'approved' | 'rejected' }
  decideApplication: (id, status) => http({ url: `/admin/mentor-applications/${id}`, method: 'PATCH', data: { status } }),

  // GET /admin/mentors-list   (approved mentors with their current load)
  getAllMentors: () => http({ url: '/admin/mentors-list' }),

  // GET /admin/mentees   (all students with mentorship status)
  getAllMentees: () => http({ url: '/admin/mentees' }),

  // GET /admin/students/:id
  getStudentProfile: (id) => http({ url: `/admin/students/${id}` }),

  // PATCH /admin/users/:id/status  { role: 'mentor' | 'student', accountStatus: 'active' | 'suspended' }
  //   :id is the mentor id / student id from the two lists above
  setAccountStatus: (id, role, accountStatus) =>
    http({ url: `/admin/users/${id}/status`, method: 'PATCH', data: { role, accountStatus } }),

  // GET /admin/overview -> { stats, deltas, requestStatus, trend, directory, insight }
  getOverview: () => http({ url: '/admin/overview' }),

  // GET /admin/participation
  getParticipation: () => http({ url: '/admin/participation' }),

  // GET /admin/concerns
  getConcerns: () => http({ url: '/admin/concerns' }),

  // PATCH /admin/concerns/:id  { status, notes }
  updateConcern: (id, data) => http({ url: `/admin/concerns/${id}`, method: 'PATCH', data })
}
