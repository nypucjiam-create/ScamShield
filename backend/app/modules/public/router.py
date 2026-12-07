"""/api/v1/public - unauthenticated endpoints: brand registry (read-only) and the contact form."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Principal, get_principal
from app.core.errors import AppError
from app.core.ratelimit import get_limiter
from app.models import SupportTicket
from app.modules.support import service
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
        await service.notify_admins(db, ticket, "false_positive_report")
    await db.commit()
    return {"status": "received"}
