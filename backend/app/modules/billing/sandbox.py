"""/api/v1/sandbox-pay - the local payment SIMULATOR behind the sandbox checkout page.

The checkout page lets a person type any card number, expiry and CVV. Only a summary reaches this
module (the last four digits, the number's length and the expiry): never the full number or the CVV,
and none of it is stored. It is checked the way a provider would refuse it (length 13-19, expiry not
in the past). "Completing" a session makes the simulator emit an HMAC-signed webhook that goes through
exactly the same verification path as a real provider would.
Disabled unless PAYMENTS_PROVIDER=sandbox.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import Principal, require_user
from app.core.errors import AppError
from app.core.security import utcnow
from app.models import Organization, Payment, SubscriptionPlan
from app.modules.billing import service as svc
from app.modules.billing.provider import SIGNATURE_HEADER, SandboxProvider, get_provider

router = APIRouter(prefix="/sandbox-pay", tags=["sandbox"])


class CardSummary(BaseModel):
    """What the page sends about a typed card. The full number and the CVV never leave the browser."""

    last4: str = Field(pattern=r"^\d{4}$")
    length: int = Field(ge=13, le=19)
    exp_month: int = Field(ge=1, le=12)
    exp_year: int = Field(ge=2000, le=2099)


class CompleteIn(BaseModel):
    outcome: Literal["success", "failure"]
    card: CardSummary | None = None


def _check_card(card: CardSummary) -> None:
    now = utcnow()
    if (card.exp_year, card.exp_month) < (now.year, now.month):
        raise AppError(422, "card_expired", "The card has expired")


def _enabled() -> SandboxProvider:
    if get_settings().payments_provider != "sandbox":
        raise AppError(404, "not_found", "Not found")
    prov = get_provider("sandbox")
    assert isinstance(prov, SandboxProvider)
    return prov


async def _own_payment(db: AsyncSession, principal: Principal, session_id: str) -> Payment:
    payment = (
        await db.execute(
            select(Payment).where(Payment.provider == "sandbox", Payment.provider_payment_id == session_id)
        )
    ).scalar_one_or_none()
    if payment is None or principal.user is None or payment.user_id != principal.user.id:
        raise AppError(404, "not_found", "checkout session not found")
    return payment


async def _view(db: AsyncSession, payment: Payment) -> dict[str, Any]:
    plan = await db.get(SubscriptionPlan, payment.plan_id)
    org = await db.get(Organization, payment.organization_id) if payment.organization_id else None
    return {
        "session_id": payment.provider_payment_id,
        "status": payment.status,
        "plan": plan.code if plan else None,
        "plan_name": plan.name if plan else None,
        "amount_kzt": payment.amount_kzt,
        "currency": payment.currency,
        "organization": {"id": str(org.id), "name": org.name} if org else None,
        "failure_reason": payment.failure_reason,
        "sandbox": True,
    }


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    _enabled()
    return await _view(db, await _own_payment(db, principal, session_id))


@router.post("/sessions/{session_id}/complete")
async def complete(
    session_id: str,
    body: CompleteIn,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prov = _enabled()
    payment = await _own_payment(db, principal, session_id)
    if payment.status != "pending":
        raise AppError(409, "session_closed", "This checkout session is already completed")
    if body.card is not None:
        _check_card(body.card)  # checked, then dropped: nothing about the card is stored
    raw = prov.build_event(payment.provider_payment_id, body.outcome)
    headers = {SIGNATURE_HEADER.lower(): prov.sign(raw)}
    result = await svc.process_webhook(db, "sandbox", raw, headers)
    await db.commit()
    await db.refresh(payment)
    return {**await _view(db, payment), "webhook": result}
