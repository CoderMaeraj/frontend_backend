# MentorConnect API — Student, Mentor, Admin and Public

All endpoints are under `/api`, take and return JSON, and need `Authorization: Bearer <token>`
from `/api/auth/login` or `/api/auth/register` (see the README for the auth API).
The current user is always taken from the token; ids in URLs/bodies only select resources,
which are then checked for ownership (someone else's resource answers **404**).

**Common responses**

| Status | When |
|--------|------|
| 400 | Invalid / missing fields, wrong types, body is not a JSON object |
| 401 | Missing, invalid or expired token; suspended account |
| 403 | Wrong role · profile below the completion threshold (`"Please complete your profile first"`) · mentor not approved |
| 404 | Unknown id, or a resource that belongs to someone else |
| 409 | Invalid state change (already decided, duplicate pending request, capacity full, …) |

Errors are `{ "message": "..." }`. Passwords, hashes and tokens are never returned.

**Access rules**

- *Profile gate*: until `profileCompletion` ≥ `PROFILE_COMPLETION_THRESHOLD` (80%) only the profile endpoints work.
- *Approval gate* (mentor): new mentors are `pending`. Pending and rejected mentors can use profile and
  availability only; all other mentor endpoints return 403. Only approved mentors appear to students or can receive requests.
- Mentor approval state is `approved` + `reviewed_at`: `approved=true` → approved; `false` with `reviewed_at` → rejected; otherwise pending.
  It is exposed as `approvalStatus` in `/auth/*` user payloads and the mentor profile.
- Times are shown in IST. Dates such as `sentOn` are display strings (`"28 Oct 2026"`); ISO fields (`sentAt`) are also returned.

---

## Shared student/mentor APIs  (role: `student` or `mentor`, no profile gate)

| API | Method & endpoint | Request | Response | DB operations | Frontend |
|---|---|---|---|---|---|
| Form options | `GET /options` | — | `{ careerGoals[{ name, description }], skills[], academicLevels[] }` | read `career_goals`, `skills` | StudentProfile, MentorProfile, FindMentors, SendRequest |
| Update account | `PATCH /account` | `{ name? ≤120 }` (the email cannot be changed: sending a different `email` is a 400) | `{ user }` (same shape as `/auth/me`) | update `users.name` | SettingsView |
| Change password | `PUT /account/password` | `{ currentPassword, newPassword ≥6 }` | `{ message }` (403 if the current password is wrong) | update `users.password` (hashed) | SettingsView |
| Upload photo | `POST /account/photo` (**any role**, incl. admin) | multipart `photo` — PNG/JPG/GIF/WebP (checked by content), ≤2 MB | `{ user }` with `avatar: "uploads/avatars/<file>"` | file in `UPLOAD_FOLDER/avatars`, update `users.user_photo` (old file deleted) | SettingsView |
| Remove photo | `DELETE /account/photo` (**any role**) | — | `{ user }` with `avatar: null` | delete file, clear `users.user_photo` | SettingsView |
| Serve photo | `GET /uploads/avatars/:file` (public) | — | the image | — | UiAvatar, MentorCard, MentorDetail (`mediaUrl()`) |

## Student APIs  (role: `student`)

| API | Method & endpoint | Gate | Request | Response | DB operations | Frontend |
|---|---|---|---|---|---|---|
| Get profile | `GET /student/profile` | — | — | `{ id, studentId, name, email, avatar, academicLevel, programme, dualDegree, bio, careerGoal, linkedin, skills[], profileCompletion, profileComplete }` | read `student`, `student_skills`, `career_goals` | StudentProfile, StudentHome |
| Update profile | `PUT /student/profile` | — | any of `{ academicLevel (Foundation/Diploma/BSc/BS), programme ≤150, dualDegree ≤150, bio ≤300, careerGoal (goal name), linkedin (linkedin.com URL or ""), skills[] ≤5 known names }`; only sent keys change | same as Get profile | update `student`; replace `student_skills` | StudentProfile |
| Browse / search mentors | `GET /mentors?q=&goal=&domain=&availability=available&sort=match\|experience` | profile | — | `[{ id, name, avatar, photo, title, company, location, domain, goals[], tags[], experience, match, available, rating, sessions, quote, about, linkedin }]` | read approved, active, complete mentors + skills, availability, mentorship counts | FindMentors, StudentHome, MentorCard |
| Mentor detail | `GET /mentors/:id` | profile | — | card fields + `careerPath[{ title, organization, org, startYear, endYear, period }]`, `slots[]` (next 14 days, ≤8) | read mentor, `mentor_career_path`, `mentor_availability` | MentorDetail, SendRequest |
| List my requests | `GET /student/requests` | profile | — | `[{ id, mentorId, mentor{ id,name,avatar,title,company }, goal, message, status, sentOn, sentAt, respondedAt, slot, reason }]` | read `mentoring_request` | MyRequests, StudentHome, MentorDetail |
| Send request | `POST /student/requests` | profile | `{ mentorId, goal, message? ≤500, slot? }` (`slot` = one of the mentor's `slots`); 409 if the mentor is already the student's active mentor (mentor cards carry `isMyMentor`) | 201 request | insert `mentoring_request` (+ `preferred_slot_id`, `preferred_date`) | SendRequest |
| Cancel request | `PATCH /student/requests/:id/cancel` | profile | — | request (`status: "cancelled"`) | update `mentoring_request` | MyRequests |
| Active mentorship | `GET /student/mentorship` | profile | — | `null`, or `{ id, status, startDate, goal, mentor{card}, session{ id,date,time,link,status,startsAt,endsAt,joinFrom }, messages[{ id,from,text,time,sentAt }], notes, actionItems[{ id,text,done }], completed, meetingRequests[{ id,slot,date,time,status: requested\|declined,link }], slots[] }`; marks mentor messages read | read `mentorship`, `mentorship_session_history`, `message`, `session_summary`, `action_items` | SessionView (Messages), StudentHome |
| Send message | `POST /student/mentorship/messages` | profile | `{ text ≤2000 }` | 201 message | insert `message` (`sender=student`) | SessionView |
| My mentors | `GET /student/my-mentors` | profile | — | `{ active[], past[] }`, each `{ mentorshipId, status, mentor{card}, goal, startDate, endDate, endedBy (student\|mentor\|null), endReason, sessionsCompleted, nextMeeting, pendingMeetingRequests }` | read `mentorship` | MyMentor |
| End mentorship | `POST /student/mentorships/:id/end` | profile | `{ reason? ≤300 }` | `{ active[], past[] }` (409 if not active) | `mentorship.status=Ended`, `end_date`=today, `ended_by=student`, `end_reason`; upcoming `BOOKED` + `REQUESTED` meetings → `CANCELLED`; closing chat message | MyMentor |
| Request a meeting | `POST /student/mentorship/meetings` | profile | `{ slot }` (one of the mentorship's `slots`); 409 while a request is pending or a booked meeting has not ended yet (`hasUpcomingMeeting` in GET /student/mentorship) | 201 mentorship | insert `mentorship_session_history` (`REQUESTED`) + chat message | SessionView |
| Withdraw meeting request | `PATCH /student/mentorship/meetings/:id/cancel` | profile | — | mentorship | `REQUESTED` → `CANCELLED` + chat message | SessionView |
| Update mentorship | `PATCH /student/mentorship` | profile | `{ actionItems?: [{ id, done }], completed?: true, sessionId? }` — `completed` only once the session's end time has passed (409 before; `canMarkComplete` in GET) | mentorship (as GET) | update `action_items`; set that booked session (else the latest ended one) `COMPLETED` | SessionView |

Rules: one **pending** request at a time; no request to a mentor you are already matched with; the mentor
must be approved, available and below capacity; only pending requests can be cancelled; `completed`
needs a booked session dated today or earlier. `match` (0–100) = 50% same career goal as the mentor's
area + 30% of the student's skills the mentor has + 20% of the goal's key skills the mentor has.

## Mentor APIs  (role: `mentor`)

| API | Method & endpoint | Gate | Request | Response | DB operations | Frontend |
|---|---|---|---|---|---|---|
| Get profile | `GET /mentor/profile` | — | — | `{ id, mentorId, name, email, avatar, workRole, company, workJoiningYear, experience, bio, linkedin, skills[], mentoringArea, careerPath[], available, maxMentees, approved, approvalStatus, profileCompletion, profileComplete }` | read `mentor`, skills, career path | MentorProfile |
| Update profile | `PUT /mentor/profile` | — | any of `{ name, workRole, company, workJoiningYear (1950–now), bio ≤300, linkedin, skills[], mentoringArea, careerPath[{ title, organization?, startYear, endYear? }] }`; `avatar` is ignored | same as Get | update `users.name`, `mentor`; replace `mentor_skills`, `mentor_career_path` | MentorProfile |
| Get availability | `GET /mentor/availability` | profile | — | `{ available, maxMentees, filled, timezone:"IST", schedule[{ day, enabled, ranges[{ id,start,end }] }] }` | read `mentor_availability` | AvailabilityView, MenteeRequests |
| Update availability | `PUT /mentor/availability` | profile | `{ available?, maxMentees? (1–10, ≥ filled), timezone? ("IST"), schedule?[{ day, enabled, ranges[{ start:"HH:MM", end }] }] }` | same as Get | diff-update `mentor_availability` (unchanged rows keep ids; removed rows are deleted, bookings → NULL) | AvailabilityView |
| End mentoring | `POST /mentor/mentees/:id/end` (`:id` = mentorship id) | approved | `{ reason? ≤300 }` | `{ list, capacity }` (409 if not active) | `mentorship.status=Ended`, `end_date`, `ended_by=mentor`, `end_reason`; upcoming `BOOKED` + `REQUESTED` meetings → `CANCELLED`; closing chat message | MyMentees |
| Dashboard | `GET /mentor/dashboard` | approved | — | `{ pending, mentees, capacity, sessions, rating:null, upcoming[{ id,name,avatar,when,goal }], recentRequests[≤3] }` | counts over requests/mentorships/sessions | MentorHome |
| Incoming requests | `GET /mentor/requests` | approved | — | `[{ id, studentId, name, avatar, course, institute, goal, topic, message, status, receivedAgo, sentOn, sentAt, slot, mode, reason }]` (cancelled excluded) | read `mentoring_request` | MenteeRequests, MentorHome |
| Accept / decline | `PATCH /mentor/requests/:id` | approved | `{ status: "accepted"\|"declined", reason? ≤200 }` | request | update request; on accept insert `mentorship` (+ booked `mentorship_session_history` for the chosen future slot) | MenteeRequests |
| Student profile | `GET /mentor/students/:id` | approved | — | `{ id, name, email (only after acceptance), avatar, academicLevel, programme, dualDegree, bio, careerGoal, linkedin, skills[], joinedOn, pastMentorships }` | read `student` (must have a non-cancelled request to this mentor) | StudentProfileModal |
| My mentees | `GET /mentor/mentees` | approved | — | `{ list[{ id (mentorship id), studentId, name, avatar, course, institute, goal, nextSession, lastNote, progress, startDate }], capacity }` | read active `mentorship` | MyMentees |
| Conversations | `GET /mentor/conversations` | approved | — | `[{ mentee, lastMessage, unread }]` | read `message` | MentorMessages |
| Conversation | `GET /mentor/conversations/:menteeId` | approved | — | `{ mentee (incl. meetingRequests[], nextMeeting{ id,slot,date,time,status,link,startsAt,endsAt,joinFrom } \| null), messages[] }`; marks student messages read. `nextMeeting` = next booked meeting that has not ended; Join is open from `joinFrom` (10 min before) to `endsAt` (ISO, IST offset) | read/update `message` | MentorMessages |
| Set meeting link | `PUT /mentor/meetings/:id/link` | approved | `{ link: "https://..." \| null }` | `{ mentee, messages[] }` (409 if not booked or already ended) | update `google_meet_link`; chat message when it changes | MentorMessages |
| Answer meeting request | `PATCH /mentor/meetings/:id` | approved | `{ status: "accepted"\|"declined", link? (http/https), reason? ≤200 }` | `{ mentee, messages[] }` | `REQUESTED` → `BOOKED` (+ `google_meet_link`) or `DECLINED`; chat message | MentorMessages |
| Send message | `POST /mentor/conversations/:menteeId/messages` | approved | `{ text ≤2000 }` | 201 message | insert `message` (`sender=mentor`) | MentorMessages |
| Session history | `GET /mentor/sessions` | approved | — | `{ list[{ id, menteeId, mentee, date, isoDate, time, upcoming, title, summary, status, actionItems[{ id,text,status,done }] }], mentees[names], menteeOptions[{ id,name }] }` | read sessions + summaries | SessionsView |
| Notes & actions for a meeting | `PUT /mentor/sessions/:id` | approved | `{ title? ≤150, summary ≤500, actionItems?[{ text, done }] }` — new items only; existing ones are kept (≤20 per session). Only for a non-cancelled meeting with an active mentee that has already taken place | session | mark session completed, upsert its `session_summary`, insert `action_items` | SessionsView |
| Record session | `POST /mentor/sessions` | approved | `{ menteeId? \| mentee (name), date ("16 Oct 2026" or ISO, not future), title? ≤150, summary ≤500, actionItems?[{ text, done }] ≤20 }` | 201 session | complete the booked session on that date or insert a completed one; insert `session_summary`, `action_items` | SessionsView |

Rules: accept needs a pending request and free capacity; a request can be answered once; messages and
sessions only for the mentor's own **active** mentorships. `progress` = % of the mentorship's action items completed.

## Admin APIs  (role: `admin`)

| API | Method & endpoint | Request | Response | DB operations | Frontend |
|---|---|---|---|---|---|
| List applications | `GET /admin/mentor-applications?status=pending\|approved\|rejected&page=&perPage=` | — | `[{ id (mentorId), userId, name, email, avatar, accountStatus, role, company, location, careerPath (mentoring area), careerPathSteps[], expertise[], topics[], experience, workJoiningYear, summary, bio, linkedin, submitted, submittedAt, reviewedAt, status, profileCompletion, checklist{} }]`; header `X-Total-Count` | read `mentor`, `users` | MentorApprovals, MentorReview |
| Approve / reject | `PATCH /admin/mentor-applications/:id` | `{ status: "approved"\|"rejected" }` | application | update `mentor.approved`, `mentor.reviewed_at` | MentorApprovals, MentorReview |
| Overview | `GET /admin/overview` | — | `{ stats{}, deltas{} (% this month or null), requestStatus[], trend{ months, requests, completed }, directory{}, insight{ title, text } }` | counts | AdminOverview |
| Participation | `GET /admin/participation` | — | `{ months[6], requests[], completed[], requestStatus[], capacityUsed, mentorsAvailable, lowAvailability[], topics[{ topic, requests, mentors, slots, monthlyRequests[], monthlyCompleted[] }] }` | counts | ParticipationView |
| All mentors | `GET /admin/mentors-list` | — | `[{ id (mentorId), userId, name, email, avatar, title, company, accountStatus, domain, goals[], tags[], experience, about, linkedin, sessions, available, capacity, activeMentees, pendingRequests, menteeList[], careerPath[], rating, location }]` | read approved mentors | AllMentors |
| All mentees | `GET /admin/mentees` | — | `[{ id (studentId), userId, name, email, avatar, accountStatus, academicLevel, programme, careerGoal, skills[], status, mentor, progress, nextSession }]` | read students | AllMentees |
| Student profile | `GET /admin/students/:studentId` | — | student profile + `accountStatus` | read `student` | StudentProfileModal |
| Suspend / reactivate | `PATCH /admin/users/:id/status` (`:id` = mentorId or studentId, by `role`) | `{ role: "mentor"\|"student", accountStatus: "active"\|"suspended" }` | `{ id, userId, role, name, accountStatus }` | update `users.account_status` | AllMentors, AllMentees |
| Concerns | `GET /admin/concerns` | — | `[{ id, type, reporterType, reportedOn, status, mentee, mentor, details, notes, timeline[] }]` | read `concern_report` | ConcernsView |
| Update concern | `PATCH /admin/concerns/:id` | `{ status?: "Open"\|"Under review"\|"Resolved", notes? ≤2000 }` | concern | update `concern_report.status`, `admin_notes` | ConcernsView |

A mentor appears as a *pending application* once their profile is complete. Only pending applications
can be decided (repeat or reverse → 409); only complete profiles can be approved; `changes_requested` is not supported (400).
Without `status` all applications are listed (the admin page filters by tab). `checklist` is derived from the profile.

---

Concerns: `type` is the first sentence of `issue_summary`, and `timeline` is the submission plus the current status
(the table has no title and no status history). There is no endpoint that creates a report yet.

## Public & resources APIs

| API | Method & endpoint | Access | Response | Frontend |
|---|---|---|---|---|
| Resources | `GET /resources?category=` | student, mentor | `[{ id, title, category, type, mins, thumb }]` (fixed list in `routes/public.py`; `thumb` is a frontend image key) | ResourcesView |
| Public stats | `GET /public/stats` | no login | `{ mentors, areas, sessions, feedback: null }` | not displayed yet |
| Featured mentors | `GET /public/mentors` | no login | up to 4 `{ id, name, avatar, title, company, tags[], available }` | LandingView |

---

## Schema changes (`migrations.py`)

- `mentorship.ended_by`, `mentorship.end_reason`: who ended a mentorship early and why.

Applied automatically at start-up (or `flask --app app migrate`); each is a nullable/defaulted column add, no data is changed.

| Column | Why |
|---|---|
| `mentor.max_mentees` (default 3) | Capacity ("Maximum active mentees") |
| `mentor.reviewed_at` | Tells rejected apart from pending |
| `mentoring_request.preferred_slot_id`, `preferred_date` | Slot the student picked; booked as the first session on acceptance |
| `mentoring_request.decline_reason` | Optional reason shown to the student |
| `message.sender` | Who sent each chat message |
| `session_summary.title` | Session title shown in the history |

## Frontend wiring

`frontend/src/api/index.js` calls the backend directly (`http`) for every API above — no dummy data.
Not collected anywhere (returned as `null`, hidden in the UI): `rating`, `location`, `institute`, request `mode`.
Not built: photo upload (`avatar` is ignored) and notifications (the Settings toggles are disabled).
