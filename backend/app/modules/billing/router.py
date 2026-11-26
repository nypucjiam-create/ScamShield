"""/api/v1/billing - plans (public), subscription, checkout, cancel/resume, payment history, webhooks."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Principal, require_user
from app.core.errors import AppError
from app.models import SubscriptionPlan
from app.modules.billing import service as svc

router = APIRouter(prefix="/billing", tags=["billing"])


class CheckoutIn(BaseModel):
    plan: Literal["pro", "business"]
    organization_id: uuid.UUID | None = None


class ScopeIn(BaseModel):
    organization_id: uuid.UUID | None = None


@router.get("/plans")
async def plans(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    rows = (
        (
            await db.execute(
                select(SubscriptionPlan)
                .where(SubscriptionPlan.is_active.is_(True))
                .order_by(SubscriptionPlan.sort_order)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "code": p.code,
            "name": p.name,
            "price_kzt": p.price_kzt,
            "currency": "KZT",
            "interval": p.interval,
            "entitlements": p.entitlements,
        }
        for p in rows
    ]


@router.get("/subscription")
async def subscription(
    organization_id: uuid.UUID | None = None,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await svc.subscription_view(db, principal, organization_id or principal.org_id)


@router.post("/checkout", status_code=201)
async def checkout(
    body: CheckoutIn,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    out = await svc.create_checkout(
        db, principal, plan_code=body.plan, org_id=body.organization_id, idempotency_key=idempotency_key
    )
    await db.commit()
    return out


@router.post("/subscription/cancel")
async def cancel(
    body: ScopeIn, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    out = await svc.set_cancel(db, principal, body.organization_id, True)
    await db.commit()
    return out


@router.post("/subscription/resume")
async def resume(
    body: ScopeIn, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    out = await svc.set_cancel(db, principal, body.organization_id, False)
    await db.commit()
    return out


@router.get("/payments")
async def payments(
    organization_id: uuid.UUID | None = None,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await svc.payments_list(db, principal, organization_id)


@router.post("/webhooks/{provider}")
async def webhook(provider: str, request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Provider -> ScamShield callback. Authenticated only by HMAC signature (CSRF-exempt, no cookies)."""
    body = await request.body()
    if len(body) > 64 * 1024:
        raise AppError(413, "payload_too_large", "Webhook payload too large")
    out = await svc.process_webhook(db, provider, body, {k.lower(): v for k, v in request.headers.items()})
    await db.commit()
    return out
