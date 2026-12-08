"""Shared account APIs: form options from the database, account settings and profile photos.

Name and password changes are for students and mentors (the admin account is configured on the
server). Every role can upload a profile photo. The email address cannot be changed.
"""
import os
import re
import secrets

from flask import Blueprint, current_app, g, jsonify, request, send_from_directory

from auth_utils import roles_required, user_payload
from models import ACADEMIC_LEVELS, CareerGoal, Role, Skill, db
from routes.auth import MIN_PASSWORD
from routes.common import ApiError, incoming_messages, json_body, mark_delivered, opt_str, register_error_handler

account_bp = Blueprint("account", __name__, url_prefix="/api")
register_error_handler(account_bp)

STUDENT_OR_MENTOR = (Role.STUDENT, Role.MENTOR)
AVATAR_DIR = "avatars"
AVATAR_PREFIX = f"uploads/{AVATAR_DIR}/"  # User.user_photo value; the frontend serves it from <api>/uploads/...

# Detected from the file's first bytes, never from the client's filename or content type.
IMAGE_SIGNATURES = (
    (bytes.fromhex("89504e470d0a1a0a"), "png"),
    (bytes.fromhex("ffd8ff"), "jpg"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
)


@account_bp.get("/options")
@roles_required(*STUDENT_OR_MENTOR, complete_profile=False)
def options():
    """GET /api/options -> { careerGoals[], skills[], academicLevels[] } (values for the profile/request forms)"""
    return jsonify({
        "careerGoals": [
            {"name": c.goal_name, "description": c.description} for c in CareerGoal.query.order_by(CareerGoal.id)
        ],
        "skills": [s.skill_name for s in Skill.query.order_by(Skill.id)],
        "academicLevels": list(ACADEMIC_LEVELS),
    })


@account_bp.patch("/account")
@roles_required(*STUDENT_OR_MENTOR, complete_profile=False)
def update_account():
    """PATCH /api/account { name?, emailReminders? } -> { user }

    The email address is the login id and cannot be changed; sending the current email is allowed.
    emailReminders (true/false) turns the meeting reminder emails on or off for this user.
    """
    data = json_body()
    user = g.user
    if "email" in data:
        email = data["email"]
        if not isinstance(email, str) or email.strip().lower() != user.email:
            raise ApiError("Email address cannot be changed")
    if "name" in data:
        user.name = opt_str(data, "name", "Name", 120, required=True)
    if "emailReminders" in data:
        if not isinstance(data["emailReminders"], bool):
            raise ApiError("emailReminders must be true or false")
        user.email_reminders = data["emailReminders"]
    db.session.commit()
    return jsonify({"user": user_payload(user)})


@account_bp.get("/messages/unread")
@roles_required(*STUDENT_OR_MENTOR, complete_profile=False)
def unread_messages():
    """GET /api/messages/unread -> { unread } (messages to this user not read yet, across all chats)

    Polled by the app while the user is signed in, so the sender sees two ticks (delivered)
    as soon as the recipient is online, even before they open the chat.
    """
    user = g.user
    ids = {"student_id": user.student.student_id} if user.role == Role.STUDENT and user.student else (
        {"mentor_id": user.mentor.mentor_id} if user.role == Role.MENTOR and user.mentor else None
    )
    if ids is None:
        return jsonify({"unread": 0})
    mark_delivered(user.role, **ids)
    db.session.commit()
    return jsonify({"unread": incoming_messages(user.role, **ids).filter_by(is_read=False).count()})


@account_bp.put("/account/password")
@roles_required(*STUDENT_OR_MENTOR, complete_profile=False)
def change_password():
    """PUT /api/account/password { currentPassword, newPassword } -> { message }"""
    data = json_body()
    current, new = data.get("currentPassword"), data.get("newPassword")
    if not isinstance(current, str) or not isinstance(new, str) or not current:
        raise ApiError("Enter your current and new password")
    if not g.user.check_password(current):
        raise ApiError("Current password is incorrect", 403)
    if len(new) < MIN_PASSWORD:
        raise ApiError(f"Password must be at least {MIN_PASSWORD} characters")
    if re.fullmatch(r"\s*", new) or new == current:
        raise ApiError("Choose a new password that is different from the current one")
    g.user.set_password(new)
    db.session.commit()
    return jsonify({"message": "Password updated"})


# ---------------------------------------------------------------- profile photo

def _avatar_folder():
    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], AVATAR_DIR)
    os.makedirs(folder, exist_ok=True)
    return folder


def _image_ext(head):
    for sig, ext in IMAGE_SIGNATURES:
        if head.startswith(sig):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def _delete_photo_file(user):
    """Remove the user's uploaded file (if the photo is one of ours)."""
    path = user.user_photo or ""
    if path.startswith(AVATAR_PREFIX):
        name = os.path.basename(path)
        try:
            os.remove(os.path.join(_avatar_folder(), name))
        except OSError:
            pass


@account_bp.post("/account/photo")
@roles_required(*Role.ALL, complete_profile=False)
def upload_photo():
    """POST /api/account/photo  multipart/form-data with a `photo` file (PNG, JPG, GIF or WebP) -> { user }"""
    file = request.files.get("photo")
    if not file or not file.filename:
        raise ApiError("Choose an image to upload")
    data = file.read(current_app.config["MAX_PHOTO_BYTES"] + 1)
    if not data:
        raise ApiError("The uploaded file is empty")
    if len(data) > current_app.config["MAX_PHOTO_BYTES"]:
        limit_mb = current_app.config["MAX_PHOTO_BYTES"] / (1024 * 1024)
        raise ApiError(f"Photo must be at most {limit_mb:g} MB")
    ext = _image_ext(data[:16])
    if not ext:
        raise ApiError("Photo must be a PNG, JPG, GIF or WebP image")

    user = g.user
    name = f"{user.user_id}_{secrets.token_hex(8)}.{ext}"
    with open(os.path.join(_avatar_folder(), name), "wb") as fh:
        fh.write(data)
    _delete_photo_file(user)
    user.user_photo = AVATAR_PREFIX + name
    db.session.commit()
    return jsonify({"user": user_payload(user)})


@account_bp.delete("/account/photo")
@roles_required(*Role.ALL, complete_profile=False)
def delete_photo():
    """DELETE /api/account/photo -> { user }"""
    user = g.user
    _delete_photo_file(user)
    user.user_photo = None
    db.session.commit()
    return jsonify({"user": user_payload(user)})


@account_bp.get(f"/uploads/{AVATAR_DIR}/<path:filename>")
def serve_photo(filename):
    """GET /api/uploads/avatars/:file  (public, so <img> tags can load it; names are random)"""
    return send_from_directory(_avatar_folder(), filename, max_age=86400)
