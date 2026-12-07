"""/api/v1/public - unauthenticated endpoints: brand registry (read-only) and the contact form."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Principal, get_principal
from app.core.errors import AppError
from app.core.ratelimit import get_limiter
from app.models import Notification, Role, SupportTicket, User, UserRole
from app.scanners import registry

router = APIRouter(prefix="/public", tags=["public"])

NOTE = {
    "en": "Official domains are compiled from public sources for impersonation checks and must be verified. "
    "ScamShield KZ is not affiliated with, endorsed by or a partner of these organisations.",
    "ru": "Официальные домены собраны из открытых источников для проверки подделок и требуют подтверждения. "
    "ScamShield KZ не аффилирован с этими организациями и не является их партнёром.",
    "kk": "Ресми домендер жалған сайттарды тексеру үшін ашық дереккөздерден жиналған және тексеруді қажет етеді. "
    "ScamShield KZ бұл ұйымдармен байланысты емес және олардың серіктесі емес.",
}


class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    topic: Literal["general", "support", "billing", "business", "false_positive", "privacy", "security"] = (
        "general"
    )
    message: str = Field(min_length=10, max_length=4000)
    website: str | None = Field(default=None, max_length=200)  # honeypot: humans leave it empty


@router.get("/brands")
async def public_brands() -> dict[str, Any]:
    items = [
        {"id": b["id"], "name": b["name"], "category": b["category"], "official_domains": b["official"]}
        for b in registry.brands()
    ]
    return {"items": items, "verified": False, "note": NOTE}


@router.post("/contact", status_code=201)
async def contact(
    body: ContactIn, principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    await get_limiter().enforce(f"contact:{principal.ip_hash}", 5, 3600)
    if body.website:
        # bot filled the honeypot: pretend success, store nothing
        return {"status": "received"}
    if body.message.lower().count("http") > 5:
        raise AppError(422, "message_rejected", "Too many links in the message")
    ticket = SupportTicket(
        user_id=principal.user_id,
        name=body.name.strip(),
        email=body.email.lower(),
        topic=body.topic,
        message=body.message.strip(),
    )
    db.add(ticket)
    if body.topic == "false_positive":
        await db.flush()
        await _notify_admins_false_positive(db, ticket)
    await db.commit()
    return {"status": "received"}


async def _notify_admins_false_positive(db: AsyncSession, ticket: SupportTicket) -> None:
    """Tell every active administrator that a false-alarm report arrived.

    Only the sender's name and a short ticket reference go into the notification: the message
    itself may describe a private scan, and admins do not get submitted content automatically.
    """
    admin_ids = (
        (
            await db.execute(
                select(User.id)
                .join(UserRole, UserRole.user_id == User.id)
                .join(Role, Role.id == UserRole.role_id)
                .where(Role.code == "admin", User.is_active.is_(True), User.deleted_at.is_(None))
            )
        )
        .scalars()
        .all()
    )
    for admin_id in admin_ids:
        db.add(
            Notification(
                user_id=admin_id,
                type="false_positive_report",
                severity="warning",
                title_key="notifications.false_positive_report",
                params={"name": ticket.name[:60], "ticket": str(ticket.id)[:8]},
                link=f"/admin#tickets/{ticket.id}",
            )
        )
