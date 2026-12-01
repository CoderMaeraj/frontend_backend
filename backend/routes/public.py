"""Landing-page APIs (no login) and the resources page (students and mentors)."""
from flask import Blueprint, jsonify, request

from auth_utils import roles_required
from models import AccountStatus, CareerGoal, Mentor, MentorshipSessionHistory, Role, SessionStatus, User
from routes.common import mentor_card, mentor_is_discoverable, register_error_handler

public_bp = Blueprint("public", __name__, url_prefix="/api")
register_error_handler(public_bp)

FEATURED_MENTORS = 4

# There is no resources table, so the catalogue is fixed here. `thumb` names one of the images bundled
# with the frontend (career / resume / higher / startup).
RESOURCES = [
    {"id": i, "title": title, "category": category, "type": kind, "mins": mins, "thumb": thumb}
    for i, (title, category, kind, mins, thumb) in enumerate([
        ("How to Choose the Right Career Path", "Career Planning", "Article", 6, "career"),
        ("Resume Building Guide", "Placements", "Guide", 10, "resume"),
        ("A Beginner's Guide to Higher Studies", "Higher Studies", "Guide", 12, "higher"),
        ("Entrepreneurship Basics", "Entrepreneurship", "Video", 8, "startup"),
        ("A Guide to Product Internships", "Placements", "Article", 5, "career"),
        ("Product Management Roadmap", "Career Planning", "Video", 8, "startup"),
        ("Writing a Strong SOP", "Higher Studies", "Article", 7, "resume"),
        ("Interview Preparation Checklist", "Placements", "Guide", 4, "higher"),
    ], 1)
]


def _visible_mentors():
    mentors = Mentor.query.join(User).filter(Mentor.approved.is_(True), User.account_status == AccountStatus.ACTIVE)
    return [m for m in mentors if mentor_is_discoverable(m)]


@public_bp.get("/resources")
@roles_required(Role.STUDENT, Role.MENTOR, complete_profile=False)
def list_resources():
    """GET /api/resources?category= -> resources ('All' or no category returns everything)"""
    category = (request.args.get("category") or "").strip()
    return jsonify([r for r in RESOURCES if category in ("", "All", r["category"])])


@public_bp.get("/public/stats")
def public_stats():
    """GET /api/public/stats -> { mentors, areas, sessions, feedback } (feedback is not collected: null)"""
    return jsonify({
        "mentors": len(_visible_mentors()),
        "areas": CareerGoal.query.count(),
        "sessions": MentorshipSessionHistory.query.filter_by(status=SessionStatus.COMPLETED).count(),
        "feedback": None,
    })


@public_bp.get("/public/mentors")
def featured_mentors():
    """GET /api/public/mentors -> up to 4 mentors for the landing page.

    No login is needed, so only the fields shown on the landing cards are returned.
    """
    cards = [mentor_card(m) for m in _visible_mentors()]
    cards.sort(key=lambda c: (c["available"], c["sessions"], c["experience"] or 0), reverse=True)
    fields = ("id", "name", "avatar", "title", "company", "tags", "available")
    return jsonify([{k: c[k] for k in fields} for c in cards[:FEATURED_MENTORS]])
