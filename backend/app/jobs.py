"""Periodic maintenance: retention purge, expired reports, subscription period handling.

Runs hourly inside the API (guarded by a Postgres advisory lock so only one replica works)
and is also available as `python -m app.cli purge-expired`.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_engine, get_sessionmaker
from app.core.timeutil import now_utc
from app.models import Notification, PasswordResetToken, Report, Scan, Session

log = logging.getLogger("scamshield.jobs")
LOCK_ID = 727_001


async def purge_expired(db: AsyncSession) -> int:
    now = now_utc()
    res = await db.execute(delete(Scan).where(Scan.expires_at.is_not(None), Scan.expires_at < now))
    scans = res.rowcount or 0
    reports = (
        (await db.execute(select(Report).where(Report.expires_at.is_not(None), Report.expires_at < now)))
        .scalars()
        .all()
    )
    for rep in reports:
        try:
            Path(rep.file_path).unlink(missing_ok=True)
        except OSError:
            pass
        await db.delete(rep)
    await db.execute(delete(Notification).where(Notification.created_at < now - timedelta(days=180)))
    await db.execute(delete(Session).where(Session.expires_at < now - timedelta(days=7)))
    await db.execute(
        delete(PasswordResetToken).where(PasswordResetToken.expires_at < now - timedelta(days=1))
    )
    return int(scans)


async def run_daily_jobs() -> None:
    # The lock lives on its own connection: the session gives its connection back to the pool on
    # every commit, so a lock taken through it could be released on another one, that is, never.
    async with get_engine().begin() as lock:
        got = (await lock.execute(text("SELECT pg_try_advisory_xact_lock(:id)"), {"id": LOCK_ID})).scalar()
        if not got:
            return
        async with get_sessionmaker()() as db:
            n = await purge_expired(db)
            try:
                from app.modules.billing.service import process_period_ends

                await process_period_ends(db)
            except ImportError:
                pass
            await db.commit()
            log.info("jobs_completed", extra={"purged_scans": n})
