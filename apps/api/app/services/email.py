import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger("uvicorn.error")


def _send(to: str, subject: str, body: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(body)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)


async def send(to: str, subject: str, body: str) -> None:
    s = get_settings()
    if s.smtp_host:
        try:
            await asyncio.to_thread(_send, to, subject, body)
        except (OSError, smtplib.SMTPException):
            log.exception("Email delivery failed")
    elif not s.production:
        log.warning("SMTP not configured. Email to %s: %s\n%s", to, subject, body)
    else:
        log.error("SMTP_HOST is not set; email '%s' was not sent", subject)
