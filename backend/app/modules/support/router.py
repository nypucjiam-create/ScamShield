"""/api/v1/support - the signed-in user's own support tickets: status and the reply thread with the admins."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Principal, require_user
from app.core.errors import AppError
from app.core.ratelimit import get_limiter
from app.models import SupportTicket
from app.modules.support import service

router = APIRouter(prefix="/support", tags=["support"])


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=service.MAX_BODY)


def _out(t: SupportTicket) -> dict[str, Any]:
    return {
        "id": str(t.id),
        "topic": t.topic,
        "status": t.status,
        "created_at": t.created_at,
        "updated_at": t.updated_at,
    }


async def _own(db: AsyncSession, principal: Principal, ticket_id: uuid.UUID) -> SupportTicket:
    assert principal.user is not None
    t = await db.get(SupportTicket, ticket_id)
    if t is None or t.user_id != principal.user.id:  # someone else's ticket looks the same as a missing one
        raise AppError(404, "not_found", "ticket not found")
    return t


@router.get("/tickets")
async def my_tickets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    assert principal.user is not None
    where = SupportTicket.user_id == principal.user.id
    total = (await db.execute(select(func.count()).select_from(SupportTicket).where(where))).scalar_one()
    rows = (
        (
            await db.execute(
                select(SupportTicket)
                .where(where)
                .order_by(func.coalesce(SupportTicket.updated_at, SupportTicket.created_at).desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return {"items": [_out(t) for t in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/tickets/{ticket_id}")
async def my_ticket(
    ticket_id: uuid.UUID, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    t = await _own(db, principal, ticket_id)
    return {**_out(t), "messages": await service.thread(db, t)}


@router.post("/tickets/{ticket_id}/messages", status_code=201)
async def reply(
    ticket_id: uuid.UUID,
    body: MessageIn,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    assert principal.user is not None
    t = await _own(db, principal, ticket_id)
    if t.status == "closed":
        raise AppError(409, "ticket_closed", "This ticket is closed")
    await get_limiter().enforce(f"ticket_reply:{principal.user.id}", 30, 3600)
    text = body.body.strip()
    if not text:
        raise AppError(422, "empty_message", "Message is empty")
    service.add_message(db, t, principal.user, "user", text)
    await service.notify_admins(db, t, "ticket_user_reply")
    await db.commit()
    return {**_out(t), "messages": await service.thread(db, t)}
