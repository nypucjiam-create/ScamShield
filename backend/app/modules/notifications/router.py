"""/api/v1/notifications - in-app notifications for the current user."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Principal, require_user
from app.core.errors import AppError
from app.core.timeutil import now_utc
from app.models import Notification

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _out(n: Notification) -> dict[str, Any]:
    return {
        "id": str(n.id),
        "type": n.type,
        "severity": n.severity,
        "title_key": n.title_key,
        "params": n.params,
        "link": n.link,
        "created_at": n.created_at,
        "read_at": n.read_at,
    }


@router.get("")
async def list_notifications(
    unread: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    assert principal.user is not None
    q = select(Notification).where(Notification.user_id == principal.user.id)
    if unread:
        q = q.where(Notification.read_at.is_(None))
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    unread_count = (
        await db.execute(
            select(func.count()).where(
                Notification.user_id == principal.user.id, Notification.read_at.is_(None)
            )
        )
    ).scalar_one()
    rows = (
        (
            await db.execute(
                q.order_by(Notification.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [_out(n) for n in rows],
        "total": total,
        "unread": unread_count,
        "page": page,
        "page_size": page_size,
    }


@router.post("/{notification_id}/read")
async def mark_read(
    notification_id: uuid.UUID,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    assert principal.user is not None
    n = await db.get(Notification, notification_id)
    if n is None or n.user_id != principal.user.id:
        raise AppError(404, "not_found", "notification not found")
    if n.read_at is None:
        n.read_at = now_utc()
        await db.commit()
    return _out(n)


@router.post("/read-all")
async def mark_all_read(
    principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, int]:
    assert principal.user is not None
    res = await db.execute(
        update(Notification)
        .where(Notification.user_id == principal.user.id, Notification.read_at.is_(None))
        .values(read_at=now_utc())
    )
    await db.commit()
    return {"updated": res.rowcount or 0}
