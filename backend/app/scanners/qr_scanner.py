"""QR scanner: decode QR codes from an image with OpenCV. A link is checked through SafeNet, never in a browser."""

from __future__ import annotations

import re
from typing import Any

import numpy as np

from app.core.redaction import redact
from app.risk.engine import Analysis
from app.scanners.images import load_image
from app.scanners.textutil import extract_urls

_WIFI_PASS = re.compile(r"(P:)([^;]*)")


def decode_qr(img: Any) -> list[str]:
    import cv2

    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    det = cv2.QRCodeDetector()
    payloads: list[str] = []
    attempts = [arr, cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)]
    h, w = arr.shape[:2]
    if max(h, w) < 600:
        attempts.append(cv2.resize(arr, (w * 2, h * 2), interpolation=cv2.INTER_NEAREST))
    for im in attempts:
        try:
            ok, decoded, _, _ = det.detectAndDecodeMulti(im)
        except cv2.error:
            ok, decoded = False, ()
        if ok:
            payloads = [d for d in decoded if d]
        if not payloads:
            try:
                single, _, _ = det.detectAndDecode(im)
            except cv2.error:
                single = ""
            if single:
                payloads = [single]
        if payloads:
            break
    return list(dict.fromkeys(payloads))


def classify_payload(p: str) -> str:
    low = p.strip().lower()
    if low.startswith(("http://", "https://")) or (extract_urls(p) and len(p.split()) == 1):
        return "url"
    if low.startswith("wifi:"):
        return "wifi"
    if low.startswith(("tel:", "sms:", "smsto:", "mailto:")):
        return "contact"
    if low.startswith(("st0001", "000201")) or "personalacc=" in low or "bic=" in low:
        return "payment"
    if low.startswith(("bitcoin:", "ethereum:", "usdt:", "tron:")):
        return "crypto"
    if low.startswith("begin:vcard"):
        return "vcard"
    return "text"


def safe_display(p: str, kind: str) -> str:
    shown = _WIFI_PASS.sub(r"\1***", p) if kind == "wifi" else p
    return redact(shown)[:500]


async def analyze_qr(data: bytes, *, network: bool = True, locale: str = "en") -> Analysis:
    from app.scanners.message_scanner import analyze_message
    from app.scanners.url_scanner import analyze_url, looks_personal, parse_url

    img, fmt = load_image(data)
    a = Analysis()
    a.artifacts["image"] = {"format": fmt, "width": img.width, "height": img.height}
    payloads = decode_qr(img)
    if not payloads:
        a.check("qr_decode", "error", "rule", detail="no QR code found")
        a.limit("qr_not_found")
        a.artifacts["payloads"] = []
        return a
    a.check("qr_decode", "ok", "rule", detail=f"{len(payloads)} code(s)")
    if len(payloads) > 1:
        a.add("qr_multiple_codes", 1.0, count=len(payloads))
    shown: list[dict[str, Any]] = []
    for p in payloads[:3]:
        kind = classify_payload(p)
        shown.append({"type": kind, "payload": safe_display(p, kind)})
        if kind == "url":
            sub, _ = await analyze_url(p.strip(), network=network, fetch=not looks_personal(parse_url(p)))
            a.merge(sub)
            if "http" not in sub.artifacts:
                a.limit("qr_payload_not_opened")
            a.artifacts.update({k: v for k, v in sub.artifacts.items() if k not in a.artifacts})
            a.model_version = a.model_version or sub.model_version
            continue
        a.limit("qr_payload_not_opened")
        if kind == "wifi":
            a.add("qr_wifi_payload", 1.0, open_network=("t:nopass" in p.lower() or "t:;" in p.lower()))
        elif kind == "contact":
            a.add("qr_tel_sms_payload", 1.0, scheme=p.split(":", 1)[0].lower())
        elif kind in ("payment", "crypto"):
            a.add("qr_payment_payload", 1.0 if kind == "payment" else 0.8, payload_type=kind)
            if kind == "crypto":
                a.add("msg_crypto", 0.8)
        elif kind == "text" and len(p.strip()) >= 8:
            sub = await analyze_message(p[:5000], network=network, locale=locale)
            a.merge(sub)
    a.artifacts["payloads"] = shown
    return a
