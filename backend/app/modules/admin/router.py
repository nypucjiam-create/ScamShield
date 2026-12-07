"""/api/v1/admin - platform administration.

Privacy rule: admins see accounts, billing, aggregates, configuration and audit logs, but NEVER scan
content (inputs, excerpts, artifacts, explanations) or assistant conversations. Every mutation is audited.
Support tickets were written to the team, so admins may read them, but only one at a time: the list
carries no message text, and opening a ticket is written to the audit log.
Non-admins get 404 (require_admin) so the surface is not revealed.
"""

from __future__ import annotations

import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import Principal, require_admin
from app.core.errors import AppError
from app.core.ratelimit import get_limiter
from app.core.settings_store import DEFAULTS, get_setting, key_is_known, set_cached
from app.core.timeutil import KZ_TZ, kz_today, now_utc
from app.models import (
    AuditLog,
    ModelVersion,
    Organization,
    OrganizationMember,
    Payment,
    Role,
    Scan,
    ScanResult,
    Session,
    Subscription,
    SubscriptionPlan,
    SupportTicket,
    SystemSetting,
    ThreatIndicator,
    User,
    UserRole,
)
from app.modules.admin.insights import filtered_users
from app.modules.support import service as support

router = APIRouter(prefix="/admin", tags=["admin"])
ACTIVE = ("active", "past_due")


def _page(page: int, size: int) -> tuple[int, int]:
    return (page - 1) * size, size


async def _count(db: AsyncSession, model: Any, *where: Any) -> int:
    return int((await db.execute(select(func.count()).select_from(model).where(*where))).scalar_one())


# --------------------------------------------------------------------------- stats & health
@router.get("/stats")
async def stats(_: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    midnight = now_utc().replace(hour=0, minute=0, second=0, microsecond=0)
    subs = dict(
        (
            await db.execute(
                select(SubscriptionPlan.code, func.count())
                .join(Subscription, Subscription.plan_id == SubscriptionPlan.id)
                .where(Subscription.status.in_(ACTIVE))
                .group_by(SubscriptionPlan.code)
            )
        ).all()
    )
    revenue = (
        await db.execute(
            select(func.coalesce(func.sum(Payment.amount_kzt), 0)).where(Payment.status == "succeeded")
        )
    ).scalar_one()
    by_type = dict((await db.execute(select(Scan.scan_type, func.count()).group_by(Scan.scan_type))).all())
    by_cat = dict(
        (
            await db.execute(
                select(ScanResult.risk_category, func.count()).group_by(ScanResult.risk_category)
            )
        ).all()
    )
    return {
        "users": {
            "total": await _count(db, User, User.deleted_at.is_(None)),
            "active": await _count(db, User, User.is_active.is_(True), User.deleted_at.is_(None)),
        },
        "organizations": await _count(db, Organization),
        "active_subscriptions": {k: int(v) for k, v in subs.items()},
        "revenue_kzt_sandbox": int(revenue),
        "scans": {
            "total": await _count(db, Scan),
            "today_utc": await _count(db, Scan, Scan.created_at >= midnight),
            "by_type": {k: int(v) for k, v in by_type.items()},
            "by_category": {k: int(v) for k, v in by_cat.items()},
        },
        "note": "Aggregates only. Scan content is not accessible to administrators.",
    }


@router.get("/dashboard")
async def dashboard(
    days: int = Query(90, ge=14, le=180),
    _: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Daily platform counts by Kazakhstan calendar day, oldest first. Counts only, never content."""
    first = kz_today() - timedelta(days=days - 1)
    since = datetime.combine(first, time(0, 0), tzinfo=KZ_TZ)

    def day(col: Any) -> Any:
        return func.date(func.timezone("Asia/Almaty", col)).label("day")

    scan_day, user_day, pay_day = day(Scan.created_at), day(User.created_at), day(Payment.paid_at)
    high = ScanResult.risk_category.in_(("high", "critical"))
    scans = await db.execute(
        select(scan_day, func.count(), func.sum(case((high, 1), else_=0)))
        .select_from(Scan)
        .outerjoin(ScanResult, ScanResult.scan_id == Scan.id)
        .where(Scan.created_at >= since)
        .group_by(scan_day)
    )
    users = await db.execute(
        select(user_day, func.count())
        .where(User.created_at >= since, User.deleted_at.is_(None))
        .group_by(user_day)
    )
    payments = await db.execute(
        select(pay_day, func.count(), func.sum(Payment.amount_kzt))
        .where(Payment.status == "succeeded", Payment.paid_at >= since)
        .group_by(pay_day)
    )
    by_scan = {r[0]: (int(r[1]), int(r[2] or 0)) for r in scans.all()}
    by_user = {r[0]: int(r[1]) for r in users.all()}
    by_pay = {r[0]: (int(r[1]), int(r[2] or 0)) for r in payments.all()}
    series = []
    for i in range(days):
        d = first + timedelta(days=i)
        n_scans, n_high = by_scan.get(d, (0, 0))
        n_pay, amount = by_pay.get(d, (0, 0))
        series.append(
            {
                "date": d.isoformat(),
                "scans": n_scans,
                "high_risk": n_high,
                "registrations": by_user.get(d, 0),
                "payments": n_pay,
                "revenue_kzt": amount,
            }
        )
    total = await _count(db, User, User.deleted_at.is_(None))
    admins = await _count(db, User, User.deleted_at.is_(None), User.roles.any(Role.code == "admin"))
    return {"series": series, "roles": {"admin": admins, "user": total - admins}}


@router.get("/health")
async def health(_: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from app.ml import inference

    try:
        await db.execute(text("select 1"))
        database = "ok"
    except Exception:
        database = "unavailable"
    redis_ok = await get_limiter().ping()
    s = get_settings()
    return {
        "database": database,
        "redis": "not_configured" if redis_ok is None else ("ok" if redis_ok else "unavailable"),
        "ml": inference.model_status(),
        "models": inference.model_info(),
        "llm_provider": s.llm_provider,
        "payments_provider": s.payments_provider,
        "network_checks": s.scan_network_enabled,
        "environment": s.app_env,
    }


# --------------------------------------------------------------------------- users
class UserPatch(BaseModel):
    is_active: bool | None = None
    admin: bool | None = None


@router.get("/users")
async def list_users(
    q: str = "",
    role: Literal["admin", "user"] | None = None,
    status: Literal["active", "disabled"] | None = None,
    kind: Literal["real", "demo"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    base = filtered_users(q, role, status, kind)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    off, lim = _page(page, page_size)
    users = (await db.execute(base.order_by(User.created_at.desc()).offset(off).limit(lim))).scalars().all()
    ids = [u.id for u in users]
    scan_counts: dict[Any, int] = {}
    plans: dict[Any, str] = {}
    if ids:
        plans = dict(
            (
                await db.execute(
                    select(Subscription.user_id, SubscriptionPlan.code)
                    .join(SubscriptionPlan, SubscriptionPlan.id == Subscription.plan_id)
                    .where(Subscription.user_id.in_(ids), Subscription.status.in_(ACTIVE))
                )
            ).all()
        )
        scan_counts = dict(
            (
                await db.execute(
                    select(Scan.user_id, func.count()).where(Scan.user_id.in_(ids)).group_by(Scan.user_id)
                )
            ).all()
        )
    items = [
        {
            "id": str(u.id),
            "email": u.email,
            "full_name": u.full_name,
            "roles": sorted(u.role_codes),
            "is_active": u.is_active,
            "is_demo": u.is_demo,
            "locale": u.locale,
            "created_at": u.created_at,
            "last_login_at": u.last_login_at,
            "scan_count": int(scan_counts.get(u.id, 0)),
            "plan": plans.get(u.id, "free"),
            "verified": u.email_verified_at is not None,
        }
        for u in users
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.patch("/users/{user_id}")
async def patch_user(
    user_id: uuid.UUID,
    body: UserPatch,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    assert principal.user is not None
    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise AppError(404, "not_found", "user not found")
    if user.id == principal.user.id and (body.is_active is False or body.admin is False):
        raise AppError(
            409, "cannot_modify_self", "You cannot deactivate yourself or remove your own admin role"
        )
    changes: dict[str, Any] = {}
    if body.is_active is not None and body.is_active != user.is_active:
        user.is_active = body.is_active
        changes["is_active"] = body.is_active
        if not body.is_active:  # force logout everywhere
            await db.execute(
                update(Session)
                .where(Session.user_id == user.id, Session.revoked_at.is_(None))
                .values(revoked_at=now_utc())
            )
    if body.admin is not None:
        role = (await db.execute(select(Role).where(Role.code == "admin"))).scalar_one()
        has = (
            await db.execute(select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role.id))
        ).scalar_one_or_none()
        if body.admin and has is None:
            db.add(UserRole(user_id=user.id, role_id=role.id))
            changes["admin"] = True
        elif not body.admin and has is not None:
            await db.delete(has)
            changes["admin"] = False
    if changes:
        audit(
            db, "admin.user_updated", principal=principal, target_type="user", target_id=user.id, meta=changes
        )
    await db.commit()
    await db.refresh(user, attribute_names=["roles"])
    return {
        "id": str(user.id),
        "is_active": user.is_active,
        "roles": sorted(user.role_codes),
        "changed": changes,
    }


# --------------------------------------------------------------------------- organizations
@router.get("/orgs")
async def list_orgs(
    q: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    base = select(Organization)
    if q.strip():
        base = base.where(Organization.name.ilike(f"%{q.strip()[:80]}%"))
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    off, lim = _page(page, page_size)
    orgs = (
        (await db.execute(base.order_by(Organization.created_at.desc()).offset(off).limit(lim)))
        .scalars()
        .all()
    )
    ids = [o.id for o in orgs]
    members: dict[Any, int] = {}
    plans: dict[Any, str] = {}
    if ids:
        members = dict(
            (
                await db.execute(
                    select(OrganizationMember.organization_id, func.count())
                    .where(OrganizationMember.organization_id.in_(ids))
                    .group_by(OrganizationMember.organization_id)
                )
            ).all()
        )
        plans = dict(
            (
                await db.execute(
                    select(Subscription.organization_id, SubscriptionPlan.code)
                    .join(SubscriptionPlan, SubscriptionPlan.id == Subscription.plan_id)
                    .where(Subscription.organization_id.in_(ids), Subscription.status.in_(ACTIVE))
                )
            ).all()
        )
    items = [
        {
            "id": str(o.id),
            "name": o.name,
            "slug": o.slug,
            "industry": o.industry,
            "is_demo": o.is_demo,
            "created_at": o.created_at,
            "members": int(members.get(o.id, 0)),
            "plan": plans.get(o.id, "free"),
        }
        for o in orgs
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


# --------------------------------------------------------------------------- billing
@router.get("/subscriptions")
async def list_subscriptions(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    base = select(Subscription)
    if status:
        base = base.where(Subscription.status == status)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    off, lim = _page(page, page_size)
    rows = (
        (await db.execute(base.order_by(Subscription.created_at.desc()).offset(off).limit(lim)))
        .scalars()
        .all()
    )
    items = [
        {
            "id": str(s.id),
            "plan": s.plan.code,
            "status": s.status,
            "subject": "organization" if s.organization_id else "user",
            "user_id": str(s.user_id) if s.user_id else None,
            "organization_id": str(s.organization_id) if s.organization_id else None,
            "current_period_end": s.current_period_end,
            "cancel_at_period_end": s.cancel_at_period_end,
            "created_at": s.created_at,
        }
        for s in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/payments")
async def list_payments(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    base = select(Payment, SubscriptionPlan.code).join(
        SubscriptionPlan, SubscriptionPlan.id == Payment.plan_id
    )
    if status:
        base = base.where(Payment.status == status)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    off, lim = _page(page, page_size)
    rows = (await db.execute(base.order_by(Payment.created_at.desc()).offset(off).limit(lim))).all()
    items = [
        {
            "id": str(p.id),
            "plan": code,
            "provider": p.provider,
            "amount_kzt": p.amount_kzt,
            "currency": p.currency,
            "status": p.status,
            "kind": p.kind,
            "failure_reason": p.failure_reason,
            "user_id": str(p.user_id) if p.user_id else None,
            "organization_id": str(p.organization_id) if p.organization_id else None,
            "created_at": p.created_at,
            "paid_at": p.paid_at,
        }
        for p, code in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


class PlanPatch(BaseModel):
    price_kzt: int | None = Field(default=None, ge=0, le=10_000_000)
    is_active: bool | None = None
    entitlements: dict[str, Any] | None = None


ENTITLEMENT_KEYS = {
    "daily_scan_limit",
    "modules",
    "history_days",
    "pdf_reports",
    "api_access",
    "bulk_max",
    "seats",
    "ai_advanced",
    "priority",
    "csv_export",
    "assistant_daily",
    "org_reports",
}


@router.get("/plans")
async def list_plans(_: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (await db.execute(select(SubscriptionPlan).order_by(SubscriptionPlan.sort_order))).scalars()
    return [
        {
            "code": p.code,
            "name": p.name,
            "price_kzt": p.price_kzt,
            "interval": p.interval,
            "entitlements": p.entitlements,
            "is_active": p.is_active,
        }
        for p in rows
    ]


@router.patch("/plans/{code}")
async def patch_plan(
    code: str,
    body: PlanPatch,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    plan = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
    ).scalar_one_or_none()
    if plan is None:
        raise AppError(404, "not_found", "plan not found")
    before = {
        "price_kzt": plan.price_kzt,
        "is_active": plan.is_active,
        "entitlements": dict(plan.entitlements),
    }
    if body.price_kzt is not None:
        if plan.code == "free" and body.price_kzt != 0:
            raise AppError(422, "invalid_price", "The Free plan must cost 0 KZT")
        plan.price_kzt = body.price_kzt
    if body.is_active is not None:
        if plan.code == "free" and not body.is_active:
            raise AppError(422, "cannot_disable_free", "The Free plan cannot be disabled")
        plan.is_active = body.is_active
    if body.entitlements:
        unknown = set(body.entitlements) - ENTITLEMENT_KEYS
        if unknown:
            raise AppError(422, "unknown_entitlement", f"Unknown entitlement keys: {sorted(unknown)}")
        plan.entitlements = {**plan.entitlements, **body.entitlements}
    after = {"price_kzt": plan.price_kzt, "is_active": plan.is_active, "entitlements": plan.entitlements}
    audit(
        db,
        "admin.plan_updated",
        principal=principal,
        target_type="plan",
        target_id=plan.code,
        meta={"before": before, "after": after},
    )
    await db.commit()
    return {"code": plan.code, **after}


# --------------------------------------------------------------------------- audit logs
@router.get("/audit-logs")
async def audit_logs(
    action: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    _: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    base = select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.actor_user_id)
    if action:
        base = base.where(AuditLog.action.ilike(f"{action.strip()[:64]}%"))
    if actor_user_id:
        base = base.where(AuditLog.actor_user_id == actor_user_id)
    if organization_id:
        base = base.where(AuditLog.organization_id == organization_id)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    off, lim = _page(page, page_size)
    rows = (await db.execute(base.order_by(AuditLog.created_at.desc()).offset(off).limit(lim))).all()
    items = [
        {
            "id": str(a.id),
            "action": a.action,
            "actor_type": a.actor_type,
            "actor_user_id": str(a.actor_user_id) if a.actor_user_id else None,
            "actor_email": email,
            "target_type": a.target_type,
            "target_id": a.target_id,
            "organization_id": str(a.organization_id) if a.organization_id else None,
            "meta": a.meta,
            "created_at": a.created_at,
        }
        for a, email in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


# --------------------------------------------------------------------------- support tickets
TicketStatus = support.TicketStatus


class TicketPatch(BaseModel):
    status: TicketStatus


def _ticket_out(t: SupportTicket, *, full: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": str(t.id),
        "topic": t.topic,
        "name": t.name,
        "status": t.status,
        "registered": t.user_id is not None,
        "created_at": t.created_at,
        "updated_at": t.updated_at,
    }
    if full:
        out |= {"email": t.email, "message": t.message, "can_reply": t.user_id is not None}
    return out


@router.get("/tickets")
async def list_tickets(
    status: TicketStatus | None = None,
    topic: str | None = Query(default=None, max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    where: list[Any] = []
    if status:
        where.append(SupportTicket.status == status)
    if topic:
        where.append(SupportTicket.topic == topic)
    total = await _count(db, SupportTicket, *where)
    counts = dict(
        (await db.execute(select(SupportTicket.status, func.count()).group_by(SupportTicket.status))).all()
    )
    off, lim = _page(page, page_size)
    rows = (
        (
            await db.execute(
                select(SupportTicket)
                .where(*where)
                .order_by(SupportTicket.created_at.desc())
                .offset(off)
                .limit(lim)
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [_ticket_out(t, full=False) for t in rows],
        "total": total,
        "counts": {s: int(counts.get(s, 0)) for s in support.STATUSES},
        "page": page,
        "page_size": page_size,
    }


@router.get("/tickets/{ticket_id}")
async def get_ticket(
    ticket_id: uuid.UUID,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    t = await db.get(SupportTicket, ticket_id)
    if t is None:
        raise AppError(404, "not_found", "ticket not found")
    audit(db, "admin.ticket_viewed", principal=principal, target_type="support_ticket", target_id=t.id)
    await db.commit()
    return {**_ticket_out(t, full=True), "messages": await support.thread(db, t)}


@router.patch("/tickets/{ticket_id}")
async def patch_ticket(
    ticket_id: uuid.UUID,
    body: TicketPatch,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    t = await db.get(SupportTicket, ticket_id)
    if t is None:
        raise AppError(404, "not_found", "ticket not found")
    if body.status != t.status:
        audit(
            db,
            "admin.ticket_status",
            principal=principal,
            target_type="support_ticket",
            target_id=t.id,
            meta={"from": t.status, "to": body.status},
        )
        t.status = body.status
        t.updated_at = now_utc()
        support.notify_sender(db, t, "ticket_status", status=body.status)
        await db.commit()
    return {**_ticket_out(t, full=True), "messages": await support.thread(db, t)}


class TicketReply(BaseModel):
    body: str = Field(min_length=1, max_length=support.MAX_BODY)


@router.post("/tickets/{ticket_id}/messages", status_code=201)
async def reply_ticket(
    ticket_id: uuid.UUID,
    body: TicketReply,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Reply in the thread. Only a ticket sent while signed in has someone to read it; others get email."""
    assert principal.user is not None
    t = await db.get(SupportTicket, ticket_id)
    if t is None:
        raise AppError(404, "not_found", "ticket not found")
    if t.user_id is None:
        raise AppError(409, "no_account", "The sender has no account: reply by email")
    if t.status == "closed":
        raise AppError(409, "ticket_closed", "This ticket is closed")
    text_ = body.body.strip()
    if not text_:
        raise AppError(422, "empty_message", "Message is empty")
    support.add_message(db, t, principal.user, "admin", text_)
    meta: dict[str, Any] = {"chars": len(text_)}
    if t.status == "open":  # the first answer takes the ticket into work
        meta["status"] = {"from": "open", "to": "in_progress"}
        t.status = "in_progress"
    audit(
        db, "admin.ticket_reply", principal=principal, target_type="support_ticket", target_id=t.id, meta=meta
    )
    support.notify_sender(db, t, "ticket_reply", status=t.status)
    await db.commit()
    return {**_ticket_out(t, full=True), "messages": await support.thread(db, t)}


# --------------------------------------------------------------------------- indicators
class IndicatorPatch(BaseModel):
    default_weight: float | None = Field(default=None, ge=0.0, le=0.95)
    enabled: bool | None = None


@router.get("/indicators")
async def list_indicators(
    _: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)
) -> list[dict]:
    rows = (
        await db.execute(select(ThreatIndicator).order_by(ThreatIndicator.category, ThreatIndicator.code))
    ).scalars()
    return [
        {
            "code": r.code,
            "category": r.category,
            "kind": r.kind,
            "default_weight": float(r.default_weight),
            "severity": r.severity,
            "enabled": r.enabled,
            "title_i18n": r.title_i18n,
        }
        for r in rows
    ]


@router.patch("/indicators/{code}")
async def patch_indicator(
    code: str,
    body: IndicatorPatch,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    from app.risk.catalog import load_catalog

    ind = (await db.execute(select(ThreatIndicator).where(ThreatIndicator.code == code))).scalar_one_or_none()
    if ind is None:
        raise AppError(404, "not_found", "indicator not found")
    before = {"default_weight": float(ind.default_weight), "enabled": ind.enabled}
    if body.default_weight is not None:
        ind.default_weight = Decimal(str(round(body.default_weight, 3)))
    if body.enabled is not None:
        ind.enabled = body.enabled
    after = {"default_weight": float(ind.default_weight), "enabled": ind.enabled}
    audit(
        db,
        "admin.indicator_updated",
        principal=principal,
        target_type="indicator",
        target_id=code,
        meta={"before": before, "after": after},
    )
    await db.commit()
    await load_catalog(db)
    return {"code": code, **after}


# --------------------------------------------------------------------------- settings
class SettingIn(BaseModel):
    value: Any


@router.get("/settings")
async def list_settings(_: Principal = Depends(require_admin)) -> list[dict[str, Any]]:
    return [
        {"key": k, "value": get_setting(k), "default": v["value"], "description": v["description"]}
        for k, v in DEFAULTS.items()
    ]


def _same_kind(default: Any, value: Any) -> bool:
    if isinstance(default, bool) or isinstance(value, bool):
        return isinstance(default, bool) and isinstance(value, bool)
    if isinstance(default, (int, float)):
        return isinstance(value, (int, float))
    return isinstance(value, type(default))


def _validate_setting(key: str, value: Any) -> dict[str, Any]:
    default = DEFAULTS[key]["value"]
    if not isinstance(value, dict):
        raise AppError(422, "invalid_setting", "Value must be an object")
    if key == "official_domains_override":
        for brand, domains in value.items():
            if (
                not isinstance(brand, str)
                or not isinstance(domains, list)
                or not all(isinstance(d, str) and 3 <= len(d) <= 253 and "." in d for d in domains)
            ):
                raise AppError(422, "invalid_setting", "Expected {brand_id: [domain, ...]}")
        return value
    unknown = set(value) - set(default)
    if unknown:
        raise AppError(422, "invalid_setting", f"Unknown keys: {sorted(unknown)}")
    for k, v in value.items():
        if not _same_kind(default[k], v):
            raise AppError(422, "invalid_setting", f"Wrong type for '{k}'")
    merged = {**get_setting(key), **value}
    if key == "risk_thresholds":
        seq = [merged["low"], merged["moderate"], merged["suspicious"], merged["high"]]
        if not (0 < seq[0] < seq[1] < seq[2] < seq[3] < 100):
            raise AppError(422, "invalid_setting", "Thresholds must be strictly increasing within 1..99")
    elif key == "ml":
        if not 0 <= float(merged["weight_cap"]) <= 0.6:
            raise AppError(422, "invalid_setting", "ML weight cap must be between 0 and 0.6")
        if not 0.5 <= float(merged["min_probability"]) <= 0.99:
            raise AppError(422, "invalid_setting", "min_probability must be between 0.5 and 0.99")
    elif key == "retention_days":
        if not all(1 <= int(v) <= 3650 for v in merged.values()):
            raise AppError(422, "invalid_setting", "Retention must be 1..3650 days")
    elif key == "guest_limits":
        if not 0 <= int(merged["daily_scans"]) <= 50:
            raise AppError(422, "invalid_setting", "Guest daily scans must be 0..50")
        if not set(merged["modules"]) <= {"url", "message", "qr"}:
            raise AppError(422, "invalid_setting", "Guests may only use url/message/qr")
    return merged


@router.put("/settings/{key}")
async def put_setting(
    key: str,
    body: SettingIn,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    assert principal.user is not None
    if not key_is_known(key):
        raise AppError(404, "not_found", "unknown setting")
    before = get_setting(key)
    merged = _validate_setting(key, body.value)
    row = await db.get(SystemSetting, key)
    if row is None:
        row = SystemSetting(key=key, value=merged, description=DEFAULTS[key]["description"])
        db.add(row)
    else:
        row.value = merged
    row.updated_by = principal.user.id
    audit(
        db,
        "admin.setting_updated",
        principal=principal,
        target_type="setting",
        target_id=key,
        meta={"before": before, "after": merged},
    )
    await db.commit()
    set_cached(key, merged)
    return {"key": key, "value": merged}


# --------------------------------------------------------------------------- ML models
@router.get("/models")
async def list_models(
    _: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    from app.ml import inference

    rows = (
        await db.execute(select(ModelVersion).order_by(ModelVersion.task, ModelVersion.registered_at.desc()))
    ).scalars()
    items = [
        {
            "id": str(m.id),
            "name": m.name,
            "version": m.version,
            "task": m.task,
            "algorithm": m.algorithm,
            "metrics": m.metrics,
            "dataset_manifest": m.dataset_manifest,
            "artifact_sha256": m.artifact_sha256,
            "is_active": m.is_active,
            "trained_at": m.trained_at,
            "registered_at": m.registered_at,
        }
        for m in rows
    ]
    return {"items": items, "runtime": inference.model_info(), "status": inference.model_status()}


class ModelAction(BaseModel):
    action: Literal["activate", "deactivate"]


@router.post("/models/{model_id}")
async def model_action(
    model_id: uuid.UUID,
    body: ModelAction,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    m = await db.get(ModelVersion, model_id)
    if m is None:
        raise AppError(404, "not_found", "model not found")
    if body.action == "activate":
        await db.execute(
            update(ModelVersion)
            .where(ModelVersion.task == m.task, ModelVersion.id != m.id)
            .values(is_active=False)
        )
        m.is_active = True
    else:
        m.is_active = False
    audit(
        db,
        f"admin.model_{body.action}d",
        principal=principal,
        target_type="model_version",
        target_id=m.id,
        meta={"task": m.task, "version": m.version},
    )
    await db.commit()
    return {
        "id": str(m.id),
        "task": m.task,
        "is_active": m.is_active,
        "note": "Registry flag only: the runtime loads the artifact file present on disk.",
    }
