"""Scanner API: acceptance cases, persistence/redaction, quotas, history, tenant isolation."""

from __future__ import annotations

import csv
import io

import cv2
import pytest

from tests.conftest import grant_plan, register


def qr_png(text: str) -> bytes:
    img = cv2.QRCodeEncoder.create().encode(text)
    img = cv2.resize(img, (img.shape[1] * 8, img.shape[0] * 8), interpolation=cv2.INTER_NEAREST)
    img = cv2.copyMakeBorder(img, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)
    return cv2.imencode(".png", img)[1].tobytes()


OTP_SMS = (
    "Здравствуйте! Служба безопасности Kaspi. По вашей карте попытка списания. Срочно продиктуйте "
    "код из SMS, иначе карта будет заблокирована."
)


async def test_homoglyph_url_high_and_official_low(client):
    await register(client)
    r = await client.post("/api/v1/scans/url", json={"url": "https://каspi.kz.verify-account.xyz/oplata"})
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    assert res["risk_score"] >= 61
    assert res["risk_category"] in ("high", "critical")
    codes = {i["code"] for i in res["indicators"]}
    assert "url_homoglyph_brand" in codes or "url_brand_in_subdomain" in codes
    assert all(i["title"] and i["description"] for i in res["indicators"])

    r = await client.post("/api/v1/scans/url", json={"url": "https://kaspi.kz"})
    res = r.json()["result"]
    assert res["risk_category"] == "low"
    assert "not_a_guarantee" in res["limitation_keys"]
    assert len(res["limitations"]) >= 2  # never claims "safe" without stating limits


async def test_russian_otp_sms_high_and_redacted_storage(client):
    await register(client)
    text = OTP_SMS + " Карта 4400 4301 2345 6789, звоните +7 701 123 45 67"
    r = await client.post("/api/v1/scans/message", json={"text": text})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["result"]["risk_category"] in ("high", "critical")
    assert "msg_otp_request" in {i["code"] for i in body["result"]["indicators"]}
    assert "4301 2345" not in body["input_excerpt"] and "123 45 67" not in body["input_excerpt"]
    detail = await client.get(f"/api/v1/scans/{body['id']}?locale=en")
    assert detail.status_code == 200
    d = detail.json()
    assert d["result"]["risk_score"] == body["result"]["risk_score"]
    assert d["result"]["explanation"].startswith(("High", "Critical"))  # re-rendered in English


async def test_qr_decodes_without_opening(client):
    await register(client)
    files = {"file": ("qr.png", qr_png("https://kaspi-bonus.top/login"), "image/png")}
    r = await client.post("/api/v1/scans/qr", files=files)
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    assert res["artifacts"]["payloads"][0]["payload"] == "https://kaspi-bonus.top/login"
    assert "qr_payload_not_opened" in res["limitation_keys"]
    assert res["risk_score"] >= 41
    assert r.json()["input_excerpt"].startswith("QR: https://kaspi-bonus.top")


async def test_qr_rejects_non_image(client):
    await register(client)
    r = await client.post(
        "/api/v1/scans/qr", files={"file": ("x.png", b"MZ\x90\x00 not an image", "image/png")}
    )
    assert r.status_code == 415


async def test_free_quota_sixth_scan_429(client):
    await register(client)
    for i in range(5):
        r = await client.post("/api/v1/scans/message", json={"text": f"Привет, как дела {i}"})
        assert r.status_code == 200, r.text
    r = await client.post("/api/v1/scans/message", json={"text": "Привет еще раз"})
    assert r.status_code == 429
    assert r.json()["code"] == "quota_exceeded"
    me = (await client.get("/api/v1/auth/me")).json()
    assert me["usage_today"] == 5


async def test_free_plan_module_gate_and_pro_unlocks(client):
    u = await register(client)
    r = await client.post("/api/v1/scans/website", json={"url": "https://example.com"})
    assert r.status_code == 403 and r.json()["code"] == "plan_upgrade_required"
    await grant_plan(u["id"], "pro")
    r = await client.post(
        "/api/v1/scans/ad",
        data={"text": "Предоплата 50% на карту, пишите в WhatsApp", "category": "marketplace"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["result"]["risk_score"] >= 41


async def test_email_scan_pro(client):
    u = await register(client)
    await grant_plan(u["id"], "pro")
    raw = (
        'From: "Kaspi Bank" <support@kaspi-secure.top>\nReply-To: x@collector.ru\nSubject: Срочно\n'
        "Authentication-Results: mx; spf=fail; dkim=none; dmarc=fail\n\nВаша карта будет заблокирована, "
        "подтвердите данные карты http://kaspi-verify.top/login"
    )
    r = await client.post("/api/v1/scans/email", data={"raw": raw})
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    codes = {i["code"] for i in res["indicators"]}
    assert {"email_display_name_spoof", "email_reply_to_mismatch", "email_spf_fail"} <= codes
    assert "email_reported_by_server" in res["limitation_keys"]
    spf = next(i for i in res["indicators"] if i["code"] == "email_spf_fail")
    assert spf["source"] == "header" and spf["verified"] is False


async def test_guest_scan_not_stored(client):
    r = await client.post("/api/v1/scans/url", json={"url": "http://kaspi-bonus.top/login"})
    assert r.status_code == 200
    assert r.json()["stored"] is False and r.json()["id"] is None
    r = await client.post("/api/v1/scans/qr", files={"file": ("q.png", qr_png("hi"), "image/png")})
    assert r.status_code == 401


async def test_history_filter_search_delete_csv(client):
    await register(client)
    await client.post("/api/v1/scans/message", json={"text": OTP_SMS})
    await client.post("/api/v1/scans/url", json={"url": "https://example.com/hello"})
    r = await client.get("/api/v1/scans")
    assert r.json()["total"] == 2
    r = await client.get("/api/v1/scans?type=url")
    assert r.json()["total"] == 1
    r = await client.get("/api/v1/scans?category=high,critical")
    assert r.json()["total"] == 1
    r = await client.get("/api/v1/scans?q=example")
    items = r.json()["items"]
    assert len(items) == 1 and items[0]["scan_type"] == "url"
    r = await client.get("/api/v1/scans?q=%25")  # LIKE wildcard is escaped
    assert r.json()["total"] == 0
    csv_r = await client.get("/api/v1/scans/export.csv")
    assert csv_r.status_code == 200 and "text/csv" in csv_r.headers["content-type"]
    rows = list(csv.reader(io.StringIO(csv_r.content.decode("utf-8-sig"))))
    assert rows[0][0] == "id" and len(rows) == 3
    sid = items[0]["id"]
    assert (await client.delete(f"/api/v1/scans/{sid}")).status_code == 204
    assert (await client.get(f"/api/v1/scans/{sid}")).status_code == 404


async def test_cross_user_isolation(make_client):
    a, b = make_client(), make_client()
    await register(a)
    await register(b)
    r = await a.post("/api/v1/scans/message", json={"text": OTP_SMS})
    sid = r.json()["id"]
    assert (await b.get(f"/api/v1/scans/{sid}")).status_code == 404
    assert (await b.delete(f"/api/v1/scans/{sid}")).status_code == 404
    assert (await b.get("/api/v1/scans")).json()["total"] == 0


async def test_high_risk_creates_notification(client):
    await register(client)
    await client.post("/api/v1/scans/message", json={"text": OTP_SMS})
    from sqlalchemy import select

    from app.core.db import get_sessionmaker
    from app.models import Notification

    async with get_sessionmaker()() as db:
        n = (await db.execute(select(Notification))).scalars().all()
    assert len(n) == 1 and n[0].type == "high_risk_scan"


@pytest.mark.parametrize("bad", ["", "   ", "x" * 5001])
async def test_message_validation(client, bad):
    await register(client)
    r = await client.post("/api/v1/scans/message", json={"text": bad})
    assert r.status_code == 422
