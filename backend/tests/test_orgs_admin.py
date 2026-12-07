"""Business workspace (tenant isolation, invitations, roles, API keys) and admin privacy/audit."""

from __future__ import annotations

import json

from sqlalchemy import func, select

from app.core.db import get_sessionmaker
from app.models import AuditLog, Scan, ScanResult
from tests.conftest import make_admin, register

PHISH = "Kaspi: ваша карта заблокирована. Сообщите код из SMS по ссылке http://kaspi-bank.top/verify"


async def _org(client, name="Acme LLP"):
    r = await client.post("/api/v1/orgs", json={"name": name, "industry": "retail"})
    assert r.status_code == 201, r.text
    return r.json()


async def _business(client, org_id):
    r = await client.post("/api/v1/billing/checkout", json={"plan": "business", "organization_id": org_id})
    assert r.status_code == 201, r.text
    done = await client.post(
        f"/api/v1/sandbox-pay/sessions/{r.json()['session_id']}/complete", json={"outcome": "success"}
    )
    assert done.json()["status"] == "succeeded"


async def test_org_create_and_free_seat_limit(client):
    await register(client)
    org = await _org(client)
    assert org["role"] == "owner"
    detail = (await client.get(f"/api/v1/orgs/{org['id']}")).json()
    assert detail["plan"]["code"] == "free" and detail["seats"] == {
        "used": 1,
        "pending_invites": 0,
        "limit": 1,
    }
    r = await client.post(f"/api/v1/orgs/{org['id']}/invitations", json={"email": "x@example.com"})
    assert r.status_code == 403 and r.json()["code"] == "seat_limit_reached"
    r = await client.post(f"/api/v1/orgs/{org['id']}/api-keys", json={"name": "ci"})
    assert r.status_code == 403 and r.json()["code"] == "plan_upgrade_required"


async def test_invite_accept_roles_and_shared_history(make_client):
    owner, member = make_client(), make_client()
    await register(owner)
    m = await register(member)
    org = await _org(owner)
    await _business(owner, org["id"])
    me = (await owner.get("/api/v1/auth/me")).json()
    assert "business_owner" in me["user"]["roles"]

    inv = await owner.post(
        f"/api/v1/orgs/{org['id']}/invitations", json={"email": m["email"], "role": "member"}
    )
    assert inv.status_code == 201, inv.text
    token = inv.json()["dev_invite_link"].rsplit("/", 1)[1]
    assert "token" not in json.dumps((await owner.get(f"/api/v1/orgs/{org['id']}/invitations")).json())

    prev = (await member.post("/api/v1/invitations/preview", json={"token": token})).json()
    assert prev["email_matches"] is True and prev["organization"]["name"] == "Acme LLP"
    acc = await member.post("/api/v1/invitations/accept", json={"token": token})
    assert acc.status_code == 200 and acc.json()["role"] == "member"
    assert (await member.post("/api/v1/invitations/accept", json={"token": token})).status_code == 404
    me_m = (await member.get("/api/v1/auth/me")).json()
    assert "business_member" in me_m["user"]["roles"]

    # member scans inside the org -> owner sees it in shared history and org stats
    h = {"X-Org-Id": org["id"]}
    r = await member.post("/api/v1/scans/message", json={"text": PHISH}, headers=h)
    assert r.status_code == 200, r.text
    hist = (await owner.get("/api/v1/scans", headers=h)).json()
    assert hist["total"] == 1
    stats = (await owner.get(f"/api/v1/orgs/{org['id']}/stats")).json()
    assert stats["totals"]["scans"] == 1
    usage = (await owner.get(f"/api/v1/orgs/{org['id']}/usage")).json()
    assert usage["today"] == 1 and usage["daily_limit"] == 1000
    # org scans do not leak into the member's personal history
    assert (await member.get("/api/v1/scans")).json()["total"] == 0

    # member cannot manage; owner promotes; member leaves
    assert (await member.get(f"/api/v1/orgs/{org['id']}/api-keys")).status_code == 403
    r = await owner.patch(f"/api/v1/orgs/{org['id']}/members/{m['id']}", json={"role": "admin"})
    assert r.status_code == 200
    assert (await member.get(f"/api/v1/orgs/{org['id']}/api-keys")).status_code == 200
    me_o = (await owner.get("/api/v1/auth/me")).json()
    r = await member.delete(f"/api/v1/orgs/{org['id']}/members/{me_o['user']['id']}")
    assert r.status_code == 409  # owner cannot be removed
    assert (await member.delete(f"/api/v1/orgs/{org['id']}/members/{m['id']}")).status_code == 204
    me_m = (await member.get("/api/v1/auth/me")).json()
    assert "business_member" not in me_m["user"]["roles"] and "business_owner" not in me_m["user"]["roles"]
    assert (await member.get(f"/api/v1/orgs/{org['id']}")).status_code == 404


async def test_invitation_email_mismatch(make_client):
    owner, other = make_client(), make_client()
    await register(owner)
    await register(other)
    org = await _org(owner)
    await _business(owner, org["id"])
    inv = (
        await owner.post(f"/api/v1/orgs/{org['id']}/invitations", json={"email": "someone@example.com"})
    ).json()
    token = inv["dev_invite_link"].rsplit("/", 1)[1]
    r = await other.post("/api/v1/invitations/accept", json={"token": token})
    assert r.status_code == 403 and r.json()["code"] == "invitation_email_mismatch"


async def test_cross_tenant_isolation_returns_404(make_client):
    a, b = make_client(), make_client()
    await register(a)
    await register(b)
    org_a = await _org(a, "Tenant A")
    await _business(a, org_a["id"])
    scan = (
        await a.post("/api/v1/scans/message", json={"text": PHISH}, headers={"X-Org-Id": org_a["id"]})
    ).json()
    oid = org_a["id"]
    for path in (
        f"/orgs/{oid}",
        f"/orgs/{oid}/members",
        f"/orgs/{oid}/stats",
        f"/orgs/{oid}/usage",
        f"/orgs/{oid}/invitations",
        f"/orgs/{oid}/api-keys",
    ):
        assert (await b.get(f"/api/v1{path}")).status_code == 404, path
    assert (await b.get("/api/v1/scans", headers={"X-Org-Id": oid})).status_code == 404
    assert (await b.get(f"/api/v1/scans/{scan['id']}")).status_code == 404
    assert (await b.delete(f"/api/v1/scans/{scan['id']}")).status_code == 404
    assert (await b.patch(f"/api/v1/orgs/{oid}", json={"name": "pwned"})).status_code == 404
    r = await b.post("/api/v1/billing/checkout", json={"plan": "business", "organization_id": oid})
    assert r.status_code == 404
    assert (await b.get("/api/v1/orgs")).json() == []


async def test_api_key_scan_rate_limit_and_revoke(client, monkeypatch):
    # The limiter uses fixed windows aligned to the clock; pin it so the burst never straddles a boundary.
    import types

    import app.core.ratelimit as rl

    frozen = (int(rl.time.time()) // 60) * 60 + 1.0
    monkeypatch.setattr(rl, "time", types.SimpleNamespace(time=lambda: frozen))
    await register(client)
    org = await _org(client)
    await _business(client, org["id"])
    r = await client.post(f"/api/v1/orgs/{org['id']}/api-keys", json={"name": "integration"})
    assert r.status_code == 201, r.text
    raw, key_id = r.json()["key"], r.json()["id"]
    assert raw.startswith("ssk_") and raw.count("_") == 2
    listed = (await client.get(f"/api/v1/orgs/{org['id']}/api-keys")).json()
    assert "key" not in listed[0] and raw not in json.dumps(listed)

    h = {"X-API-Key": raw}
    r = await client.post("/api/v1/scans/url", json={"url": "http://kaspi-bank.top/login"}, headers=h)
    assert r.status_code == 200, r.text
    async with get_sessionmaker()() as db:
        s = (
            await db.execute(select(Scan).where(Scan.id == __import__("uuid").UUID(r.json()["id"])))
        ).scalar_one()
        assert str(s.organization_id) == org["id"] and s.api_key_id is not None
    assert (await client.get("/api/v1/scans", headers={"X-Org-Id": org["id"]})).json()["total"] == 1

    # 60 requests/min per key -> the 61st within the window is throttled
    codes = []
    for _ in range(60):
        codes.append((await client.get("/api/v1/scans", headers=h)).status_code)
    assert 429 in codes

    assert (await client.delete(f"/api/v1/orgs/{org['id']}/api-keys/{key_id}")).status_code == 204
    r = await client.post("/api/v1/scans/url", json={"url": "https://example.com"}, headers=h)
    assert r.status_code == 401
    bad = await client.post(
        "/api/v1/scans/url",
        json={"url": "https://example.com"},
        headers={"X-API-Key": "ssk_deadbeef00_" + "0" * 48},
    )
    assert bad.status_code == 401


async def test_admin_cannot_read_scan_content_and_mutations_are_audited(make_client):
    user, admin = make_client(), make_client()
    await register(user)
    scan = (await user.post("/api/v1/scans/message", json={"text": PHISH})).json()
    a = await register(admin)
    await make_admin(a["id"])

    assert (await user.get("/api/v1/admin/stats")).status_code == 404  # surface hidden from non-admins
    assert (await admin.get(f"/api/v1/scans/{scan['id']}")).status_code == 404  # no content access

    responses = []
    for path in (
        "/admin/stats",
        "/admin/dashboard",
        "/admin/users",
        "/admin/orgs",
        "/admin/subscriptions",
        "/admin/payments",
        "/admin/audit-logs",
        "/admin/indicators",
        "/admin/settings",
        "/admin/models",
        "/admin/plans",
        "/admin/health",
    ):
        r = await admin.get(f"/api/v1{path}")
        assert r.status_code == 200, (path, r.text)
        responses.append(r.text)
    blob = " ".join(responses)
    assert "kaspi-bank.top" not in blob and "заблокирована" not in blob
    stats = (await admin.get("/api/v1/admin/stats")).json()
    assert stats["scans"]["total"] == 1

    users = (await admin.get("/api/v1/admin/users")).json()["items"]
    target = next(u for u in users if u["id"] != a["id"])
    mutations = [
        admin.patch(f"/api/v1/admin/users/{target['id']}", json={"is_active": False}),
        admin.patch("/api/v1/admin/indicators/url_ip_host", json={"default_weight": 0.4}),
        admin.put("/api/v1/admin/settings/risk_thresholds", json={"value": {"low": 25}}),
        admin.patch("/api/v1/admin/plans/pro", json={"entitlements": {"daily_scan_limit": 120}}),
    ]
    for coro in mutations:
        r = await coro
        assert r.status_code == 200, r.text
    bad = await admin.put("/api/v1/admin/settings/risk_thresholds", json={"value": {"low": 95}})
    assert bad.status_code == 422
    assert (await admin.patch(f"/api/v1/admin/users/{a['id']}", json={"admin": False})).status_code == 409
    # deactivated user is logged out
    assert (await user.get("/api/v1/auth/me")).status_code == 401

    async with get_sessionmaker()() as db:
        actions = set(
            (
                await db.execute(
                    select(AuditLog.action).where(AuditLog.actor_user_id == __import__("uuid").UUID(a["id"]))
                )
            ).scalars()
        )
    assert {
        "admin.user_updated",
        "admin.indicator_updated",
        "admin.setting_updated",
        "admin.plan_updated",
    } <= actions
    # restore global caches touched by this test
    await admin.put("/api/v1/admin/settings/risk_thresholds", json={"value": {"low": 20}})
    await admin.patch("/api/v1/admin/indicators/url_ip_host", json={"default_weight": 0.35})


async def test_admin_dashboard_counts_and_role_filter(make_client):
    user, admin = make_client(), make_client()
    u = await register(user)
    assert (await user.post("/api/v1/scans/message", json={"text": PHISH})).status_code in (200, 201)
    a = await register(admin)
    await make_admin(a["id"])
    assert (await user.get("/api/v1/admin/dashboard")).status_code == 404  # hidden from ordinary users

    body = (await admin.get("/api/v1/admin/dashboard", params={"days": 30})).json()
    assert body["roles"] == {"admin": 1, "user": 1}
    assert len(body["series"]) == 30
    today = body["series"][-1]
    assert (today["scans"], today["high_risk"], today["registrations"]) == (1, 1, 2)
    assert (today["payments"], today["revenue_kzt"]) == (0, 0)
    assert all(p["scans"] == 0 for p in body["series"][:-1])

    for role, expected in (("admin", a["id"]), ("user", u["id"])):
        items = (await admin.get("/api/v1/admin/users", params={"role": role})).json()["items"]
        assert [i["id"] for i in items] == [expected]


async def test_dashboard_matches_db(client):
    u = await register(client)
    await client.post("/api/v1/scans/message", json={"text": PHISH})
    await client.post("/api/v1/scans/url", json={"url": "https://kaspi.kz"})
    d = (await client.get("/api/v1/dashboard/summary")).json()
    import uuid

    async with get_sessionmaker()() as db:
        n = (
            await db.execute(select(func.count()).select_from(Scan).where(Scan.user_id == uuid.UUID(u["id"])))
        ).scalar_one()
        high = (
            await db.execute(
                select(func.count())
                .select_from(Scan)
                .join(ScanResult)
                .where(Scan.user_id == uuid.UUID(u["id"]), ScanResult.risk_category.in_(("high", "critical")))
            )
        ).scalar_one()
    assert d["totals"]["scans"] == n == 2
    assert d["totals"]["high_risk"] == high
    en = (await client.get("/api/v1/dashboard/summary?locale=en")).json()
    assert en["top_indicators"] and all(
        i["title"] and "_" not in i["title"] for i in en["top_indicators"]
    )  # human-readable catalog titles, not raw codes
    async with get_sessionmaker()() as db:
        cats = dict(
            (
                await db.execute(
                    select(ScanResult.risk_category, func.count())
                    .join(Scan)
                    .where(Scan.user_id == uuid.UUID(u["id"]))
                    .group_by(ScanResult.risk_category)
                )
            ).all()
        )
    assert {k: v for k, v in d["by_category"].items() if v} == cats
    assert sum(d["by_category"].values()) == n and d["by_type"]["message"] == 1 and d["by_type"]["url"] == 1
    assert sum(p["scans"] for p in d["series"]) == n
    assert len(d["recent"]) == 2


async def test_admin_reads_support_tickets_one_at_a_time_and_each_view_is_audited(make_client):
    from sqlalchemy import select

    from app.core.db import get_sessionmaker
    from app.models import AuditLog

    sender, user, admin = make_client(), make_client(), make_client()
    await register(user)
    a = await register(admin)
    await make_admin(a["id"])
    body = "The result for my shop looks wrong, please re-check it."
    for topic in ("false_positive", "billing"):
        r = await sender.post(
            "/api/v1/public/contact",
            json={"name": "Ann", "email": "ann@example.com", "topic": topic, "message": body},
        )
        assert r.status_code == 201

    assert (await user.get("/api/v1/admin/tickets")).status_code == 404  # hidden from non-admins

    page = (await admin.get("/api/v1/admin/tickets")).json()
    assert page["total"] == 2 and page["counts"] == {"open": 2, "in_progress": 0, "closed": 0}
    assert all("message" not in t and "email" not in t for t in page["items"])  # list: no content
    fp = (await admin.get("/api/v1/admin/tickets", params={"topic": "false_positive"})).json()["items"]
    assert len(fp) == 1

    one = (await admin.get(f"/api/v1/admin/tickets/{fp[0]['id']}")).json()
    assert one["message"] == body and one["email"] == "ann@example.com"
    r = await admin.patch(f"/api/v1/admin/tickets/{fp[0]['id']}", json={"status": "closed"})
    assert r.status_code == 200 and r.json()["status"] == "closed"
    assert (
        await admin.patch(f"/api/v1/admin/tickets/{fp[0]['id']}", json={"status": "x"})
    ).status_code == 422
    closed = (await admin.get("/api/v1/admin/tickets", params={"status": "closed"})).json()
    assert closed["total"] == 1 and closed["counts"]["closed"] == 1

    note = (await admin.get("/api/v1/notifications")).json()["items"][0]
    assert note["link"] == f"/admin#tickets/{fp[0]['id']}"

    async with get_sessionmaker()() as s:
        actions = (
            (await s.execute(select(AuditLog.action).where(AuditLog.target_id == fp[0]["id"])))
            .scalars()
            .all()
        )
    assert sorted(actions) == ["admin.ticket_status", "admin.ticket_viewed"]


async def test_ticket_thread_between_sender_and_admin_with_status_notifications(make_client):
    sender, other, admin, anon = make_client(), make_client(), make_client(), make_client()
    await register(sender)
    await register(other)
    a = await register(admin)
    await make_admin(a["id"])
    first = "Your scan flagged my shop as phishing, it is a real store."
    r = await sender.post(
        "/api/v1/public/contact",
        json={"name": "Ann", "email": "ann@example.com", "topic": "false_positive", "message": first},
    )
    assert r.status_code == 201
    await anon.post(
        "/api/v1/public/contact",
        json={"name": "Bob", "email": "bob@example.com", "topic": "false_positive", "message": first},
    )

    mine = (await sender.get("/api/v1/support/tickets")).json()
    assert mine["total"] == 1 and mine["items"][0]["status"] == "open"
    tid = mine["items"][0]["id"]
    assert (await other.get(f"/api/v1/support/tickets/{tid}")).status_code == 404  # not theirs
    assert (await other.get("/api/v1/support/tickets")).json()["total"] == 0

    # the admin sees the thread and answers; the answer takes the ticket into work
    one = (await admin.get(f"/api/v1/admin/tickets/{tid}")).json()
    assert one["can_reply"] is True and [m["body"] for m in one["messages"]] == [first]
    r = await admin.post(f"/api/v1/admin/tickets/{tid}/messages", json={"body": "We are re-checking it."})
    assert r.status_code == 201 and r.json()["status"] == "in_progress"
    note = (await sender.get("/api/v1/notifications")).json()["items"][0]
    assert note["title_key"] == "notifications.ticket_reply" and note["link"] == f"/app/support#{tid}"
    assert "re-checking" not in json.dumps(note)  # notifications never carry the text

    view = (await sender.get(f"/api/v1/support/tickets/{tid}")).json()
    assert [m["author"] for m in view["messages"]] == ["user", "admin"]
    r = await sender.post(f"/api/v1/support/tickets/{tid}/messages", json={"body": "Thanks!"})
    assert r.status_code == 201 and len(r.json()["messages"]) == 3
    keys = [n["title_key"] for n in (await admin.get("/api/v1/notifications")).json()["items"]]
    assert "notifications.ticket_user_reply" in keys
    assert (
        await other.post(f"/api/v1/support/tickets/{tid}/messages", json={"body": "x"})
    ).status_code == 404

    # closing notifies the sender, who can no longer write
    await admin.patch(f"/api/v1/admin/tickets/{tid}", json={"status": "closed"})
    note = (await sender.get("/api/v1/notifications")).json()["items"][0]
    assert note["title_key"] == "notifications.ticket_status" and note["params"]["status"] == "closed"
    assert (await sender.get("/api/v1/support/tickets")).json()["items"][0]["status"] == "closed"
    r = await sender.post(f"/api/v1/support/tickets/{tid}/messages", json={"body": "One more"})
    assert r.status_code == 409

    # a ticket sent without an account has nobody to read a reply: email only
    anon_id = (await admin.get("/api/v1/admin/tickets", params={"status": "open"})).json()["items"][0]["id"]
    assert (await admin.get(f"/api/v1/admin/tickets/{anon_id}")).json()["can_reply"] is False
    r = await admin.post(f"/api/v1/admin/tickets/{anon_id}/messages", json={"body": "Hi"})
    assert r.status_code == 409
