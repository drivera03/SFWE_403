"""Outgoing email over SMTP.

Configured from the environment; when SMTP_HOST is unset nothing is sent and
callers get "skipped_not_configured", so development and tests work without a
mail server. Docker Compose points this at the Mailpit container, whose inbox
is at http://localhost:8025.

    SMTP_HOST, SMTP_PORT (default 587), SMTP_USERNAME, SMTP_PASSWORD,
    SMTP_FROM (default "CLMS <no-reply@clms.local>"),
    SMTP_STARTTLS ("true" by default; "false" for a local catcher)
"""
import logging
import os
import smtplib
from email.message import EmailMessage

logger = logging.getLogger("uvicorn.error")

SENT = "sent"
SKIPPED = "skipped_not_configured"
FAILED = "failed"
NO_RECIPIENTS = "skipped_no_recipients"


def send_email(recipients: list[str], subject: str, body: str) -> str:
    """Send a plain-text email. Returns sent / skipped_* / failed; never raises."""
    recipients = [r for r in recipients if r]
    if not recipients:
        return NO_RECIPIENTS
    host = os.getenv("SMTP_HOST", "").strip()
    if not host:
        logger.info("Email not sent (SMTP_HOST not set): %s -> %s", subject, recipients)
        return SKIPPED

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.getenv("SMTP_FROM", "CLMS <no-reply@clms.local>")
    message["To"] = ", ".join(recipients)
    message.set_content(body)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as smtp:
            if os.getenv("SMTP_STARTTLS", "true").lower() == "true":
                smtp.starttls()
            username = os.getenv("SMTP_USERNAME")
            if username:
                smtp.login(username, os.getenv("SMTP_PASSWORD", ""))
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        logger.error("Email to %s failed: %s", recipients, exc)
        return FAILED
    return SENT
