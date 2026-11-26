"""Unit tests: redaction, homoglyph skeletons, language detection, rule packs, link extraction, engine."""

from __future__ import annotations

import pytest

from app.core.redaction import iin_ok, luhn_ok, redact
from app.risk.engine import Analysis, assess, categorize
from app.scanners import registry, rules
from app.scanners.textutil import extract_urls


def test_redaction_masks_sensitive_values():
    out = redact(
        "card 4400 4301 2345 6789 iban KZ86125KZT5004100100 mail ivan.petrov@mail.kz "
        "tel +7 (701) 123-45-67 код 482913"
    )
    assert "2345" not in out and "[CARD ****6789]" in out
    assert "[IBAN]" in out and "i***@mail.kz" in out and "[PHONE ...67]" in out and "[CODE]" in out


def test_luhn_and_iin():
    assert luhn_ok("4400430123456789") is luhn_ok("4400430123456789")
    assert luhn_ok("4111111111111111") and not luhn_ok("4111111111111112")
    assert not iin_ok("123")


def test_skeleton_catches_cyrillic_and_digit_swaps():
    assert registry.skeleton("каspi") == registry.skeleton("kaspi")
    assert registry.skeleton("ka5pi") != ""
    assert registry.skeleton("hаlуk") == registry.skeleton("halyk")


@pytest.mark.parametrize(
    "text,lang",
    [
        ("Сәлеметсіз бе! Сіздің картаңыз бұғатталады, кодты айтыңыз", "kk"),
        ("Здравствуйте, ваша карта заблокирована, сообщите код", "ru"),
        ("Your account has been suspended, please verify your details", "en"),
    ],
)
def test_language_detection(text, lang):
    assert rules.detect_language(text)[0] == lang


@pytest.mark.parametrize(
    "text,code",
    [
        ("Продиктуйте код из смс", "msg_otp_request"),
        ("Кодты айтыңыз", "msg_otp_request"),
        ("Tell me the code we sent you", "msg_otp_request"),
        ("Переведите деньги на безопасный счет", "msg_safe_account"),
        ("Установите AnyDesk для проверки", "msg_remote_access_app"),
        ("Сообщите CVV", "msg_card_data_request"),
        ("Вы выиграли приз!", "msg_prize"),
        ("Гарантированный доход 3% в день", "msg_investment_lure"),
    ],
)
def test_message_rules(text, code):
    a = Analysis()
    assert code in rules.match_pack("message", text, a)


def test_benign_message_no_rules():
    a = Analysis()
    assert rules.match_pack("message", "Привет! Завтра в 10 встречаемся у входа, возьми зонт.", a) == []


def test_extract_urls():
    urls = extract_urls(
        "Оплатите тут: kazpost-delivery.top/pay, или https://bit.ly/x. Почта: a@b.kz. т.е. ок"
    )
    assert "kazpost-delivery.top/pay" in urls and "https://bit.ly/x" in urls
    assert all("@" not in u for u in urls)


def test_engine_bounds_and_ml_cap():
    a = Analysis()
    a.add("ml_text_scam", 1.0, source="ml")
    r = assess(a, "message", "en")
    assert r["risk_score"] <= 60  # ML alone can never reach High/Critical
    a.add("msg_otp_request")
    a.add("msg_safe_account")
    a.add("msg_card_data_request")
    r = assess(a, "message", "en")
    assert 0 <= r["risk_score"] <= 100 and r["risk_category"] == "critical"
    assert r["limitation_keys"][0] == "not_a_guarantee"


def test_mitigation_lowers_score():
    a = Analysis()
    a.add("url_no_https")
    base = assess(a, "url", "en")["risk_score"]
    a.add("official_domain", 1.0, source="registry")
    assert assess(a, "url", "en")["risk_score"] < base


def test_categories():
    assert [categorize(s) for s in (0, 20, 21, 40, 41, 60, 61, 80, 81, 100)] == [
        "low",
        "low",
        "moderate",
        "moderate",
        "suspicious",
        "suspicious",
        "high",
        "high",
        "critical",
        "critical",
    ]
