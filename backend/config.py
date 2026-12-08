import os

from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")

    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "instance", "mentorconnect.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # JWT access token lifetime (hours). "Remember me" uses the longer one.
    JWT_EXPIRES_HOURS = int(os.getenv("JWT_EXPIRES_HOURS", "24"))
    JWT_REMEMBER_EXPIRES_HOURS = int(os.getenv("JWT_REMEMBER_EXPIRES_HOURS", str(24 * 7)))

    # Profile completion is mandatory: below this %, the user only gets the profile page.
    PROFILE_COMPLETION_THRESHOLD = int(os.getenv("PROFILE_COMPLETION_THRESHOLD", "80"))

    # Frontend origins allowed to call the API.
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,https://editor.swagger.io").split(",")

    # Uploaded profile photos are stored here and served from /api/uploads/avatars/<file>.
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", os.path.join(BASE_DIR, "instance", "uploads"))
    MAX_PHOTO_BYTES = int(os.getenv("MAX_PHOTO_BYTES", str(2 * 1024 * 1024)))  # 2 MB
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # hard cap on any request body

    # Outgoing email (meeting reminders). Without MAIL_SERVER, emails are only written to the log.
    MAIL_SERVER = os.getenv("MAIL_SERVER", "")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")
    MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "true").lower() == "true"  # STARTTLS (port 587)
    MAIL_USE_SSL = os.getenv("MAIL_USE_SSL", "false").lower() == "true"  # implicit TLS (port 465)
    MAIL_FROM = os.getenv("MAIL_FROM", "MentorConnect <no-reply@mentorconnect.local>")
    MAIL_TIMEOUT = int(os.getenv("MAIL_TIMEOUT", "15"))

    # Meeting reminders: emailed to the student and the mentor a day and an hour before each booked meeting.
    # The server checks every REMINDER_CHECK_SECONDS; or run `flask --app app send-reminders` from cron.
    REMINDERS_ENABLED = os.getenv("REMINDERS_ENABLED", "true").lower() == "true"
    REMINDER_CHECK_SECONDS = int(os.getenv("REMINDER_CHECK_SECONDS", "60"))
    FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")  # links in the emails

    # Seeded admin account (created by `flask --app app seed`).
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@mentorconnect.local")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin@123")
