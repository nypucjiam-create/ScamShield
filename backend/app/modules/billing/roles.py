"""Keep plan-derived RBAC roles (pro_user, business_owner, business_member) in sync with the source of truth
(active subscriptions and organization memberships)."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Organization, OrganizationMember, Role, Subscription, SubscriptionPlan, UserRole

ACTIVE = ("active", "past_due")


async def sync_user_roles(db: AsyncSession, user_id: uuid.UUID) -> set[str]:
    has_pro = (
        await db.execute(
            select(Subscription.id)
            .join(SubscriptionPlan, Subscription.plan_id == SubscriptionPlan.id)
            .where(
                Subscription.user_id == user_id,
                Subscription.status.in_(ACTIVE),
                SubscriptionPlan.code == "pro",
            )
        )
    ).first() is not None
    memberships = (
        await db.execute(
            select(OrganizationMember.role, Organization.id)
            .join(Organization, Organization.id == OrganizationMember.organization_id)
            .where(OrganizationMember.user_id == user_id)
        )
    ).all()
    business_orgs = set()
    if memberships:
        business_orgs = {
            r[0]
            for r in (
                await db.execute(
                    select(Subscription.organization_id)
                    .join(SubscriptionPlan, Subscription.plan_id == SubscriptionPlan.id)
                    .where(
                        Subscription.organization_id.in_([m[1] for m in memberships]),
                        Subscription.status.in_(ACTIVE),
                        SubscriptionPlan.code == "business",
                    )
                )
            ).all()
        }
    wanted = {"free_user"}
    if has_pro:
        wanted.add("pro_user")
    for role, org_id in memberships:
        if org_id in business_orgs:
            wanted.add("business_owner" if role in ("owner", "admin") else "business_member")
    managed = {"free_user", "pro_user", "business_owner", "business_member"}
    roles = {r.code: r.id for r in (await db.execute(select(Role).where(Role.code.in_(managed)))).scalars()}
    current = {
        r[0]
        for r in (
            await db.execute(
                select(Role.code)
                .join(UserRole, UserRole.role_id == Role.id)
                .where(UserRole.user_id == user_id)
            )
        ).all()
    }
    for code in (managed & current) - wanted:
        await db.execute(delete(UserRole).where(UserRole.user_id == user_id, UserRole.role_id == roles[code]))
    for code in wanted - current:
        if code in roles:
            db.add(UserRole(user_id=user_id, role_id=roles[code]))
    await db.flush()
    return wanted


async def sync_org_roles(db: AsyncSession, org_id: uuid.UUID) -> None:
    for (uid,) in (
        await db.execute(
            select(OrganizationMember.user_id).where(OrganizationMember.organization_id == org_id)
        )
    ).all():
        await sync_user_roles(db, uid)
