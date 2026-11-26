"""Website scanner page analysis (no network: SafeNet is stubbed) and the notifications API."""

from __future__ import annotations

import types

from app.risk.engine import Analysis
from app.scanners import website_scanner as ws
from app.scanners.safenet import BlockedTarget, SafeResponse
from tests.conftest import register

PHISH_HTML = b"""<!doctype html><html><head><title>Kaspi Bank - Login</title><script></script></head>
<body><form action="/steal" method="POST"><input type="password" name="pw">
<input name="card_number" autocomplete="cc-number"><input name="cvv"></form><iframe></iframe></body></html>"""


def _codes(a: Analysis) -> set[str]:
    return {f.code for f in a.findings}


def test_analyze_page_flags_lookalike_login_and_card_form():
    a = Analysis()
    chain = [
        {"url": "http://short.example.org/x", "status": 302},
        {"url": "http://kaspi-login.top/", "status": 200},
    ]
    ws.analyze_page(
        a,
        "http://kaspi-login.top/",
        200,
        {"content-type": "text/html; charset=utf-8"},
        PHISH_HTML,
        chain,
        None,
        True,
    )
    codes = _codes(a)
    assert {
        "web_redirect_offdomain",
        "web_missing_security_headers",
        "web_brand_title_mismatch",
        "web_password_form_http",
        "web_password_form_lookalike",
        "web_card_form",
    } <= codes
    page = a.artifacts["page"]
    assert page["forms"] == 1 and page["password_inputs"] == 1 and page["card_inputs"] >= 1
    assert page["scripts"] == 1 and page["iframes"] == 1 and page["title"].startswith("Kaspi")
    assert a.artifacts["http"]["redirects"] == 1


def test_analyze_page_non_html_and_bad_charset():
    a = Analysis()
    ws.analyze_page(
        a, "https://example.com/f.pdf", 200, {"content-type": "application/pdf"}, b"%PDF-1.7", [], None, False
    )
    assert a.artifacts["content_type"] == "application/pdf" and "page" not in a.artifacts

    b = Analysis()
    headers = {h: "x" for h in ws.SECURITY_HEADERS} | {"content-type": "text/html; charset=no-such-codec"}
    ws.analyze_page(
        b, "https://example.com/", 200, headers, b"<html><title>Hello</title></html>", [], None, False
    )
    assert b.artifacts["page"]["title"] == "Hello" and not _codes(b)


def _fake_url(monkeypatch, scheme: str = "https") -> None:
    async def fake_analyze_url(raw: str, *, network: bool = True):  # noqa: ARG001
        p = types.SimpleNamespace(
            scheme=scheme, host="kaspi-login.top", normalized=f"{scheme}://kaspi-login.top/"
        )
        return Analysis(limitations=["page_content_not_fetched"]), p

    monkeypatch.setattr(ws, "analyze_url", fake_analyze_url)
    monkeypatch.setattr(ws, "get_settings", lambda: types.SimpleNamespace(scan_network_enabled=True))


async def test_analyze_website_fetches_once_through_safenet(monkeypatch):
    _fake_url(monkeypatch)
    calls: list[str] = []

    async def fake_get(url: str) -> SafeResponse:
        calls.append(url)
        return SafeResponse(url=url, status=200, headers={"content-type": "text/html"}, body=PHISH_HTML)

    monkeypatch.setattr(ws, "safe_get", fake_get)
    a = await ws.analyze_website("kaspi-login.top")
    assert calls == ["https://kaspi-login.top/"]
    assert "website_passive_only" in a.limitations and "page_content_not_fetched" not in a.limitations
    assert any(s["name"] == "http_fetch" and s["status"] == "ok" for s in a.data_sources)
    assert "web_brand_title_mismatch" in _codes(a)


async def test_analyze_website_blocked_target_and_network_errors(monkeypatch):
    _fake_url(monkeypatch)

    async def blocked(url: str) -> SafeResponse:
        raise BlockedTarget("private_ip")

    monkeypatch.setattr(ws, "safe_get", blocked)
    a = await ws.analyze_website("kaspi-login.top")
    assert "website_unreachable" in a.limitations
    assert any(s.get("detail") == "blocked: private_ip" for s in a.data_sources)

    async def broken(url: str) -> SafeResponse:
        raise OSError("connection reset")

    monkeypatch.setattr(ws, "safe_get", broken)
    b = await ws.analyze_website("kaspi-login.top")
    assert "website_unreachable" in b.limitations


async def test_analyze_website_offline_and_non_http(monkeypatch):
    _fake_url(monkeypatch)
    a = await ws.analyze_website("kaspi-login.top", network=False)
    assert {"network_checks_disabled", "page_content_not_fetched"} <= set(a.limitations)

    _fake_url(monkeypatch, scheme="ftp")
    b = await ws.analyze_website("ftp://kaspi-login.top")
    assert any(s["status"] == "not_applicable" for s in b.data_sources)


OTP_SMS = "Служба безопасности Kaspi. Срочно продиктуйте код из SMS, иначе карта будет заблокирована."


async def test_notifications_list_read_and_isolation(make_client):
    a, b = make_client(), make_client()
    await register(a)
    await register(b)
    for _ in range(2):
        assert (await a.post("/api/v1/scans/message", json={"text": OTP_SMS})).status_code == 200

    body = (await a.get("/api/v1/notifications")).json()
    assert body["total"] == 2 and body["unread"] == 2
    first = body["items"][0]
    assert first["type"] == "high_risk_scan" and first["read_at"] is None

    # another user can neither see nor mark it
    assert (await b.get("/api/v1/notifications")).json()["total"] == 0
    assert (await b.post(f"/api/v1/notifications/{first['id']}/read")).status_code == 404

    r = await a.post(f"/api/v1/notifications/{first['id']}/read")
    assert r.status_code == 200 and r.json()["read_at"] is not None
    assert (await a.post(f"/api/v1/notifications/{first['id']}/read")).status_code == 200  # idempotent
    unread = (await a.get("/api/v1/notifications?unread=true")).json()
    assert unread["total"] == 1 and unread["unread"] == 1

    assert (await a.post("/api/v1/notifications/read-all")).json() == {"updated": 1}
    assert (await a.get("/api/v1/notifications")).json()["unread"] == 0
    paged = (await a.get("/api/v1/notifications?page=2&page_size=1")).json()
    assert len(paged["items"]) == 1 and paged["page"] == 2
