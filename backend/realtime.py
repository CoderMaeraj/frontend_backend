"""Live chat over Socket.IO (Flask-SocketIO): the server pushes changes, so the browser never polls.

Each signed-in student or mentor keeps one Socket.IO connection, opened with their JWT, and is put
in the room ``student:<studentId>`` or ``mentor:<mentorId>``. Events sent to the browser:

``message:new``    ``{ studentId, mentorId, message }``  a message was posted in a chat (sent to both people)
``message:status`` ``{ studentId, mentorId, receipts: { "<id>": "delivered" | "read" } }``  tick changes,
                   sent to the person who wrote those messages
``chat:state``     ``{ studentId, mentorId }``  meetings, session notes, action items or the mentorship
                   changed; sent to the other person, whose page then fetches the chat once
``unread``         ``{ unread }``  the user's unread message count (Messages badge)

Events from the browser:

``seen``  ``{ ids: [messageId, ...], read: bool }``  the app received these incoming messages
          (delivered); ``read: true`` when the chat was on screen.

Events are collected while a request changes the database and sent only after the commit
succeeds (a rollback drops them), so the browser never hears about changes that were not saved.
"""
from flask import current_app, g, has_app_context, request
from flask_socketio import ConnectionRefusedError, SocketIO, join_room
from sqlalchemy import event, inspect

from models import ActionItem, Mentorship, MentorshipSessionHistory, Message, Role, SessionSummary, db

socketio = SocketIO()

_clients = {}  # Socket.IO session id -> (role, studentId or mentorId)
_KEY = "realtime"


def room(role, pid):
    return f"{role}:{pid}"


def init_app(app):
    socketio.init_app(
        app,
        cors_allowed_origins=app.config["CORS_ORIGINS"],
        async_mode="threading",  # works with the Flask dev server; WebSocket support via simple-websocket
        logger=False,
        engineio_logger=False,
    )


# ---------------------------------------------------------------- queued events (sent after commit)

def _queue(session=None):
    info = (session if session is not None else db.session()).info
    return info.setdefault(_KEY, {"emits": [], "states": set(), "unread": set(), "actor": None})


def queue_receipts(reader_role, student_id, mentor_id, receipts):
    """The reader's incoming messages changed status: tell their senders (the other side)."""
    sender = Role.MENTOR if reader_role == Role.STUDENT else Role.STUDENT
    sender_id = mentor_id if sender == Role.MENTOR else student_id
    _queue()["emits"].append((
        "message:status", {"studentId": student_id, "mentorId": mentor_id, "receipts": receipts}, [room(sender, sender_id)]
    ))


def queue_unread(role, pid):
    """Push this user's unread count after the commit."""
    _queue()["unread"].add((role, pid))


def _actor_role():
    """The role of the signed-in user making the change (they already have the new state)."""
    if has_app_context():
        user = g.get("user")
        return user.role if user is not None else g.get("socket_role")
    return None


def _thread_of(obj):
    """(studentId, mentorId) of the chat a changed row belongs to, or None."""
    if isinstance(obj, MentorshipSessionHistory):
        return obj.student_id, obj.mentor_id
    if isinstance(obj, (ActionItem, SessionSummary)):
        s = obj.session
        return (s.student_id, s.mentor_id) if s is not None else None
    if isinstance(obj, Mentorship):
        req = obj.request
        return (req.student_id, req.mentor_id) if req is not None else None
    return None


def _changed(session, obj):
    if obj in session.new or obj in session.deleted:
        return True
    if not session.is_modified(obj, include_collections=False):
        return False
    # reminder bookkeeping is invisible in the chat
    keys = [a.key for a in inspect(obj).attrs if a.history.has_changes()]
    return any(not k.startswith("reminder_") for k in keys)


@event.listens_for(db.session, "before_flush")
def _collect_state_changes(session, _ctx, _instances):
    q = None
    for obj in list(session.new) + list(session.dirty) + list(session.deleted):
        if isinstance(obj, (MentorshipSessionHistory, ActionItem, SessionSummary, Mentorship)) and _changed(session, obj):
            thread = _thread_of(obj)
            if thread and None not in thread:
                q = q or _queue(session)
                q["states"].add(thread)
                q["actor"] = q["actor"] or _actor_role()


@event.listens_for(db.session, "after_flush")
def _collect_new_messages(session, _ctx):
    new = [m for m in session.new if isinstance(m, Message)]
    if not new:
        return
    from routes.common import message_payload  # imported here: routes.common imports this module

    q = _queue(session)
    for m in new:
        q["emits"].append((
            "message:new",
            {"studentId": m.student_id, "mentorId": m.mentor_id, "message": message_payload(m)},
            [room(Role.STUDENT, m.student_id), room(Role.MENTOR, m.mentor_id)],
        ))
        if m.sender == Role.STUDENT:
            q["unread"].add((Role.MENTOR, m.mentor_id))
        else:
            q["unread"].add((Role.STUDENT, m.student_id))


@event.listens_for(db.session, "before_commit")
def _count_unread(session):
    if session.new or session.dirty or session.deleted:
        session.flush()  # new messages are queued by the flush, so do it before counting
    q = session.info.get(_KEY)
    if not q or not q["unread"]:
        return
    from routes.common import incoming_messages

    for role, pid in q["unread"]:
        ids = {"student_id": pid} if role == Role.STUDENT else {"mentor_id": pid}
        count = incoming_messages(role, **ids).filter(Message.is_read.is_(False)).count()
        q["emits"].append(("unread", {"unread": count}, [room(role, pid)]))
    q["unread"] = set()


@event.listens_for(db.session, "after_commit")
def _send_queued(session):
    q = session.info.pop(_KEY, None)
    if not q or socketio.server is None:
        return
    actor = q["actor"]
    for student_id, mentor_id in q["states"]:
        rooms = [room(r, i) for r, i in ((Role.STUDENT, student_id), (Role.MENTOR, mentor_id)) if r != actor]
        q["emits"].append(("chat:state", {"studentId": student_id, "mentorId": mentor_id}, rooms))
    for name, data, rooms in q["emits"]:
        for r in rooms:
            try:
                socketio.emit(name, data, to=r)
            except Exception:  # a push must never break the request that saved the data
                if has_app_context():
                    current_app.logger.exception("Socket.IO emit failed")


@event.listens_for(db.session, "after_rollback")
@event.listens_for(db.session, "after_soft_rollback")
def _drop_queued(session, *_):
    session.info.pop(_KEY, None)


# ---------------------------------------------------------------- connection handlers

@socketio.on("connect")
def _on_connect(auth=None):
    from auth_utils import user_from_token
    from routes.common import mark_delivered

    token = auth.get("token") if isinstance(auth, dict) else None
    user, err = user_from_token(token)
    if err or user.role not in (Role.STUDENT, Role.MENTOR):
        db.session.rollback()
        raise ConnectionRefusedError(err or "Live chat is for students and mentors")
    pid = user.student.student_id if user.role == Role.STUDENT and user.student else (
        user.mentor.mentor_id if user.role == Role.MENTOR and user.mentor else None
    )
    if pid is None:
        raise ConnectionRefusedError("Profile not found")
    _clients[request.sid] = (user.role, pid)
    join_room(room(user.role, pid))
    g.socket_role = user.role
    # The app is now online: everything waiting for this user is delivered, and the badge is set.
    mark_delivered(user.role, **({"student_id": pid} if user.role == Role.STUDENT else {"mentor_id": pid}))
    queue_unread(user.role, pid)
    db.session.commit()


@socketio.on("disconnect")
def _on_disconnect(*_):
    _clients.pop(request.sid, None)


@socketio.on("seen")
def _on_seen(data):
    """{ ids: [...], read: bool }: the browser received these messages (and showed them, if read)."""
    from routes.common import mark_delivered, mark_read

    client = _clients.get(request.sid)
    if not client or not isinstance(data, dict):
        return
    ids = [i for i in data.get("ids") or [] if isinstance(i, int) and not isinstance(i, bool)][:500]
    if not ids:
        return
    role, pid = client
    g.socket_role = role
    mine = {"student_id": pid} if role == Role.STUDENT else {"mentor_id": pid}
    if data.get("read") is True:
        mark_read(role, mine.get("student_id"), mine.get("mentor_id"), ids=ids)
    else:
        mark_delivered(role, ids=ids, **mine)
    db.session.commit()


def connected_clients():
    """Number of open connections (for tests and diagnostics)."""
    return len(_clients)
