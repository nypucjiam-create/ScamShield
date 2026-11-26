"""Outgoing e-mail. Development uses a file outbox (backend/var/outbox) instead of a real mail server."""

from __future__ import annotations

import asyncio
import logging
import smtplib
import uuid
from email.message import EmailMessage

from app.core.config import VAR_DIR, get_settings

log = logging.getLogger("scamshield.email")


def _build(to: str, subject: str, body: str) -> EmailMessage:
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = s.email_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    return msg


def _send_sync(msg: EmailMessage) -> None:
    s = get_settings()
    if s.email_mode == "smtp" and s.smtp_host:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
        return
    outbox = VAR_DIR / "outbox"
    outbox.mkdir(parents=True, exist_ok=True)
    path = outbox / f"{uuid.uuid4().hex}.eml"
    path.write_bytes(bytes(msg))
    log.info("email written to outbox", extra={"file": path.name, "subject": msg["Subject"]})


async def send_email(to: str, subject: str, body: str) -> None:
    try:
        await asyncio.to_thread(_send_sync, _build(to, subject, body))
    except Exception:
        log.exception("failed to send email")
