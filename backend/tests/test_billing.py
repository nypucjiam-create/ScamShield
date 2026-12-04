"""Sandbox billing: checkout -> signed webhook -> Pro, idempotency, signature checks, cancel, period end."""

from __future__ import annotations

import json
import time
import uuid
from datetime import timedelta

from sqlalchemy import func, select

from app.core.db import get_sessionmaker
from app.core.security import utcnow
from app.models import Payment, PaymentEvent, Subscription
from app.modules.billing.provider import SIGNATURE_HEADER, SandboxProvider
from tests.conftest import register

PROV = SandboxProvider()


async def _checkout(client, plan="pro", **extra):
    r = await client.post("/api/v1/billing/checkout", json={"plan": plan, **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def test_plans_public_in_kzt(client):
    r = await client.get("/api/v1/billing/plans")
    assert r.status_code == 200
    by = {p["code"]: p for p in r.json()}
    assert (
        by["free"]["price_kzt"] == 0
        and by["pro"]["price_kzt"] == 2990
        and by["business"]["price_kzt"] == 19990
    )
    assert all(p["currency"] == "KZT" for p in by.values())


async def test_sandbox_payment_upgrades_to_pro_and_raises_limit(client):
    await register(client)
    sub = (await client.get("/api/v1/billing/subscription")).json()
    assert sub["plan"]["code"] == "free" and sub["usage"]["daily_limit"] == 5
    co = await _checkout(client)
    assert co["sandbox"] is True and co["amount_kzt"] == 2990 and co["status"] == "pending"
    view = (await client.get(f"/api/v1/sandbox-pay/sessions/{co['session_id']}")).json()
    assert view["plan"] == "pro" and "card" not in json.dumps(view).lower()
    r = await client.post(
        f"/api/v1/sandbox-pay/sessions/{co['session_id']}/complete", json={"outcome": "success"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "succeeded"
    sub = (await client.get("/api/v1/billing/subscription")).json()
    assert sub["plan"]["code"] == "pro" and sub["usage"]["daily_limit"] == 100
    me = (await client.get("/api/v1/auth/me")).json()
    assert "pro_user" in me["user"]["roles"]
    r = await client.post("/api/v1/scans/website", json={"url": "https://kaspi.kz"})
    assert r.status_code != 403
    pays = (await client.get("/api/v1/billing/payments")).json()
    assert pays[0]["status"] == "succeeded" and pays[0]["amount_kzt"] == 2990


async def test_duplicate_webhook_is_noop(client):
    await register(client)
    co = await _checkout(client)
    raw = PROV.build_event(co["session_id"], "success")
    headers = {SIGNATURE_HEADER: PROV.sign(raw), "content-type": "application/json"}
    r1 = await client.post("/api/v1/billing/webhooks/sandbox", content=raw, headers=headers)
    assert r1.status_code == 200 and r1.json()["status"] == "processed"
    r2 = await client.post("/api/v1/billing/webhooks/sandbox", content=raw, headers=headers)
    assert r2.status_code == 200 and r2.json()["status"] == "duplicate"
    async with get_sessionmaker()() as db:
        pay = (
            await db.execute(select(Payment).where(Payment.provider_payment_id == co["session_id"]))
        ).scalar_one()
        subs = (
            await db.execute(
                select(func.count()).select_from(Subscription).where(Subscription.user_id == pay.user_id)
            )
        ).scalar_one()
        events = (
            await db.execute(
                select(func.count()).select_from(PaymentEvent).where(PaymentEvent.payment_id == pay.id)
            )
        ).scalar_one()
    assert subs == 1 and events == 1
    raw2 = PROV.build_event(co["session_id"], "failure")
    r3 = await client.post(
        "/api/v1/billing/webhooks/sandbox", content=raw2, headers={SIGNATURE_HEADER: PROV.sign(raw2)}
    )
    assert r3.json()["status"] == "ignored"
    assert (await client.get("/api/v1/billing/subscription")).json()["plan"]["code"] == "pro"


async def test_webhook_signature_rejections(client):
    await register(client)
    co = await _checkout(client)
    raw = PROV.build_event(co["session_id"], "success")
    bad = await client.post(
        "/api/v1/billing/webhooks/sandbox", content=raw, headers={SIGNATURE_HEADER: "t=1,v1=00"}
    )
    assert bad.status_code == 400 and bad.json()["code"] == "invalid_signature"
    old = await client.post(
        "/api/v1/billing/webhooks/sandbox",
        content=raw,
        headers={SIGNATURE_HEADER: PROV.sign(raw, ts=int(time.time()) - 3600)},
    )
    assert old.status_code == 400
    tampered = raw.replace(b"payment.succeeded", b"payment.failed")
    t = await client.post(
        "/api/v1/billing/webhooks/sandbox", content=tampered, headers={SIGNATURE_HEADER: PROV.sign(raw)}
    )
    assert t.status_code == 400
    missing = await client.post("/api/v1/billing/webhooks/sandbox", content=raw)
    assert missing.status_code == 400
    assert (await client.get("/api/v1/billing/subscription")).json()["plan"]["code"] == "free"


async def test_failed_payment_keeps_free(client):
    await register(client)
    co = await _checkout(client)
    r = await client.post(
        f"/api/v1/sandbox-pay/sessions/{co['session_id']}/complete", json={"outcome": "failure"}
    )
    assert r.json()["status"] == "failed"
    assert (await client.get("/api/v1/billing/subscription")).json()["plan"]["code"] == "free"
    again = await client.post(
        f"/api/v1/sandbox-pay/sessions/{co['session_id']}/complete", json={"outcome": "success"}
    )
    assert again.status_code == 409


async def test_checkout_idempotency_key_and_validation(client):
    await register(client)
    h = {"Idempotency-Key": "abc-123"}
    r1 = await client.post("/api/v1/billing/checkout", json={"plan": "pro"}, headers=h)
    r2 = await client.post("/api/v1/billing/checkout", json={"plan": "pro"}, headers=h)
    assert r1.json()["payment_id"] == r2.json()["payment_id"]
    assert (await client.post("/api/v1/billing/checkout", json={"plan": "free"})).status_code == 422
    r = await client.post("/api/v1/billing/checkout", json={"plan": "business"})
    assert r.status_code == 422 and r.json()["code"] == "organization_required"
    r = await client.post(
        "/api/v1/billing/checkout", json={"plan": "business", "organization_id": str(uuid.uuid4())}
    )
    assert r.status_code == 404


async def test_sandbox_session_of_other_user_is_404(make_client):
    a, b = make_client(), make_client()
    await register(a)
    await register(b)
    co = await _checkout(a)
    assert (await b.get(f"/api/v1/sandbox-pay/sessions/{co['session_id']}")).status_code == 404
    r = await b.post(f"/api/v1/sandbox-pay/sessions/{co['session_id']}/complete", json={"outcome": "success"})
    assert r.status_code == 404
    await a.aclose()
    await b.aclose()


async def test_cancel_at_period_end_then_expire(client):
    from app.modules.billing.service import process_period_ends

    await register(client)
    co = await _checkout(client)
    await client.post(
        f"/api/v1/sandbox-pay/sessions/{co['session_id']}/complete", json={"outcome": "success"}
    )
    r = await client.post("/api/v1/billing/subscription/cancel", json={})
    assert r.status_code == 200 and r.json()["subscription"]["cancel_at_period_end"] is True
    assert r.json()["plan"]["code"] == "pro"
    async with get_sessionmaker()() as db:
        pay = (
            await db.execute(select(Payment).where(Payment.provider_payment_id == co["session_id"]))
        ).scalar_one()
        sub = await db.get(Subscription, pay.subscription_id)
        sub.current_period_end = utcnow() - timedelta(minutes=1)
        await db.commit()
        assert await process_period_ends(db) == 1
        await db.commit()
    assert (await client.get("/api/v1/billing/subscription")).json()["plan"]["code"] == "free"
    me = (await client.get("/api/v1/auth/me")).json()
    assert "pro_user" not in me["user"]["roles"]


async def test_unpaid_period_goes_past_due_then_expires(client):
    from app.modules.billing.service import process_period_ends

    await register(client)
    co = await _checkout(client)
    await client.post(
        f"/api/v1/sandbox-pay/sessions/{co['session_id']}/complete", json={"outcome": "success"}
    )
    async with get_sessionmaker()() as db:
        pay = (
            await db.execute(select(Payment).where(Payment.provider_payment_id == co["session_id"]))
        ).scalar_one()
        sub = await db.get(Subscription, pay.subscription_id)
        sub.current_period_end = utcnow() - timedelta(hours=1)
        await db.commit()
        await process_period_ends(db)
        await db.commit()
        await db.refresh(sub)
        assert sub.status == "past_due"
        sub.current_period_end = utcnow() - timedelta(days=4)
        await db.commit()
        await process_period_ends(db)
        await db.commit()
        await db.refresh(sub)
        assert sub.status == "expired"


async def test_billing_requires_login_and_csrf(client, app):
    from httpx import ASGITransport, AsyncClient

    assert (await client.get("/api/v1/billing/subscription")).status_code == 401
    await register(client)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", cookies=client.cookies
    ) as raw:
        r = await raw.post("/api/v1/billing/checkout", json={"plan": "pro"})
        assert r.status_code == 403 and r.json()["code"] == "csrf_failed"


async def test_card_summary_is_checked_and_not_stored(client):
    await register(client)
    url = f"/api/v1/sandbox-pay/sessions/{(await _checkout(client))['session_id']}/complete"
    card = {"last4": "4242", "length": 16, "exp_month": 1, "exp_year": 2020}
    expired = await client.post(url, json={"outcome": "success", "card": card})
    assert expired.status_code == 422 and expired.json()["code"] == "card_expired"
    too_long = await client.post(
        url, json={"outcome": "success", "card": {**card, "length": 20, "exp_year": 2099}}
    )
    assert too_long.status_code == 422
    full_number = await client.post(
        url, json={"outcome": "success", "card": {**card, "last4": "4242424242424242"}}
    )
    assert full_number.status_code == 422
    ok = await client.post(url, json={"outcome": "success", "card": {**card, "exp_year": 2099}})
    assert ok.status_code == 200 and ok.json()["status"] == "succeeded"
    assert "4242" not in ok.text
