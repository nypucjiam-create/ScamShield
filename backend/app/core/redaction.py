"""Redaction of sensitive data before it is stored, logged or sent to an LLM.

Masks: payment card numbers (Luhn-valid), Kazakhstan IIN/BIN (12 digits with checksum),
KZ IBANs, phone numbers, e-mail addresses and short numeric verification codes
that appear next to code-related words.
"""

from __future__ import annotations

import re

_CARD_RE = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
_IIN_RE = re.compile(r"(?<!\d)\d{12}(?!\d)")
_IBAN_RE = re.compile(r"\bKZ\d{2}[A-Z0-9]{16}\b", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\d)")
_OTP_RE = re.compile(r"(?i)((?:код|code|kod|пароль|password|otp|sms)[^\d\n]{0,25})(\d{4,8})(?!\d)")


def luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def iin_ok(iin: str) -> bool:
    """Kazakhstan IIN/BIN checksum (two-pass weighted mod 11)."""
    if len(iin) != 12 or not iin.isdigit():
        return False
    d = [int(c) for c in iin]
    w1 = list(range(1, 12))
    w2 = [3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 2]
    s = sum(a * b for a, b in zip(d[:11], w1, strict=True)) % 11
    if s == 10:
        s = sum(a * b for a, b in zip(d[:11], w2, strict=True)) % 11
        if s == 10:
            return False
    return s == d[11]


def _mask_card(m: re.Match[str]) -> str:
    raw = m.group(0)
    digits = re.sub(r"\D", "", raw)
    if 13 <= len(digits) <= 19 and luhn_ok(digits):
        return "[CARD ****" + digits[-4:] + "]"
    return raw


def _mask_iin(m: re.Match[str]) -> str:
    return "[IIN]" if iin_ok(m.group(0)) else m.group(0)


def _mask_email(m: re.Match[str]) -> str:
    value = m.group(0)
    return value[0] + "***@" + value.split("@", 1)[1]


def _mask_phone(m: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", m.group(0))
    return "[PHONE ..." + digits[-2:] + "]"


def redact(text: str | None) -> str:
    if not text:
        return ""
    out = _IBAN_RE.sub("[IBAN]", text)
    out = _CARD_RE.sub(_mask_card, out)
    out = _IIN_RE.sub(_mask_iin, out)
    out = _EMAIL_RE.sub(_mask_email, out)
    out = _PHONE_RE.sub(_mask_phone, out)
    out = _OTP_RE.sub(lambda m: m.group(1) + "[CODE]", out)
    return out


def excerpt(text: str | None, limit: int = 500) -> str:
    red = redact(text)
    return red if len(red) <= limit else red[: limit - 3] + "..."
