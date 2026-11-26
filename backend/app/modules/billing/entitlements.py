"""Plan resolution, feature entitlements and atomic daily quota consumption (enforced server-side)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal
from app.core.errors import AppError
from app.core.ratelimit import get_limiter
from app.core.settings_store import get_setting
from app.core.timeutil import kz_today, next_kz_midnight_utc
from app.models import Subscription, SubscriptionPlan, UsageRecord

ACTIVE_STATUSES = ("active", "past_due")


@dataclass
class Entitlements:
    plan_code: str
    plan_name: str
    data: dict[str, Any]
    subject: str  # user | organization | guest

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    @property
    def daily_scan_limit(self) -> int:
        return int(self.data.get("daily_scan_limit", 0))

    def module_allowed(self, scan_type: str) -> bool:
        return scan_type in self.data.get("modules", [])


async def active_subscription(
    db: AsyncSession, *, user_id: Any = None, org_id: Any = None
) -> Subscription | None:
    q = select(Subscription).where(Subscription.status.in_(ACTIVE_STATUSES))
    q = (
        q.where(Subscription.organization_id == org_id)
        if org_id
        else q.where(Subscription.user_id == user_id)
    )
    return (await db.execute(q.limit(1))).scalars().first()


async def plan_by_code(db: AsyncSession, code: str) -> SubscriptionPlan:
    plan = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
    ).scalar_one_or_none()
    if plan is None:
        raise AppError(500, "plans_not_seeded", "Subscription plans are missing - run the seed command")
    return plan


async def get_entitlements(db: AsyncSession, principal: Principal) -> Entitlements:
    if principal.kind == "guest":
        g = get_setting("guest_limits")
        return Entitlements(
            "guest",
            "Guest",
            {"daily_scan_limit": g["daily_scans"], "modules": g["modules"], "history_days": 0},
            "guest",
        )
    if principal.org_id:
        sub = await active_subscription(db, org_id=principal.org_id)
        plan = sub.plan if sub else await plan_by_code(db, "free")
        return Entitlements(plan.code, plan.name, dict(plan.entitlements), "organization")
    sub = await active_subscription(db, user_id=principal.user_id)
    plan = sub.plan if sub else await plan_by_code(db, "free")
    return Entitlements(plan.code, plan.name, dict(plan.entitlements), "user")


def require_feature(ent: Entitlements, feature: str) -> None:
    if not ent.get(feature):
        raise AppError(
            403, "plan_upgrade_required", f"Your plan does not include: {feature}", extra={"feature": feature}
        )


def require_module(ent: Entitlements, scan_type: str) -> None:
    if not ent.module_allowed(scan_type):
        code = "login_required" if ent.subject == "guest" else "plan_upgrade_required"
        status = 401 if ent.subject == "guest" else 403
        raise AppError(
            status, code, f"Module not available on your plan: {scan_type}", extra={"module": scan_type}
        )


async def usage_today(db: AsyncSession, subject_key: str, metric: str = "scan") -> int:
    row = (
        await db.execute(
            select(UsageRecord.count).where(
                UsageRecord.subject_key == subject_key,
                UsageRecord.metric == metric,
                UsageRecord.day == kz_today(),
            )
        )
    ).scalar_one_or_none()
    return int(row or 0)


async def consume_quota(
    db: AsyncSession,
    principal: Principal,
    ent: Entitlements,
    metric: str = "scan",
    amount: int = 1,
    limit: int | None = None,
) -> int:
    """Atomically add `amount` to today's counter if it stays within the limit. Returns new count.

    Runs inside the caller's transaction, so a failed scan rolls the consumption back.
    """
    limit = ent.daily_scan_limit if limit is None else limit
    reset_at = next_kz_midnight_utc().isoformat()
    if principal.kind == "guest":
        allowed, remaining, _ = await get_limiter().hit(
            f"guest-quota:{principal.ip_hash}:{kz_today().isoformat()}", limit, 86400
        )
        if not allowed:
            raise AppError(
                429,
                "quota_exceeded",
                "Daily guest limit reached - sign up for more scans",
                extra={"limit": limit, "reset_at": reset_at},
            )
        return limit - remaining
    if amount > limit:
        raise AppError(
            429, "quota_exceeded", "Daily limit reached", extra={"limit": limit, "reset_at": reset_at}
        )
    stmt = insert(UsageRecord).values(
        subject_key=principal.subject_key,
        user_id=principal.user_id if not principal.org_id else None,
        organization_id=principal.org_id,
        metric=metric,
        day=kz_today(),
        count=amount,
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_usage_subject_metric_day",
        set_={"count": UsageRecord.count + amount},
        where=(UsageRecord.count + amount) <= limit,
    ).returning(UsageRecord.count)
    new_count = (await db.execute(stmt)).scalar_one_or_none()
    if new_count is None:
        raise AppError(
            429,
            "quota_exceeded",
            "Daily limit reached for your plan",
            extra={"limit": limit, "reset_at": reset_at, "plan": ent.plan_code},
        )
    return int(new_count)
