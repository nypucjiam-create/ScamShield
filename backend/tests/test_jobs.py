"""Maintenance jobs: the advisory lock must be free again after every run."""

from __future__ import annotations

from sqlalchemy import text

from app import jobs
from app.core.db import get_engine


async def _lock_is_free() -> bool:
    async with get_engine().begin() as conn:
        q = text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND objid = :id")
        return (await conn.execute(q, {"id": jobs.LOCK_ID})).scalar() == 0


async def test_lock_is_released_and_jobs_run_again(monkeypatch):
    runs = []

    async def purge(_db):
        runs.append(1)
        return 0

    monkeypatch.setattr(jobs, "purge_expired", purge)
    for _ in range(3):
        await jobs.run_daily_jobs()
        assert await _lock_is_free()
    assert len(runs) == 3


async def test_second_replica_skips(monkeypatch):
    async def purge(_db):
        raise AssertionError("must not run")

    monkeypatch.setattr(jobs, "purge_expired", purge)
    async with get_engine().begin() as conn:
        await conn.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": jobs.LOCK_ID})
        await jobs.run_daily_jobs()
