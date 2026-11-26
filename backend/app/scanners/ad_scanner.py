"""Advertisement / listing scanner: text and/or screenshot (local Tesseract OCR), ad + message rules."""

from __future__ import annotations

import asyncio
import shutil

from app.core.errors import AppError
from app.core.redaction import redact
from app.risk.engine import Analysis
from app.scanners.images import load_image
from app.scanners.message_scanner import analyze_message

AD_CATEGORIES = ("marketplace", "rental", "auto", "job", "investment", "tickets", "other")
# message-pack rules that the ad pack already covers with ad-specific indicators
_OVERLAP = {
    "msg_urgency",
    "msg_move_to_messenger",
    "msg_crypto",
    "msg_advance_payment",
    "msg_investment_lure",
}


def ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False
    return shutil.which("tesseract") is not None


def _ocr(img: object) -> str:
    import pytesseract

    try:
        return pytesseract.image_to_string(img, lang="kaz+rus+eng", timeout=20)
    except pytesseract.TesseractError:
        return pytesseract.image_to_string(img, lang="eng", timeout=20)


async def analyze_ad(
    text: str | None,
    image: bytes | None,
    *,
    category: str = "other",
    price: float | None = None,
    market_price: float | None = None,
    network: bool = True,
    locale: str = "en",
) -> Analysis:
    if category not in AD_CATEGORIES:
        raise AppError(
            422, "invalid_category", "Unknown advertisement category", extra={"allowed": AD_CATEGORIES}
        )
    pieces: list[str] = []
    if text and text.strip():
        pieces.append(text.strip())
    ocr_text = ""
    ocr_status = "not_applicable"
    if image:
        img, _ = load_image(image)
        if ocr_available():
            try:
                ocr_text = (await asyncio.to_thread(_ocr, img)).strip()
                ocr_status = "ok"
            except Exception:  # noqa: BLE001 - OCR failures degrade to a limitation
                ocr_status = "error"
        else:
            ocr_status = "unavailable"
        if ocr_text:
            pieces.append(ocr_text)
    if not pieces:
        if ocr_status == "unavailable":
            raise AppError(
                422, "ocr_unavailable", "OCR is not available on this server - paste the ad text instead"
            )
        raise AppError(422, "empty_input", "Provide the advertisement text or a screenshot")
    combined = "\n".join(pieces)[:5000]
    a = await analyze_message(combined, network=network, locale=locale, pack="message", exclude=_OVERLAP)
    from app.scanners import rules

    hits = rules.match_pack("ad", combined, a)
    a.check("rules_ad", "ok", "rule", detail=f"{len(hits)} rule(s) matched")
    if image:
        a.check("ocr", ocr_status, "ocr")
        if ocr_status == "ok":
            a.limit("ocr_imperfect")
            a.artifacts["ocr_text"] = redact(ocr_text)[:2000]
        else:
            a.limit("ocr_unavailable")
    if price is not None and market_price:
        if price <= 0 or market_price <= 0:
            raise AppError(422, "invalid_price", "Prices must be positive")
        ratio = price / market_price
        a.check("price_vs_market", "ok", "rule")
        a.artifacts["price_ratio"] = round(ratio, 2)
        if ratio < 0.6:
            a.add(
                "ad_too_good_discount",
                1.0 if ratio < 0.4 else 0.7,
                price=price,
                market_price=market_price,
                ratio=round(ratio, 2),
            )
    if category == "investment":
        a.artifacts["category_note"] = "investment_license_check"
    a.artifacts["category"] = category
    return a
