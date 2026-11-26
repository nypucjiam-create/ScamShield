"""Seed data regressions."""

from __future__ import annotations

from app.cli import seed_demo
from app.core.db import get_sessionmaker
from app.core.settings_store import DEFAULTS
from app.models import SystemSetting


async def test_seeded_settings_store_plain_values(client):
    async with get_sessionmaker()() as s:
        for key, spec in DEFAULTS.items():
            row = await s.get(SystemSetting, key)
            assert row is not None and row.value == spec["value"], key


async def test_demo_accounts_can_log_in(client):
    async with get_sessionmaker()() as s:
        creds = await seed_demo(s)
        await s.commit()
    email, pw = next(iter(creds.items()))
    await client.get("/api/v1/auth/csrf")
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": pw},
        headers={"X-CSRF-Token": client.cookies.get("ss_csrf")},
    )
    assert r.status_code == 200, r.text
