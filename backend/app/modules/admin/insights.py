"""Admin analytics: counts and shares only. No scan input, excerpt or verdict text leaves this module.

Feeds the overview charts (growth, activity rhythm, audience, organisations), the per-user summary
panel and the CSV export of the user list.
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import Select, distinct, extract, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import Principal, require_admin
from app.core.errors import AppError
from app.core.timeutil import KZ_TZ, kz_today, now_utc
from app.models import (
    Organization,
    OrganizationMember,
    Payment,
    Role,
    Scan,
    ScanResult,
    Session,
    Subscription,
    SubscriptionPlan,
    User,
)

router = APIRouter(prefix="/admin", tags=["admin"])
ACTIVE = ("active", "past_due")
TZ = "Asia/Almaty"
EXPORT_LIMIT = 5000
HIGH = ("high", "critical")


def _kz(col: Any) -> Any:
    return func.timezone(TZ, col)


async def _scalar(db: AsyncSession, stmt: Any) -> int:
    return int((await db.execute(stmt)).scalar_one() or 0)


def _month_starts(n: int) -> list[date]:
    out = [kz_today().replace(day=1)]
    for _ in range(n - 1):
        out.append((out[-1] - timedelta(days=1)).replace(day=1))
    return list(reversed(out))


@router.get("/insights")
async def insights(
    _: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Audience, growth, activity rhythm and organisations, for the overview charts."""
    alive = User.deleted_at.is_(None)
    now = now_utc()
    count_users = select(func.count()).select_from(User).where(alive)

    audience = {
        "total": await _scalar(db, count_users),
        "active_7d": await _scalar(db, count_users.where(User.last_login_at >= now - timedelta(days=7))),
        "active_30d": await _scalar(db, count_users.where(User.last_login_at >= now - timedelta(days=30))),
        "verified": await _scalar(db, count_users.where(User.email_verified_at.is_not(None))),
        "disabled": await _scalar(db, count_users.where(User.is_active.is_(False))),
        "demo": await _scalar(db, count_users.where(User.is_demo.is_(True))),
        "never_signed_in": await _scalar(db, count_users.where(User.last_login_at.is_(None))),
    }
    locales = dict(
        (await db.execute(select(User.locale, func.count()).where(alive).group_by(User.locale))).all()
    )
    paying = dict(
        (
            await db.execute(
                select(SubscriptionPlan.code, func.count(distinct(Subscription.user_id)))
                .join(Subscription, Subscription.plan_id == SubscriptionPlan.id)
                .join(User, User.id == Subscription.user_id)
                .where(alive, Subscription.status.in_(ACTIVE))
                .group_by(SubscriptionPlan.code)
            )
        ).all()
    )
    paid_users = sum(int(v) for v in paying.values())
    plans = {"free": max(0, audience["total"] - paid_users), **{k: int(v) for k, v in paying.items()}}

    # Twelve calendar months, Kazakhstan time, oldest first.
    months = _month_starts(12)
    since = datetime.combine(months[0], time(0, 0), tzinfo=KZ_TZ)

    def month(col: Any) -> Any:
        return func.date(func.date_trunc("month", _kz(col))).label("m")

    m_user, m_scan, m_pay = month(User.created_at), month(Scan.created_at), month(Payment.paid_at)
    reg = dict(
        (
            await db.execute(
                select(m_user, func.count()).where(alive, User.created_at >= since).group_by(m_user)
            )
        ).all()
    )
    scans_m = dict(
        (
            await db.execute(select(m_scan, func.count()).where(Scan.created_at >= since).group_by(m_scan))
        ).all()
    )
    rev = dict(
        (
            await db.execute(
                select(m_pay, func.sum(Payment.amount_kzt))
                .where(Payment.status == "succeeded", Payment.paid_at >= since)
                .group_by(m_pay)
            )
        ).all()
    )
    running = await _scalar(db, count_users.where(User.created_at < since))
    growth = []
    for m in months:
        running += int(reg.get(m, 0))
        growth.append(
            {
                "month": m.isoformat(),
                "registrations": int(reg.get(m, 0)),
                "users": running,
                "scans": int(scans_m.get(m, 0)),
                "revenue_kzt": int(rev.get(m) or 0),
            }
        )

    # When people check things: ISO weekday (1 = Monday) by hour, last 90 days.
    dow = extract("isodow", _kz(Scan.created_at)).label("dow")
    hour = extract("hour", _kz(Scan.created_at)).label("hour")
    heat = [[0] * 24 for _ in range(7)]
    for d, h, n in (
        await db.execute(
            select(dow, hour, func.count())
            .where(Scan.created_at >= now - timedelta(days=90))
            .group_by(dow, hour)
        )
    ).all():
        heat[int(d) - 1][int(h)] = int(n)

    by_type = dict((await db.execute(select(Scan.scan_type, func.count()).group_by(Scan.scan_type))).all())
    by_type_high = dict(
        (
            await db.execute(
                select(Scan.scan_type, func.count())
                .join(ScanResult, ScanResult.scan_id == Scan.id)
                .where(ScanResult.risk_category.in_(HIGH))
                .group_by(Scan.scan_type)
            )
        ).all()
    )
    kinds = [
        {"type": k, "total": int(v), "high": int(by_type_high.get(k, 0))}
        for k, v in sorted(by_type.items(), key=lambda kv: -int(kv[1]))
    ]

    members = (
        select(OrganizationMember.organization_id.label("org"), func.count().label("n"))
        .group_by(OrganizationMember.organization_id)
        .subquery()
    )
    org_scans = (
        select(Scan.organization_id.label("org"), func.count().label("n"))
        .where(Scan.organization_id.is_not(None))
        .group_by(Scan.organization_id)
        .subquery()
    )
    plan_of = (
        select(Subscription.organization_id.label("org"), SubscriptionPlan.code.label("code"))
        .join(SubscriptionPlan, SubscriptionPlan.id == Subscription.plan_id)
        .where(Subscription.organization_id.is_not(None), Subscription.status.in_(ACTIVE))
        .subquery()
    )
    top = (
        await db.execute(
            select(
                Organization.id,
                Organization.name,
                Organization.industry,
                Organization.is_demo,
                func.coalesce(members.c.n, 0),
                func.coalesce(org_scans.c.n, 0),
                func.coalesce(plan_of.c.code, "free"),
            )
            .outerjoin(members, members.c.org == Organization.id)
            .outerjoin(org_scans, org_scans.c.org == Organization.id)
            .outerjoin(plan_of, plan_of.c.org == Organization.id)
            .order_by(func.coalesce(members.c.n, 0).desc(), Organization.name)
            .limit(6)
        )
    ).all()
    orgs = [
        {
            "id": str(i),
            "name": name,
            "industry": industry,
            "is_demo": demo,
            "members": int(m),
            "scans": int(s),
            "plan": code,
        }
        for i, name, industry, demo, m, s, code in top
    ]
    return {
        "audience": audience,
        "locales": {k: int(v) for k, v in locales.items()},
        "plans": plans,
        "growth": growth,
        "heatmap": heat,
        "scan_types": kinds,
        "top_orgs": orgs,
        "note": "Aggregates only. Scan content is not accessible to administrators.",
    }


# --------------------------------------------------------------------------- one person, in numbers
@router.get("/users/{user_id}/summary")
async def user_summary(
    user_id: uuid.UUID, _: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Counts about one account for the side panel. Never the text of what they checked."""
    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise AppError(404, "not_found", "user not found")
    by_type = dict(
        (
            await db.execute(
                select(Scan.scan_type, func.count()).where(Scan.user_id == user.id).group_by(Scan.scan_type)
            )
        ).all()
    )
    by_cat = dict(
        (
            await db.execute(
                select(ScanResult.risk_category, func.count())
                .join(Scan, Scan.id == ScanResult.scan_id)
                .where(Scan.user_id == user.id)
                .group_by(ScanResult.risk_category)
            )
        ).all()
    )
    today = kz_today()
    first_week = today - timedelta(days=today.weekday() + 7 * 11)
    since = datetime.combine(first_week, time(0, 0), tzinfo=KZ_TZ)
    week = func.date(func.date_trunc("week", _kz(Scan.created_at))).label("wk")
    weekly = dict(
        (
            await db.execute(
                select(week, func.count())
                .where(Scan.user_id == user.id, Scan.created_at >= since)
                .group_by(week)
            )
        ).all()
    )
    starts = [first_week + timedelta(days=7 * i) for i in range(12)]
    sub = (
        await db.execute(
            select(SubscriptionPlan.code, Subscription.status, Subscription.current_period_end)
            .join(SubscriptionPlan, SubscriptionPlan.id == Subscription.plan_id)
            .where(Subscription.user_id == user.id, Subscription.status.in_(ACTIVE))
            .limit(1)
        )
    ).first()
    paid = (
        await db.execute(
            select(func.count(), func.coalesce(func.sum(Payment.amount_kzt), 0)).where(
                Payment.user_id == user.id, Payment.status == "succeeded"
            )
        )
    ).one()
    orgs = (
        await db.execute(
            select(Organization.name, OrganizationMember.role)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == user.id)
            .order_by(Organization.name)
        )
    ).all()
    sessions = await _scalar(
        db,
        select(func.count())
        .select_from(Session)
        .where(Session.user_id == user.id, Session.revoked_at.is_(None), Session.expires_at > now_utc()),
    )
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "locale": user.locale,
        "roles": sorted(user.role_codes),
        "is_active": user.is_active,
        "is_demo": user.is_demo,
        "verified": user.email_verified_at is not None,
        "locked": user.locked_until is not None and user.locked_until > now_utc(),
        "created_at": user.created_at,
        "last_login_at": user.last_login_at,
        "scans": {
            "total": sum(int(v) for v in by_type.values()),
            "high": sum(int(v) for k, v in by_cat.items() if k in HIGH),
            "by_type": {k: int(v) for k, v in by_type.items()},
            "by_category": {k: int(v) for k, v in by_cat.items()},
            "weekly": [{"week": w.isoformat(), "scans": int(weekly.get(w, 0))} for w in starts],
        },
        "plan": {"code": sub[0], "status": sub[1], "period_end": sub[2]} if sub else {"code": "free"},
        "payments": {"count": int(paid[0]), "total_kzt": int(paid[1])},
        "organizations": [{"name": n, "role": r} for n, r in orgs],
        "active_sessions": sessions,
        "note": "Counts only. What this person checked is not visible to administrators.",
    }


# --------------------------------------------------------------------------- export
def filtered_users(q: str, role: str | None, status: str | None, kind: str | None) -> Select[tuple[User]]:
    """The admin user list's filters, shared by the list and the export."""
    base = select(User).where(User.deleted_at.is_(None))
    if q.strip():
        like = f"%{q.strip()[:80]}%"
        base = base.where(or_(User.email.ilike(like), User.full_name.ilike(like)))
    if role:
        is_admin = User.roles.any(Role.code == "admin")
        base = base.where(is_admin if role == "admin" else ~is_admin)
    if status:
        base = base.where(User.is_active.is_(status == "active"))
    if kind:
        base = base.where(User.is_demo.is_(kind == "demo"))
    return base


def _cell(value: str) -> str:
    # A cell that starts with = + - @ would run as a formula in a spreadsheet.
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


@router.get("/users-export.csv")
async def export_users(
    q: str = "",
    role: Literal["admin", "user"] | None = None,
    status: Literal["active", "disabled"] | None = None,
    kind: Literal["real", "demo"] | None = None,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The filtered user list as CSV (account fields and counts, no scan content). Audited."""
    users = (
        (
            await db.execute(
                filtered_users(q, role, status, kind).order_by(User.created_at.desc()).limit(EXPORT_LIMIT)
            )
        )
        .scalars()
        .all()
    )
    ids = [u.id for u in users]
    scans: dict[Any, int] = {}
    if ids:
        scans = dict(
            (
                await db.execute(
                    select(Scan.user_id, func.count()).where(Scan.user_id.in_(ids)).group_by(Scan.user_id)
                )
            ).all()
        )
    buf = io.StringIO()
    out = csv.writer(buf)
    out.writerow(
        [
            "email",
            "full_name",
            "roles",
            "active",
            "locale",
            "created_at",
            "last_login_at",
            "scans",
        ]
    )
    for u in users:
        out.writerow(
            [
                _cell(u.email),
                _cell(u.full_name),
                " ".join(sorted(u.role_codes)),
                "yes" if u.is_active else "no",
                u.locale,
                u.created_at.isoformat(),
                u.last_login_at.isoformat() if u.last_login_at else "",
                int(scans.get(u.id, 0)),
            ]
        )
    audit(db, "admin.users_exported", principal=principal, target_type="user", meta={"rows": len(users)})
    await db.commit()
    return Response(
        content="﻿" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="scamshield-users-{kz_today().isoformat()}.csv"',
            "Cache-Control": "no-store",
        },
    )
