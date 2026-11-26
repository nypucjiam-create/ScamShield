"""Message (SMS / messenger / social) scanner: language heuristics, KK/RU/EN rule packs, links, ML."""

from __future__ import annotations

from app.core.errors import AppError
from app.core.settings_store import get_setting
from app.ml import inference
from app.risk.engine import Analysis
from app.scanners import rules
from app.scanners.textutil import evaluate_links, extract_urls

MAX_MESSAGE_CHARS = 5000


def validate_text(text: str, limit: int = MAX_MESSAGE_CHARS) -> str:
    t = (text or "").strip()
    if not t:
        raise AppError(422, "empty_input", "Please paste the text to check")
    if len(t) > limit:
        raise AppError(
            422, "input_too_long", f"Text is too long (max {limit} characters)", extra={"max": limit}
        )
    return t


def ml_text(text: str, a: Analysis) -> None:
    if not get_setting("ml").get("enabled", True):
        a.check("ml_text_model", "skipped", "ml")
        return
    res = inference.predict_text(text)
    if res is None:
        a.check("ml_text_model", "unavailable", "ml")
        a.limit("ml_unavailable")
        return
    prob, version = res
    a.check("ml_text_model", "ok", "ml")
    a.limit("ml_synthetic_data")
    a.artifacts["ml_text_probability"] = round(prob, 3)
    a.model_version = a.model_version or f"message:{version}"
    threshold = max(
        float(get_setting("ml").get("min_probability", 0.5)), inference.decision_threshold("message")
    )
    if prob >= threshold:
        a.add(
            "ml_text_scam",
            (prob - threshold) / (1 - threshold) if threshold < 1 else 1.0,
            source="ml",
            probability=round(prob, 3),
            model_version=version,
        )


async def analyze_message(
    text: str,
    *,
    network: bool = True,
    locale: str = "en",
    pack: str = "message",
    exclude: set[str] | None = None,
) -> Analysis:
    t = validate_text(text)
    a = Analysis()
    lang, conf = rules.detect_language(t)
    a.artifacts["language"] = lang
    a.artifacts["language_confidence"] = conf
    if conf < 0.6 or lang == "unknown":
        a.limit("language_uncertain")
    hits = rules.match_pack(pack, t, a, exclude=exclude)
    a.check(f"rules_{pack}", "ok", "rule", detail=f"{len(hits)} rule(s) matched")
    await evaluate_links(extract_urls(t), a, network=network, locale=locale)
    ml_text(t, a)
    a.artifacts["characters"] = len(t)
    return a
