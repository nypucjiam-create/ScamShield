"""Billing: checkout, idempotent webhook processing, cancel/resume, period-end transitions."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import Principal, get_member_role
from app.core.errors import AppError
from app.models import Notification, OrganizationMember, Payment, PaymentEvent, Subscription, SubscriptionPlan
from app.modules.billing.entitlements import ACTIVE_STATUSES, active_subscription
from app.modules.billing.provider import get_provider
from app.modules.billing.roles import sync_org_roles, sync_user_roles

log = logging.getLogger("scamshield.billing")
PERIOD = timedelta(days=30)
GRACE = timedelta(days=3)
PAID_PLANS = ("pro", "business")


def _now() -> datetime:
    return datetime.now(UTC)


async def _plan(db: AsyncSession, code: str) -> SubscriptionPlan:
    plan = (
        await db.execute(
            select(SubscriptionPlan).where(
                SubscriptionPlan.code == code, SubscriptionPlan.is_active.is_(True)
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise AppError(404, "plan_not_found", "Plan not found")
    return plan


async def billing_subject(
    db: AsyncSession, principal: Principal, org_id: uuid.UUID | None, manage: bool = False
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    """Return (user_id, org_id) whose subscription is addressed. Managing org billing needs owner/admin."""
    if principal.user is None:
        raise AppError(401, "unauthorized", "Authentication required")
    if org_id is None:
        return principal.user.id, None
    role = await get_member_role(db, org_id, principal.user.id)
    if role is None:
        raise AppError(404, "not_found", "organization not found")
    if manage and role not in ("owner", "admin"):
        raise AppError(403, "insufficient_org_role", "Only organization owners/admins manage billing")
    return None, org_id


async def _notify_payers(
    db: AsyncSession,
    user_id: uuid.UUID | None,
    org_id: uuid.UUID | None,
    *,
    key: str,
    severity: str,
    params: dict[str, Any],
) -> None:
    targets: list[uuid.UUID] = []
    if user_id:
        targets = [user_id]
    elif org_id:
        rows = await db.execute(
            select(OrganizationMember.user_id).where(
                OrganizationMember.organization_id == org_id, OrganizationMember.role.in_(("owner", "admin"))
            )
        )
        targets = [r[0] for r in rows.all()]
    for uid in targets:
        db.add(
            Notification(
                user_id=uid,
                type="billing",
                severity=severity,
                title_key=key,
                params=params,
                link="/app/billing",
            )
        )


async def _sync(db: AsyncSession, user_id: uuid.UUID | None, org_id: uuid.UUID | None) -> None:
    if user_id:
        await sync_user_roles(db, user_id)
    if org_id:
        await sync_org_roles(db, org_id)


def _checkout_out(payment: Payment, plan: SubscriptionPlan) -> dict[str, Any]:
    base = get_settings().public_base_url.rstrip("/")
    return {
        "payment_id": str(payment.id),
        "session_id": payment.provider_payment_id,
        "status": payment.status,
        "plan": plan.code,
        "plan_name": plan.name,
        "amount_kzt": payment.amount_kzt,
        "currency": payment.currency,
        "checkout_url": f"{base}/app/billing/checkout/{payment.provider_payment_id}",
        "sandbox": True,
    }


async def create_checkout(
    db: AsyncSession,
    principal: Principal,
    *,
    plan_code: str,
    org_id: uuid.UUID | None,
    idempotency_key: str | None,
) -> dict[str, Any]:
    if principal.user is None:
        raise AppError(401, "unauthorized", "Authentication required")
    if plan_code not in PAID_PLANS:
        raise AppError(422, "invalid_plan", "Choose a paid plan; the Free plan needs no checkout")
    if plan_code == "business" and org_id is None:
        raise AppError(422, "organization_required", "Create an organization first, then buy Business for it")
    if plan_code == "pro" and org_id is not None:
        raise AppError(422, "invalid_plan", "Pro is a personal plan")
    user_id, org_id = await billing_subject(db, principal, org_id, manage=True)
    plan = await _plan(db, plan_code)
    key = (idempotency_key or "").strip()[:30] or None
    full_key = f"{principal.user.id.hex}:{key}" if key else None
    if full_key:
        existing = (
            await db.execute(select(Payment).where(Payment.idempotency_key == full_key))
        ).scalar_one_or_none()
        if existing is not None:
            return _checkout_out(existing, plan)
    current = await active_subscription(db, user_id=user_id, org_id=org_id)
    if current is not None and current.plan.code == plan_code and not current.cancel_at_period_end:
        raise AppError(409, "already_subscribed", "This plan is already active")
    payment_id = uuid.uuid4()
    provider = get_provider()
    session = provider.create_checkout(
        payment_id=str(payment_id), amount_kzt=plan.price_kzt, description=f"ScamShield KZ {plan.name}"
    )
    if current is None:
        kind = "new"
    elif current.plan.code == plan_code:
        kind = "renewal"
    else:
        kind = "upgrade"
    payment = Payment(
        id=payment_id,
        user_id=principal.user.id,
        organization_id=org_id,
        plan_id=plan.id,
        provider=provider.name,
        provider_payment_id=session["provider_payment_id"],
        idempotency_key=full_key or f"auto:{payment_id.hex}",
        amount_kzt=plan.price_kzt,
        currency="KZT",
        status="pending",
        kind=kind,
    )
    db.add(payment)
    audit(
        db,
        "billing.checkout_created",
        principal=principal,
        target_type="payment",
        target_id=payment.id,
        organization_id=org_id,
        meta={"plan": plan_code, "amount_kzt": plan.price_kzt},
    )
    await db.flush()
    return _checkout_out(payment, plan)


async def _activate(db: AsyncSession, payment: Payment) -> Subscription:
    now = _now()
    user_id = None if payment.organization_id else payment.user_id
    org_id = payment.organization_id
    current = await active_subscription(db, user_id=user_id, org_id=org_id)
    if current is not None and current.plan_id == payment.plan_id:
        start = max(now, current.current_period_end or now)
        current.current_period_end = start + PERIOD
        current.status = "active"
        current.cancel_at_period_end = False
        current.canceled_at = None
        sub = current
    else:
        if current is not None:  # upgrade: end the previous subscription immediately
            current.status = "canceled"
            current.canceled_at = now
            await db.flush()
        sub = Subscription(
            plan_id=payment.plan_id,
            user_id=user_id,
            organization_id=org_id,
            status="active",
            current_period_start=now,
            current_period_end=now + PERIOD,
        )
        db.add(sub)
        await db.flush()
    payment.subscription_id = sub.id
    await _sync(db, user_id, org_id)
    return sub


async def process_webhook(
    db: AsyncSession, provider_name: str, body: bytes, headers: dict[str, str]
) -> dict[str, Any]:
    """Verify signature, store the event once (UNIQUE provider+event id) and apply it in this transaction.

    A replayed event id returns {"status": "duplicate"} and changes nothing.
    """
    try:
        provider = get_provider(provider_name)
    except KeyError:
        raise AppError(404, "not_found", "Unknown provider") from None
    if not provider.verify_webhook(body, headers):
        raise AppError(400, "invalid_signature", "Webhook signature invalid or expired")
    try:
        event = provider.parse_event(body)
    except (ValueError, UnicodeDecodeError):
        raise AppError(400, "invalid_payload", "Malformed webhook payload") from None
    data = event.get("data") or {}
    safe_payload = {
        "type": str(event["type"])[:48],
        "provider_payment_id": str(data.get("provider_payment_id", ""))[:64],
        "failure_reason": str(data["failure_reason"])[:80] if data.get("failure_reason") else None,
    }
    inserted = (
        await db.execute(
            insert(PaymentEvent)
            .values(
                provider=provider_name,
                provider_event_id=str(event["id"])[:64],
                type=safe_payload["type"],
                payload=safe_payload,
                signature_valid=True,
            )
            .on_conflict_do_nothing(constraint="uq_payment_event")
            .returning(PaymentEvent.id)
        )
    ).scalar_one_or_none()
    if inserted is None:
        return {"status": "duplicate"}
    ev = await db.get(PaymentEvent, inserted)
    assert ev is not None
    ev.processed_at = _now()
    payment = (
        await db.execute(
            select(Payment)
            .where(
                Payment.provider == provider_name,
                Payment.provider_payment_id == safe_payload["provider_payment_id"],
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if payment is None:
        return {"status": "ignored", "reason": "unknown_payment"}
    ev.payment_id = payment.id
    if payment.status in ("succeeded", "failed", "canceled"):
        return {"status": "ignored", "reason": f"payment_already_{payment.status}"}
    plan = await db.get(SubscriptionPlan, payment.plan_id)
    assert plan is not None
    user_id = None if payment.organization_id else payment.user_id
    if safe_payload["type"] == "payment.succeeded":
        payment.status = "succeeded"
        payment.paid_at = _now()
        sub = await _activate(db, payment)
        audit(
            db,
            "billing.payment_succeeded",
            actor_user_id=payment.user_id,
            target_type="payment",
            target_id=payment.id,
            organization_id=payment.organization_id,
            meta={"plan": plan.code, "amount_kzt": payment.amount_kzt, "subscription_id": str(sub.id)},
        )
        await _notify_payers(
            db,
            user_id,
            payment.organization_id,
            key="notifications.payment_succeeded",
            severity="success",
            params={"plan": plan.name, "amount_kzt": payment.amount_kzt},
        )
        return {"status": "processed", "payment_status": "succeeded"}
    if safe_payload["type"] == "payment.failed":
        payment.status = "failed"
        payment.failure_reason = safe_payload["failure_reason"]
        audit(
            db,
            "billing.payment_failed",
            actor_user_id=payment.user_id,
            target_type="payment",
            target_id=payment.id,
            organization_id=payment.organization_id,
            meta={"plan": plan.code},
        )
        await _notify_payers(
            db,
            user_id,
            payment.organization_id,
            key="notifications.payment_failed",
            severity="warning",
            params={"plan": plan.name},
        )
        return {"status": "processed", "payment_status": "failed"}
    return {"status": "ignored", "reason": "unsupported_event"}


async def subscription_view(
    db: AsyncSession, principal: Principal, org_id: uuid.UUID | None
) -> dict[str, Any]:
    from app.modules.billing.entitlements import get_entitlements, usage_today

    user_id, org_id = await billing_subject(db, principal, org_id)
    sub = await active_subscription(db, user_id=user_id, org_id=org_id)
    scoped = Principal(kind="user", user=principal.user, org_id=org_id)
    ent = await get_entitlements(db, scoped)
    used = await usage_today(db, scoped.subject_key)
    scheduled = (
        await db.get(SubscriptionPlan, sub.scheduled_plan_id) if sub and sub.scheduled_plan_id else None
    )
    return {
        "scope": "organization" if org_id else "personal",
        "organization_id": str(org_id) if org_id else None,
        "plan": {"code": ent.plan_code, "name": ent.plan_name, "entitlements": ent.data},
        "subscription": None
        if sub is None
        else {
            "id": str(sub.id),
            "plan": sub.plan.code,
            "status": sub.status,
            "current_period_start": sub.current_period_start,
            "current_period_end": sub.current_period_end,
            "cancel_at_period_end": sub.cancel_at_period_end,
            "scheduled_plan": scheduled.code if scheduled else None,
        },
        "usage": {"scans_today": used, "daily_limit": ent.daily_scan_limit},
        "provider": get_provider().name,
    }


async def set_cancel(
    db: AsyncSession, principal: Principal, org_id: uuid.UUID | None, cancel: bool
) -> dict[str, Any]:
    """Cancel at period end (downgrade to Free then) or resume. Access stays until the period ends."""
    user_id, org_id = await billing_subject(db, principal, org_id, manage=True)
    sub = await active_subscription(db, user_id=user_id, org_id=org_id)
    if sub is None:
        raise AppError(404, "no_subscription", "No active paid subscription")
    sub.cancel_at_period_end = cancel
    sub.canceled_at = _now() if cancel else None
    audit(
        db,
        "billing.subscription_cancel_scheduled" if cancel else "billing.subscription_resumed",
        principal=principal,
        target_type="subscription",
        target_id=sub.id,
        organization_id=org_id,
        meta={
            "plan": sub.plan.code,
            "period_end": sub.current_period_end.isoformat() if sub.current_period_end else None,
        },
    )
    await db.flush()
    return await subscription_view(db, principal, org_id)


async def payments_list(
    db: AsyncSession, principal: Principal, org_id: uuid.UUID | None
) -> list[dict[str, Any]]:
    user_id, org_id = await billing_subject(db, principal, org_id, manage=True)
    q = select(Payment, SubscriptionPlan.code).join(SubscriptionPlan, Payment.plan_id == SubscriptionPlan.id)
    if org_id:
        q = q.where(Payment.organization_id == org_id)
    else:
        q = q.where(Payment.user_id == user_id, Payment.organization_id.is_(None))
    rows = (await db.execute(q.order_by(Payment.created_at.desc()).limit(100))).all()
    return [
        {
            "id": str(p.id),
            "plan": code,
            "amount_kzt": p.amount_kzt,
            "currency": p.currency,
            "status": p.status,
            "kind": p.kind,
            "provider": p.provider,
            "created_at": p.created_at,
            "paid_at": p.paid_at,
            "failure_reason": p.failure_reason,
        }
        for p, code in rows
    ]


async def process_period_ends(db: AsyncSession) -> int:
    """Daily job: subs canceled at period end expire; unpaid subs go past_due, then expire after grace.

    The sandbox has no automatic recurring charge, so renewal = a new checkout (kind=renewal).
    """
    now = _now()
    changed = 0
    subs = (
        (
            await db.execute(
                select(Subscription).where(
                    Subscription.status.in_(ACTIVE_STATUSES), Subscription.current_period_end < now
                )
            )
        )
        .scalars()
        .all()
    )
    for sub in subs:
        assert sub.current_period_end is not None
        if sub.cancel_at_period_end or (sub.status == "past_due" and sub.current_period_end + GRACE < now):
            sub.status = "expired"
            key = "notifications.subscription_expired"
        elif sub.status == "active":
            sub.status = "past_due"
            key = "notifications.subscription_past_due"
        else:
            continue
        changed += 1
        audit(
            db,
            f"billing.subscription_{sub.status}",
            target_type="subscription",
            target_id=sub.id,
            organization_id=sub.organization_id,
            meta={"plan": sub.plan.code},
        )
        await _notify_payers(
            db, sub.user_id, sub.organization_id, key=key, severity="warning", params={"plan": sub.plan.name}
        )
        await db.flush()
        await _sync(db, sub.user_id, sub.organization_id)
    return changed
