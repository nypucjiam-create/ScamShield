"""Admin analytics: aggregates only, filters, per-user summary and an audited CSV export."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.models import AuditLog
from tests.conftest import make_admin, register

PHISH = "Ваша карта заблокирована! Срочно подтвердите данные: http://kaspi-bank.top/verify"


async def test_insights_summary_and_export_hold_no_scan_content(make_client):
    user, admin = make_client(), make_client()
    u = await register(user)
    assert (await user.post("/api/v1/scans/message", json={"text": PHISH})).status_code in (200, 201)
    a = await register(admin)
    await make_admin(a["id"])

    # Hidden from ordinary users, like the rest of the admin surface.
    for path in ("/admin/insights", f"/admin/users/{u['id']}/summary", "/admin/users-export.csv"):
        assert (await user.get(f"/api/v1{path}")).status_code == 404

    ins = await admin.get("/api/v1/admin/insights")
    assert ins.status_code == 200, ins.text
    body = ins.json()
    assert body["audience"]["total"] == 2
    assert body["plans"]["free"] == 2
    assert len(body["growth"]) == 12 and body["growth"][-1]["users"] == 2
    assert len(body["heatmap"]) == 7 and all(len(row) == 24 for row in body["heatmap"])
    assert sum(map(sum, body["heatmap"])) == 1
    assert body["scan_types"][0]["type"] == "message" and body["scan_types"][0]["total"] == 1

    summary = await admin.get(f"/api/v1/admin/users/{u['id']}/summary")
    assert summary.status_code == 200, summary.text
    s = summary.json()
    assert s["scans"]["total"] == 1 and s["scans"]["by_type"] == {"message": 1}
    assert len(s["scans"]["weekly"]) == 12 and s["scans"]["weekly"][-1]["scans"] == 1
    assert s["plan"]["code"] == "free" and s["active_sessions"] >= 1
    assert (await admin.get(f"/api/v1/admin/users/{uuid.uuid4()}/summary")).status_code == 404

    # Filters on the list: synthetic vs real accounts, active vs disabled.
    real = (await admin.get("/api/v1/admin/users", params={"kind": "real"})).json()
    assert real["total"] == 2 and all("plan" in i for i in real["items"])
    assert (await admin.get("/api/v1/admin/users", params={"kind": "demo"})).json()["total"] == 0
    assert (await admin.get("/api/v1/admin/users", params={"status": "disabled"})).json()["total"] == 0

    csv = await admin.get("/api/v1/admin/users-export.csv", params={"q": u["email"]})
    assert csv.status_code == 200
    assert csv.headers["content-type"].startswith("text/csv")
    assert "attachment" in csv.headers["content-disposition"]
    lines = csv.text.lstrip("﻿").strip().splitlines()
    assert len(lines) == 2 and lines[1].startswith(u["email"])

    blob = ins.text + summary.text + csv.text
    assert "kaspi-bank.top" not in blob and "заблокирована" not in blob

    async with get_sessionmaker()() as db:
        actions = set(
            (
                await db.execute(select(AuditLog.action).where(AuditLog.actor_user_id == uuid.UUID(a["id"])))
            ).scalars()
        )
    assert "admin.users_exported" in actions
