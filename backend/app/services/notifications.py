import os
import smtplib
import logging
from email.message import EmailMessage


logger = logging.getLogger(__name__)


def send_email(recipient: str, subject: str, body: str) -> bool:
    """Send a message when SMTP is configured; report delivery failures."""
    smtp_host = os.getenv("SMTP_HOST")
    try:
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError:
        logger.error("Email notification skipped: SMTP_PORT is invalid.")
        return False
    smtp_username = os.getenv("SMTP_USERNAME")
    smtp_password = os.getenv("SMTP_PASSWORD")
    sender_email = os.getenv("SMTP_FROM_EMAIL", smtp_username or "")

    if not all([recipient, smtp_host, smtp_username, smtp_password, sender_email]):
        logger.info("Email notification skipped: SMTP settings are incomplete.")
        return False

    try:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = sender_email
        message["To"] = recipient
        message.set_content(body)
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_username, smtp_password)
            server.send_message(message)
        return True
    except (OSError, smtplib.SMTPException, ValueError) as exc:
        logger.warning("Email notification failed: %s", exc)
        return False


def send_admin_email(subject: str, body: str) -> bool:
    """Send an email notification to the configured admin."""
    admin_email = os.getenv("ADMIN_EMAIL")
    if not admin_email:
        logger.info("Admin email notification skipped: ADMIN_EMAIL is missing.")
        return False
    return send_email(admin_email, subject, body)