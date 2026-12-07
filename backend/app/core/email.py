"""Outgoing e-mail: SMTP when EMAIL_MODE=smtp (e.g. Gmail with an app password), otherwise a file outbox in backend/var/outbox."""

from __future__ import annotations

import asyncio
import logging
import smtplib
import uuid
from email.message import EmailMessage
from email.utils import formataddr

from app.core.config import VAR_DIR, get_settings

log = logging.getLogger("scamshield.email")


def _build(to: str, subject: str, body: str) -> EmailMessage:
    s = get_settings()
    msg = EmailMessage()
    sender = s.email_from
    if s.email_mode == "smtp" and s.smtp_user and sender.endswith(".local"):
        # Gmail sends only from the signed-in address; the placeholder default would be rewritten or refused.
        sender = formataddr(("ScamShield KZ", s.smtp_user))
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    return msg


def _send_sync(msg: EmailMessage) -> None:
    s = get_settings()
    if s.email_mode == "smtp" and s.smtp_host:
        # 465 is implicit TLS; 587 (Gmail's default here) upgrades with STARTTLS.
        if s.smtp_port == 465:
            client: smtplib.SMTP = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=15)
        else:
            client = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15)
        with client as smtp:
            if s.smtp_port != 465:
                smtp.starttls()
            if s.smtp_user:
                smtp.login(
                    s.smtp_user, s.smtp_password.replace(" ", "")
                )  # Google shows app passwords in groups of 4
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
