"""Student APIs. Every route derives the student from the token (g.user); ids in the body
or URL only ever select resources that are then checked for ownership."""
from flask import Blueprint, current_app, g, jsonify, request

from auth_utils import profile_completion, roles_required
from models import (
    ACADEMIC_LEVELS, DAYS_OF_WEEK, AccountStatus, ActionItem, ActionItemStatus, Mentor, MentorAvailability,
    MentoringRequest, Mentorship, MentorshipSessionHistory, MentorshipStatus, Message, RequestStatus, Role,
    SessionStatus,
    StudentSkill, User, db,
)
from routes.common import (
    after_id_arg, mark_delivered, mark_read, thread_updates,
    MAX_END_REASON, accepting_requests, active_mentorships_query, ApiError, career_goal_by_name, end_mentorship,
    fmt_date, fmt_day_date, fmt_range, fmt_time, join_info, json_body, latest_summary, linkedin_value,
    meeting_has_ended, meeting_payload, mentor_brief, mentor_card, mentor_is_discoverable, message_payload,
    now_ist, open_meeting_requests, opt_str, parse_slot_label, register_error_handler, request_slot_label,
    skills_by_name, slot_is_taken, slot_label, today_ist, upcoming_session, upcoming_slots, utcnow,
)

student_bp = Blueprint("student", __name__, url_prefix="/api")
register_error_handler(student_bp)

MAX_STUDENT_SKILLS = 5
MAX_MESSAGE = 2000


def _me():
    return g.user.student


def _profile_payload(user):
    s = user.student
    completion = profile_completion(user)
    return {
        "id": user.user_id,
        "studentId": s.student_id,
        "name": user.name,
        "email": user.email,
        "avatar": user.user_photo,
        "academicLevel": s.academic_level,
        "programme": s.programme,
        "dualDegree": s.dual_degree or "",
        "bio": s.bio,
        "careerGoal": s.goal.goal_name if s.goal else None,
        "linkedin": s.linkedin,
        "skills": [r.skill.skill_name for r in s.skills],
        "profileCompletion": completion,
        "profileComplete": completion >= current_app.config["PROFILE_COMPLETION_THRESHOLD"],
    }


# ---------------------------------------------------------------- profile

@student_bp.get("/student/profile")
@roles_required(Role.STUDENT, complete_profile=False)
def get_profile():
    """GET /api/student/profile -> profile incl. profileCompletion / profileComplete"""
    return jsonify(_profile_payload(g.user))


@student_bp.put("/student/profile")
@roles_required(Role.STUDENT, complete_profile=False)
def update_profile():
    """PUT /api/student/profile { academicLevel, programme, dualDegree, bio, careerGoal, linkedin, skills }

    Only the keys that are sent are changed.
    """
    data = json_body()
    s = _me()
    if "academicLevel" in data:
        level = opt_str(data, "academicLevel", "Academic level", 20)
        if level and level not in ACADEMIC_LEVELS:
            raise ApiError("Academic level must be one of: " + ", ".join(ACADEMIC_LEVELS))
        s.academic_level = level
    if "programme" in data:
        s.programme = opt_str(data, "programme", "Programme", 150)
    if "dualDegree" in data:
        s.dual_degree = opt_str(data, "dualDegree", "Dual degree", 150)
    if "bio" in data:
        s.bio = opt_str(data, "bio", "Introduction", 300)
    if "linkedin" in data:
        s.linkedin = linkedin_value(data)
    if "careerGoal" in data:
        goal = career_goal_by_name(data.get("careerGoal"))
        s.career_goal = goal.id if goal else None
    if "skills" in data:
        skills = skills_by_name(data["skills"], MAX_STUDENT_SKILLS)
        s.skills.clear()
        db.session.flush()  # delete old rows first so the (student, skill) unique constraint holds
        s.skills.extend(StudentSkill(skill_id=sk.id) for sk in skills)
    db.session.commit()
    return jsonify(_profile_payload(g.user))


# ---------------------------------------------------------------- mentor discovery

@student_bp.get("/mentors")
@roles_required(Role.STUDENT)
def list_mentors():
    """GET /api/mentors?q=&goal=&domain=&availability=available&sort=match|experience

    Only approved mentors with an active account and a complete profile are returned.
    """
    q = (request.args.get("q") or "").strip().lower()
    goal = (request.args.get("goal") or "").strip()
    domain = (request.args.get("domain") or "").strip()
    only_available = request.args.get("availability") == "available"
    sort = request.args.get("sort") or "match"
    if sort not in ("match", "experience"):
        raise ApiError("sort must be 'match' or 'experience'")

    mentors = (
        Mentor.query.join(User)
        .filter(Mentor.approved.is_(True), User.account_status == AccountStatus.ACTIVE)
        .all()
    )
    student = _me()
    cards = []
    for m in mentors:
        if not mentor_is_discoverable(m):
            continue
        card = mentor_card(m, student)
        if goal and goal not in card["goals"]:
            continue
        if domain and card["domain"] != domain:
            continue
        if only_available and not card["available"]:
            continue
        if q:
            haystack = " ".join(
                str(x) for x in [card["name"], card["title"], card["company"], card["domain"], card["about"], *card["tags"]] if x
            ).lower()
            if q not in haystack:
                continue
        cards.append(card)

    if sort == "experience":
        cards.sort(key=lambda c: (c["experience"] or 0, c["match"]), reverse=True)
    else:
        cards.sort(key=lambda c: (c["match"], c["experience"] or 0), reverse=True)
    return jsonify(cards)


@student_bp.get("/mentors/<int:mentor_id>")
@roles_required(Role.STUDENT)
def get_mentor(mentor_id):
    """GET /api/mentors/:id -> mentor profile with career path and bookable slots"""
    mentor = db.session.get(Mentor, mentor_id)
    if not mentor or not mentor_is_discoverable(mentor):
        raise ApiError("Mentor not found", 404)
    return jsonify(mentor_card(mentor, _me(), detail=True))


# ---------------------------------------------------------------- mentorship requests

def _request_payload(req):
    return {
        "id": req.id,
        "mentorId": req.mentor_id,
        "mentor": mentor_brief(req.mentor),
        "goal": req.goal.goal_name if req.goal else None,
        "message": req.message or "",
        "status": req.status.lower(),
        "sentOn": fmt_date(req.sent_at),
        "sentAt": req.sent_at.isoformat() + "Z",
        "respondedAt": req.responded_at.isoformat() + "Z" if req.responded_at else None,
        "slot": request_slot_label(req),
        "reason": req.decline_reason,
    }


@student_bp.get("/student/requests")
@roles_required(Role.STUDENT)
def list_requests():
    """GET /api/student/requests -> the student's own requests, newest first"""
    reqs = (
        MentoringRequest.query.filter_by(student_id=_me().student_id)
        .order_by(MentoringRequest.sent_at.desc(), MentoringRequest.id.desc())
        .all()
    )
    return jsonify([_request_payload(r) for r in reqs])


def _resolve_slot(mentor, label):
    """Turn a slot label from GET /mentors/:id into (availability row, date)."""
    if label in (None, ""):
        return None, None
    if not isinstance(label, str):
        raise ApiError("Slot must be text")
    parsed = parse_slot_label(label.strip())
    if not parsed:
        raise ApiError("Selected slot is not valid")
    day, start, end = parsed
    if day < today_ist():
        raise ApiError("Selected slot is in the past")
    row = MentorAvailability.query.filter_by(
        mentor_id=mentor.mentor_id, day_of_week=DAYS_OF_WEEK[day.weekday()],
        start_time=start, end_time=end, is_active=True,
    ).first()
    if not row:
        raise ApiError("Selected slot is no longer available")
    return row, day


@student_bp.post("/student/requests")
@roles_required(Role.STUDENT)
def send_request():
    """POST /api/student/requests { mentorId, goal, message?, slot? } -> 201 request"""
    data = json_body()
    student = _me()
    mentor_id = data.get("mentorId")
    if isinstance(mentor_id, bool) or not isinstance(mentor_id, int):
        raise ApiError("mentorId is required")
    mentor = db.session.get(Mentor, mentor_id)
    if not mentor or not mentor_is_discoverable(mentor):
        raise ApiError("Mentor not found", 404)

    goal = career_goal_by_name(data.get("goal"), "Goal", required=True)
    message = opt_str(data, "message", "Message", 500)

    if MentoringRequest.query.filter_by(student_id=student.student_id, status=RequestStatus.PENDING).first():
        raise ApiError("You can have only one active request at a time", 409)
    if active_mentorships_query(mentor_id=mentor.mentor_id, student_id=student.student_id).first():
        raise ApiError(
            "This mentor is already your mentor. Request a meeting from your chat instead.", 409
        )
    if not accepting_requests(mentor):
        raise ApiError("This mentor is not accepting requests right now", 409)
    slot, slot_date = _resolve_slot(mentor, data.get("slot"))

    req = MentoringRequest(
        student_id=student.student_id, mentor_id=mentor.mentor_id, message=message,
        status=RequestStatus.PENDING, career_goal=goal.id,
        preferred_slot_id=slot.id if slot else None, preferred_date=slot_date,
    )
    db.session.add(req)
    db.session.commit()
    return jsonify(_request_payload(req)), 201


@student_bp.patch("/student/requests/<int:request_id>/cancel")
@roles_required(Role.STUDENT)
def cancel_request(request_id):
    """PATCH /api/student/requests/:id/cancel -> request (only pending requests can be cancelled)"""
    req = db.session.get(MentoringRequest, request_id)
    if not req or req.student_id != _me().student_id:
        raise ApiError("Request not found", 404)
    if req.status != RequestStatus.PENDING:
        raise ApiError(f"Only pending requests can be cancelled (this one is {req.status.lower()})", 409)
    req.status = RequestStatus.CANCELLED
    req.responded_at = utcnow()
    db.session.commit()
    return jsonify(_request_payload(req))


# ---------------------------------------------------------------- active mentorship

def _current_mentorship():
    return (
        active_mentorships_query(student_id=_me().student_id)
        .order_by(Mentorship.start_date.desc(), Mentorship.id.desc())
        .first()
    )


ENDED_CHAT_MESSAGE = "This mentorship has ended. You can read your chat, but messaging and meeting requests are closed."


def _chat_mentorships():
    """One entry per mentor the student has chatted with: the active mentorship if there is one,
    else the latest ended/completed one. Active chats first, then the most recently ended."""
    rows = (
        Mentorship.query.join(MentoringRequest, Mentorship.request_id == MentoringRequest.id)
        .filter(MentoringRequest.student_id == _me().student_id)
        .order_by(Mentorship.start_date.desc(), Mentorship.id.desc())
        .all()
    )
    by_mentor = {}
    for ms in rows:
        cur = by_mentor.get(ms.mentor.mentor_id)
        if cur is None or (ms.status == MentorshipStatus.ACTIVE and cur.status != MentorshipStatus.ACTIVE):
            by_mentor[ms.mentor.mentor_id] = ms
    return sorted(
        by_mentor.values(),
        key=lambda ms: (ms.status != MentorshipStatus.ACTIVE, -(ms.end_date or ms.start_date).toordinal(), -ms.id),
    )


def _own_mentorship(mentorship_id):
    if isinstance(mentorship_id, bool) or not isinstance(mentorship_id, int):
        raise ApiError("mentorshipId must be a number")
    ms = db.session.get(Mentorship, mentorship_id)
    if not ms or ms.request.student_id != _me().student_id:
        raise ApiError("Mentorship not found", 404)
    return ms


def _writable_mentorship(mentorship_id=None, missing="You do not have an active mentorship"):
    """The mentorship a write applies to: the one named by mentorshipId (it must be active), else the
    current active one. Ended mentorships are read-only: no messages, meetings or updates."""
    ms = _own_mentorship(mentorship_id) if mentorship_id is not None else _current_mentorship()
    if not ms:
        raise ApiError(missing, 409)
    if ms.status != MentorshipStatus.ACTIVE:
        raise ApiError(ENDED_CHAT_MESSAGE, 409)
    return ms


def _display_session(ms):
    """The next booked session, otherwise the most recent booked/completed one (requests are not sessions yet)."""
    return upcoming_session(ms) or (
        MentorshipSessionHistory.query.filter(
            MentorshipSessionHistory.mentorship_id == ms.id,
            MentorshipSessionHistory.status.in_(SessionStatus.SCHEDULED),
        )
        .order_by(MentorshipSessionHistory.session_date.desc(), MentorshipSessionHistory.start_time.desc())
        .first()
    )


def _action_items(ms):
    return (
        ActionItem.query.join(MentorshipSessionHistory)
        .filter(MentorshipSessionHistory.mentorship_id == ms.id)
        .order_by(ActionItem.created_at, ActionItem.id)
        .all()
    )


def _mentorship_payload(ms, with_messages=True):
    mentor = ms.mentor
    student = ms.student
    session = _display_session(ms)
    messages = (
        Message.query.filter_by(student_id=student.student_id, mentor_id=mentor.mentor_id)
        .order_by(Message.sent_date, Message.id)
        .all()
    ) if with_messages else None
    summary = latest_summary(ms)
    active = ms.status == MentorshipStatus.ACTIVE
    return {
        "id": ms.id,
        "status": ms.status.lower(),  # active / ended / completed
        "canMessage": active,  # ended mentorships keep their chat, read-only
        "startDate": ms.start_date.isoformat(),
        "endDate": fmt_date(ms.end_date),
        "endedBy": ms.ended_by,
        "endReason": ms.end_reason,
        # every chat the student has (one per mentor), so ended ones stay reachable
        "conversations": [
            {
                "mentorshipId": c.id, "mentorId": c.mentor.mentor_id, "status": c.status.lower(),
                "mentorName": c.mentor.user.name,
                "avatar": c.mentor.user.user_photo,
                "unread": Message.query.filter_by(
                    student_id=student.student_id, mentor_id=c.mentor.mentor_id, sender=Role.MENTOR, is_read=False
                ).count(),
            }
            for c in _chat_mentorships()
        ],
        "goal": ms.request.goal.goal_name if ms.request.goal else None,
        "mentor": mentor_card(mentor, student),
        "session": {
            "id": session.id if session else None,
            "date": fmt_day_date(session.session_date) if session else None,
            "time": f"{fmt_range(session.start_time, session.end_time)} (IST)" if session else None,
            "link": session.google_meet_link if session else None,
            "status": session.status.lower() if session else None,
            **(join_info(session) if session else {"startsAt": None, "endsAt": None, "joinFrom": None}),
        },
        **({"messages": [message_payload(m) for m in messages]} if with_messages else {}),
        "notes": summary.summary if summary else None,
        "actionItems": [
            {"id": a.id, "text": a.description, "done": a.status == ActionItemStatus.COMPLETED} for a in _action_items(ms)
        ],
        "completed": bool(session and session.status == SessionStatus.COMPLETED),
        # the shown session can be marked complete (booked and its end time has passed)
        "canMarkComplete": bool(session and session.status == SessionStatus.BOOKED and meeting_has_ended(session)),
        # Meeting requests made from the chat: pending ones and the mentor's recent declines.
        "meetingRequests": [
            meeting_payload(s)
            for s in open_meeting_requests(ms, (SessionStatus.REQUESTED, SessionStatus.DECLINED))
        ] if active else [],
        "slots": upcoming_slots(mentor) if active else [],  # open slots the student can ask for
        # a booked meeting that has not ended yet blocks new meeting requests
        "hasUpcomingMeeting": active and upcoming_session(ms) is not None,
    }


@student_bp.get("/student/mentorship")
@roles_required(Role.STUDENT)
def get_mentorship():
    """GET /api/student/mentorship?id=&read= -> a mentorship chat (mentor, session, chat, action items) or null

    Without id: the active mentorship, else the most recently ended one (read-only, canMessage false),
    so a chat is not lost when the mentorship ends. With id: that mentorship of this student.
    Opening the chat marks the mentor's messages read; read=0 (e.g. the home page) only marks them delivered.
    """
    ms = _requested_chat()
    mark_delivered(Role.STUDENT, student_id=_me().student_id)  # the student's app has fetched them
    if ms and request.args.get("read") != "0":
        mark_read(Role.STUDENT, ms.student.student_id, ms.mentor.mentor_id)
    db.session.commit()
    return jsonify(_mentorship_payload(ms) if ms else None)


def _requested_chat():
    raw_id = request.args.get("id")
    if raw_id:
        if not raw_id.isdigit():
            raise ApiError("id must be a number")
        return _own_mentorship(int(raw_id))
    chats = _chat_mentorships()
    return chats[0] if chats else None


@student_bp.get("/student/mentorship/updates")
@roles_required(Role.STUDENT)
def mentorship_updates():
    """GET /api/student/mentorship/updates?id=<mentorship id>&after=<last message id>&read=1
    -> { messages: [new ones], receipts: { id: sent|delivered|read } for the student's messages, state } or null

    Polled while the chat is open. `state` is the mentorship without its messages (meeting requests,
    session, status...). read=1 (the chat is on screen) marks the mentor's messages read; otherwise
    they are only marked delivered.
    """
    ms = _requested_chat()
    after = after_id_arg()
    mark_delivered(Role.STUDENT, student_id=_me().student_id)
    if ms and request.args.get("read") == "1":
        mark_read(Role.STUDENT, ms.student.student_id, ms.mentor.mentor_id)
    db.session.commit()
    if not ms:
        return jsonify(None)
    return jsonify({
        **thread_updates(Role.STUDENT, ms.student.student_id, ms.mentor.mentor_id, after),
        "state": _mentorship_payload(ms, with_messages=False),
    })


@student_bp.post("/student/mentorship/messages")
@roles_required(Role.STUDENT)
def send_message():
    """POST /api/student/mentorship/messages { text, mentorshipId? } -> 201 message (409 once the mentorship has ended)"""
    data = json_body()
    text = opt_str(data, "text", "Message", MAX_MESSAGE, required=True)
    ms = _writable_mentorship(data.get("mentorshipId"), "Messaging is enabled once a mentor accepts your request")
    msg = Message(
        student_id=ms.student.student_id, mentor_id=ms.mentor.mentor_id, message=text, sender=Role.STUDENT
    )
    db.session.add(msg)
    db.session.commit()
    return jsonify(message_payload(msg)), 201


@student_bp.patch("/student/mentorship")
@roles_required(Role.STUDENT)
def update_mentorship():
    """PATCH /api/student/mentorship { actionItems?: [{ id, done }], completed?: true, sessionId? }

    actionItems ticks/unticks the mentor's action items; completed marks a booked session as
    completed once its end time has passed: the one in sessionId, else the latest one that has ended.
    """
    data = json_body()
    if "actionItems" not in data and "completed" not in data:
        raise ApiError("Nothing to update: send actionItems and/or completed")
    if data.get("mentorshipId") is None and not _current_mentorship():
        raise ApiError("You do not have an active mentorship", 404)
    ms = _writable_mentorship(data.get("mentorshipId"))

    if "actionItems" in data:
        items = data["actionItems"]
        if not isinstance(items, list):
            raise ApiError("actionItems must be a list")
        own = {a.id: a for a in _action_items(ms)}
        for it in items:
            if not isinstance(it, dict) or isinstance(it.get("id"), bool) or not isinstance(it.get("id"), int):
                raise ApiError("Each action item needs a numeric id")
            if not isinstance(it.get("done"), bool):
                raise ApiError("Each action item needs done: true/false")
            item = own.get(it["id"])
            if not item:
                raise ApiError(f"Action item {it['id']} not found", 404)
            if it["done"] and item.status != ActionItemStatus.COMPLETED:
                item.status, item.completed_at = ActionItemStatus.COMPLETED, utcnow()
            elif not it["done"] and item.status == ActionItemStatus.COMPLETED:
                item.status, item.completed_at = ActionItemStatus.PENDING, None

    if "completed" in data:
        if data["completed"] is not True:
            raise ApiError("completed can only be set to true")
        session_id = data.get("sessionId")
        if session_id is not None:
            # the session shown on the student's card
            if isinstance(session_id, bool) or not isinstance(session_id, int):
                raise ApiError("sessionId must be a number")
            session = db.session.get(MentorshipSessionHistory, session_id)
            if not session or session.mentorship_id != ms.id:
                raise ApiError("Session not found", 404)
            if session.status == SessionStatus.COMPLETED:
                raise ApiError("This session is already marked as completed", 409)
            if session.status != SessionStatus.BOOKED:
                raise ApiError("Only booked sessions can be marked as completed", 409)
            if not meeting_has_ended(session):
                raise ApiError(f"You can mark this session complete after it ends ({fmt_time(session.end_time)} IST)", 409)
        else:
            # latest booked session whose end time has passed
            candidates = (
                MentorshipSessionHistory.query.filter(
                    MentorshipSessionHistory.mentorship_id == ms.id,
                    MentorshipSessionHistory.status == SessionStatus.BOOKED,
                    MentorshipSessionHistory.session_date <= today_ist(),
                )
                .order_by(MentorshipSessionHistory.session_date.desc(), MentorshipSessionHistory.end_time.desc())
                .all()
            )
            session = next((x for x in candidates if meeting_has_ended(x)), None)
            if not session:
                raise ApiError("There is no booked session that has ended yet", 409)
        session.status = SessionStatus.COMPLETED

    db.session.commit()
    return jsonify(_mentorship_payload(ms))


# ---------------------------------------------------------------- meeting requests (from the chat)

def _post_message(ms, sender, text):
    db.session.add(Message(student_id=ms.student.student_id, mentor_id=ms.mentor.mentor_id, message=text, sender=sender))


@student_bp.post("/student/mentorship/meetings")
@roles_required(Role.STUDENT)
def request_meeting():
    """POST /api/student/mentorship/meetings { slot } -> 201 mentorship

    Asks the current mentor for another meeting in one of their open slots (a label from
    `slots`). The mentor accepts or declines it from their messages. Not allowed while a request is
    pending or a booked meeting is still ahead (or in progress).
    """
    data = json_body()
    ms = _writable_mentorship(
        data.get("mentorshipId"), "You can request meetings once a mentor accepts your mentorship request"
    )
    if not data.get("slot"):
        raise ApiError("Pick a slot for the meeting")
    if open_meeting_requests(ms):
        raise ApiError("You already have a meeting request waiting for your mentor", 409)
    booked = upcoming_session(ms)
    if booked:
        raise ApiError(
            f"You already have a meeting scheduled on {slot_label(booked.session_date, booked.start_time, booked.end_time)}"
            " (IST). You can request another one after it.", 409,
        )
    slot, day = _resolve_slot(ms.mentor, data.get("slot"))
    now = now_ist()
    if day == now.date() and slot.start_time <= now.time().replace(tzinfo=None):
        raise ApiError("Selected slot has already started")
    if slot_is_taken(ms.mentor.mentor_id, day, slot.start_time):
        raise ApiError("Selected slot is no longer available", 409)

    meeting = MentorshipSessionHistory(
        mentorship=ms, student_id=ms.student.student_id, mentor_id=ms.mentor.mentor_id, session_date=day,
        start_time=slot.start_time, end_time=slot.end_time, status=SessionStatus.REQUESTED,
    )
    db.session.add(meeting)
    _post_message(ms, Role.STUDENT, f"Requested a meeting: {slot_label(day, slot.start_time, slot.end_time)} (IST)")
    db.session.commit()
    return jsonify(_mentorship_payload(ms)), 201


@student_bp.patch("/student/mentorship/meetings/<int:meeting_id>/cancel")
@roles_required(Role.STUDENT)
def cancel_meeting_request(meeting_id):
    """PATCH /api/student/mentorship/meetings/:id/cancel -> mentorship (withdraws a pending request)"""
    meeting = db.session.get(MentorshipSessionHistory, meeting_id)
    ms = meeting.mentorship if meeting else None
    if not ms or ms.request.student_id != _me().student_id:
        raise ApiError("Meeting request not found", 404)
    if ms.status != MentorshipStatus.ACTIVE:
        raise ApiError(ENDED_CHAT_MESSAGE, 409)
    if meeting.status != SessionStatus.REQUESTED:
        raise ApiError("Only pending meeting requests can be withdrawn", 409)
    meeting.status = SessionStatus.CANCELLED
    label = slot_label(meeting.session_date, meeting.start_time, meeting.end_time)
    _post_message(ms, Role.STUDENT, f"Withdrew the meeting request for {label} (IST)")
    db.session.commit()
    return jsonify(_mentorship_payload(ms))


# ---------------------------------------------------------------- my mentor(s)

def _my_mentor_payload(ms):
    nxt = upcoming_session(ms) if ms.status == MentorshipStatus.ACTIVE else None
    completed = sum(1 for x in ms.sessions if x.status == SessionStatus.COMPLETED)
    return {
        "mentorshipId": ms.id,
        "status": ms.status.lower(),  # active / ended / completed
        "mentor": mentor_card(ms.mentor, _me()),
        "goal": ms.request.goal.goal_name if ms.request.goal else None,
        "startDate": fmt_date(ms.start_date),
        "endDate": fmt_date(ms.end_date),
        "endedBy": ms.ended_by,  # student / mentor (None for active or completed mentorships)
        "endReason": ms.end_reason,
        "sessionsCompleted": completed,
        "nextMeeting": {**meeting_payload(nxt), **join_info(nxt)} if nxt else None,
        "pendingMeetingRequests": len(open_meeting_requests(ms)) if ms.status == MentorshipStatus.ACTIVE else 0,
    }


def _my_mentors():
    rows = (
        Mentorship.query.join(MentoringRequest, Mentorship.request_id == MentoringRequest.id)
        .filter(MentoringRequest.student_id == _me().student_id)
        .order_by(Mentorship.start_date.desc(), Mentorship.id.desc())
        .all()
    )
    active = [ms for ms in rows if ms.status == MentorshipStatus.ACTIVE]
    past = [ms for ms in rows if ms.status != MentorshipStatus.ACTIVE]
    return {"active": [_my_mentor_payload(ms) for ms in active], "past": [_my_mentor_payload(ms) for ms in past]}


@student_bp.get("/student/my-mentors")
@roles_required(Role.STUDENT)
def my_mentors():
    """GET /api/student/my-mentors -> { active: [...], past: [...] } (mentor card, goal, dates, sessions, next meeting)"""
    return jsonify(_my_mentors())


@student_bp.post("/student/mentorships/<int:mentorship_id>/end")
@roles_required(Role.STUDENT)
def end_my_mentorship(mentorship_id):
    """POST /api/student/mentorships/:id/end { reason? } -> { active, past }

    Ends an active mentorship: it becomes Ended (end date today), its upcoming booked meetings and
    pending meeting requests are cancelled, and a closing note is posted in the chat. Completed
    sessions and action items are kept. The mentor's capacity is freed.
    """
    data = json_body()
    reason = opt_str(data, "reason", "Reason", MAX_END_REASON)
    ms = db.session.get(Mentorship, mentorship_id)
    if not ms or ms.request.student_id != _me().student_id:
        raise ApiError("Mentorship not found", 404)
    if ms.status != MentorshipStatus.ACTIVE:
        raise ApiError(f"This mentorship has already {ms.status.lower()}", 409)

    end_mentorship(ms, Role.STUDENT, reason)
    db.session.commit()
    return jsonify(_my_mentors())
