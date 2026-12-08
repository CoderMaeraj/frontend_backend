"""Email notifications: meeting reminders a day and an hour before each booked meeting.

Reminders go to the student and the mentor of every BOOKED meeting of an active mentorship:
  * day reminder  - once the meeting is 24 hours or less away (and more than an hour away);
  * hour reminder - once the meeting is 1 hour or less away (and has not started yet).
A meeting booked less than an hour ahead only gets the hour reminder. Each reminder is sent once:
`reminder_day_sent_at` / `reminder_hour_sent_at` are claimed with an atomic UPDATE before sending,
so several server processes (or the CLI and the server) never send the same reminder twice.

Delivery: SMTP when MAIL_SERVER is set (config.py), otherwise the email is only logged. Every email
is also kept in app.extensions["mail_outbox"] while TESTING, for the tests.

Running the checks: the server starts a background thread on its first request (so CLI commands and
the reloader's parent process do not), or run `flask --app app send-reminders` from cron/Task Scheduler.
"""
import html
import smtplib
import threading
from datetime import timedelta, timezone
from email.message import EmailMessage
from email.utils import make_msgid

from flask import current_app
from sqlalchemy import update

from models import AccountStatus, Mentorship, MentorshipSessionHistory, MentorshipStatus, SessionStatus, db
from routes.common import IST, fmt_day_date, fmt_range, meeting_window, now_ist


DAY_BEFORE = timedelta(hours=24)
HOUR_BEFORE = timedelta(hours=1)


# ---------------------------------------------------------------- sending email

def send_email(to, subject, text, html_body=None):
    """Send one email. Returns True when it was handed to the SMTP server (or logged in console mode)."""
    cfg = current_app.config
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["MAIL_FROM"]
    msg["To"] = to
    msg["Message-ID"] = make_msgid(domain="mentorconnect")
    msg.set_content(text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    if current_app.testing:
        current_app.extensions.setdefault("mail_outbox", []).append(msg)
    if not cfg.get("MAIL_SERVER"):
        current_app.logger.warning("Email not sent (MAIL_SERVER is not set) to %s: %s\n%s", to, subject, text)
        return True

    try:
        smtp_cls = smtplib.SMTP_SSL if cfg["MAIL_USE_SSL"] else smtplib.SMTP
        with smtp_cls(cfg["MAIL_SERVER"], cfg["MAIL_PORT"], timeout=cfg["MAIL_TIMEOUT"]) as smtp:
            if cfg["MAIL_USE_TLS"] and not cfg["MAIL_USE_SSL"]:
                smtp.starttls()
            if cfg.get("MAIL_USERNAME"):
                smtp.login(cfg["MAIL_USERNAME"], cfg["MAIL_PASSWORD"])
            smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as e:
        current_app.logger.warning("Could not send email to %s (%s): %s", to, subject, e)
        return False


# ---------------------------------------------------------------- reminder content

def _reminder_email(kind, meeting, recipient, other, link_path, now):
    """(subject, text, html) for one recipient. kind is 'day' or 'hour'."""
    start, _ = meeting_window(meeting)
    when_date = fmt_day_date(meeting.session_date)
    when_time = f"{fmt_range(meeting.start_time, meeting.end_time)} IST"
    if kind == "hour":
        minutes = max(1, round((start - now).total_seconds() / 60))
        soon = "in about an hour" if minutes >= 55 else f"in {minutes} minutes"
        subject = f"Starting soon: your mentoring session with {other.name} at {when_time}"
    else:
        soon = "tomorrow" if meeting.session_date == (now + timedelta(days=1)).date() else "today"
        subject = f"Reminder: your mentoring session with {other.name} is {soon}"
    url = f"{current_app.config['FRONTEND_URL']}{link_path}"
    link = meeting.google_meet_link
    first = recipient.name.split()[0] if recipient.name.strip() else "there"

    lines = [
        f"Hi {first},",
        "",
        f"Your mentoring session with {other.name} is {soon}.",
        "",
        f"  Date: {when_date}",
        f"  Time: {when_time}",
        f"  Meeting link: {link}" if link else "  Meeting link: not shared yet. Check your messages on MentorConnect.",
        "",
        f"Open your conversation: {url}",
        "",
        "You can join from 10 minutes before the start.",
        "",
        "MentorConnect",
    ]
    e = html.escape
    link_html = (
        f'<a href="{e(link)}">{e(link)}</a>' if link
        else "not shared yet. Check your messages on MentorConnect."
    )
    html_body = f"""\
<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#222;line-height:1.5">
  <p>Hi {e(first)},</p>
  <p>Your mentoring session with <b>{e(other.name)}</b> is <b>{e(soon)}</b>.</p>
  <table style="border-collapse:collapse;margin:8px 0 16px">
    <tr><td style="padding:2px 12px 2px 0;color:#666">Date</td><td>{e(when_date)}</td></tr>
    <tr><td style="padding:2px 12px 2px 0;color:#666">Time</td><td>{e(when_time)}</td></tr>
    <tr><td style="padding:2px 12px 2px 0;color:#666">Meeting link</td><td>{link_html}</td></tr>
  </table>
  <p><a href="{e(url)}" style="background:#b8862b;color:#fff;padding:9px 16px;border-radius:8px;text-decoration:none">Open conversation</a></p>
  <p style="color:#666;font-size:12px">You can join from 10 minutes before the start.<br>MentorConnect</p>
</div>"""
    return subject, "\n".join(lines), html_body


# ---------------------------------------------------------------- finding and sending due reminders

def _claim(meeting_id, column, stamp):
    """Atomically mark a reminder as sent. True if this caller won it (it was not sent before)."""
    res = db.session.execute(
        update(MentorshipSessionHistory)
        .where(MentorshipSessionHistory.id == meeting_id, column.is_(None))
        .values({column.key: stamp})
    )
    db.session.commit()
    return res.rowcount == 1


def _unclaim(meeting_id, column):
    db.session.execute(
        update(MentorshipSessionHistory).where(MentorshipSessionHistory.id == meeting_id).values({column.key: None})
    )
    db.session.commit()


def _send_meeting_reminder(kind, meeting, now):
    """Email the student and the mentor (active accounts with reminders on). Returns (emails attempted, emails sent)."""
    student, mentor = meeting.student.user, meeting.mentor.user
    recipients = [
        (student, mentor, f"/student/messages?mentorship={meeting.mentorship_id}"),
        (mentor, student, f"/mentor/messages/{meeting.mentorship_id}"),
    ]
    attempted = sent = 0
    for user, other, path in recipients:
        if user.account_status != AccountStatus.ACTIVE or not user.email or not user.email_reminders:
            continue  # suspended, no address, or reminders turned off in Settings
        subject, text, html_body = _reminder_email(kind, meeting, user, other, path, now)
        attempted += 1
        sent += send_email(user.email, subject, text, html_body)
    return attempted, sent


def send_due_reminders(now=None):
    """Send every reminder that is due. `now` is an aware datetime (defaults to the current IST time).
    Returns the number of emails sent."""
    now = now or now_ist()
    stamp = now.astimezone(timezone.utc).replace(tzinfo=None)
    today = now.astimezone(IST).date()
    meetings = (
        MentorshipSessionHistory.query.join(Mentorship, MentorshipSessionHistory.mentorship_id == Mentorship.id)
        .filter(
            MentorshipSessionHistory.status == SessionStatus.BOOKED,
            Mentorship.status == MentorshipStatus.ACTIVE,
            MentorshipSessionHistory.session_date >= today,
            MentorshipSessionHistory.session_date <= today + timedelta(days=2),
            MentorshipSessionHistory.reminder_hour_sent_at.is_(None),  # the hour reminder is always the last one
        )
        .all()
    )
    day_col = MentorshipSessionHistory.reminder_day_sent_at
    hour_col = MentorshipSessionHistory.reminder_hour_sent_at
    sent = 0
    for meeting in meetings:
        start, _ = meeting_window(meeting)
        left = start - now
        if left <= timedelta(0):
            continue  # already started: too late for a reminder
        if left <= HOUR_BEFORE:
            kind, col = "hour", hour_col
        elif left <= DAY_BEFORE and meeting.reminder_day_sent_at is None:
            kind, col = "day", day_col
        else:
            continue
        if not _claim(meeting.id, col, stamp):
            continue  # another process sent it
        if kind == "hour" and meeting.reminder_day_sent_at is None:
            _claim(meeting.id, day_col, stamp)  # too late for the day reminder: never send it after this one
        attempted, count = _send_meeting_reminder(kind, meeting, now)
        if attempted and not count:
            _unclaim(meeting.id, col)  # the mail server refused every email: retry on the next check
        sent += count
    return sent


# ---------------------------------------------------------------- background checker

def start_reminder_scheduler(app):
    """Check for due reminders every REMINDER_CHECK_SECONDS in a daemon thread (once per process)."""
    if app.extensions.get("reminder_thread"):
        return
    stop = threading.Event()
    interval = max(15, app.config["REMINDER_CHECK_SECONDS"])

    def run():
        while not stop.is_set():
            try:
                with app.app_context():
                    n = send_due_reminders()
                    if n:
                        app.logger.info("Sent %d meeting reminder email(s)", n)
            except Exception:  # keep the thread alive whatever happens
                app.logger.exception("Meeting reminder check failed")
            finally:
                with app.app_context():
                    db.session.remove()
            stop.wait(interval)

    thread = threading.Thread(target=run, name="meeting-reminders", daemon=True)
    app.extensions["reminder_thread"] = (thread, stop)
    thread.start()
