"""/api/v1/orgs + /api/v1/invitations - Business workspaces: members, invitations, API keys, stats, usage.

Tenant isolation: every /orgs/{org_id}/... route resolves membership first; non-members get 404.
"""

from __future__ import annotations

import re
import secrets
import uuid
from datetime import timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import API_KEY_PREFIX, Principal, hash_api_key, require_org_role, require_user
from app.core.email import send_email
from app.core.errors import AppError
from app.core.security import new_token, sha256_hex
from app.core.timeutil import kz_today, now_utc
from app.models import (
    ApiKey,
    Organization,
    OrganizationInvitation,
    OrganizationMember,
    Scan,
    UsageRecord,
    User,
)
from app.modules.billing.entitlements import Entitlements, get_entitlements, usage_today
from app.modules.billing.roles import sync_user_roles
from app.modules.dashboard.service import scope_filter, summary

router = APIRouter(tags=["organizations"])
ANY_ROLE = ("owner", "admin", "member")
MANAGERS = ("owner", "admin")
MAX_OWNED_ORGS = 3
INVITE_DAYS = 7
MAX_ACTIVE_KEYS = 10


class OrgIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    industry: str = Field(default="", max_length=64)
    contact_email: EmailStr | None = None


class OrgPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    industry: str | None = Field(default=None, max_length=64)
    contact_email: EmailStr | None = None


class InviteIn(BaseModel):
    email: EmailStr
    role: Literal["admin", "member"] = "member"
    locale: Literal["kk", "ru", "en"] = "ru"


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class RoleIn(BaseModel):
    role: Literal["admin", "member"]


class ApiKeyIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    expires_in_days: int | None = Field(default=None, ge=1, le=365)


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50] or "org"
    return f"{base}-{secrets.token_hex(3)}"


def _org_out(org: Organization, role: str | None = None) -> dict[str, Any]:
    return {
        "id": str(org.id),
        "name": org.name,
        "slug": org.slug,
        "industry": org.industry,
        "contact_email": org.contact_email,
        "created_at": org.created_at,
        "role": role,
        "is_demo": org.is_demo,
    }


async def _org(db: AsyncSession, org_id: uuid.UUID) -> Organization:
    org = await db.get(Organization, org_id)
    if org is None:
        raise AppError(404, "not_found", "organization not found")
    return org


async def _ent(db: AsyncSession, principal: Principal, org_id: uuid.UUID) -> Entitlements:
    return await get_entitlements(db, Principal(kind="user", user=principal.user, org_id=org_id))


async def _seat_usage(db: AsyncSession, org_id: uuid.UUID) -> tuple[int, int]:
    members = (
        await db.execute(
            select(func.count())
            .select_from(OrganizationMember)
            .where(OrganizationMember.organization_id == org_id)
        )
    ).scalar_one()
    pending = (
        await db.execute(
            select(func.count())
            .select_from(OrganizationInvitation)
            .where(
                OrganizationInvitation.organization_id == org_id,
                OrganizationInvitation.accepted_at.is_(None),
                OrganizationInvitation.revoked_at.is_(None),
                OrganizationInvitation.expires_at > now_utc(),
            )
        )
    ).scalar_one()
    return int(members), int(pending)


# --------------------------------------------------------------------------- organizations
@router.post("/orgs", status_code=201)
async def create_org(
    body: OrgIn, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    assert principal.user is not None
    owned = (
        await db.execute(
            select(func.count()).select_from(Organization).where(Organization.owner_id == principal.user.id)
        )
    ).scalar_one()
    if owned >= MAX_OWNED_ORGS:
        raise AppError(409, "org_limit_reached", f"You can own at most {MAX_OWNED_ORGS} organizations")
    org = Organization(
        name=body.name.strip(),
        slug=_slugify(body.name),
        owner_id=principal.user.id,
        industry=body.industry.strip(),
        contact_email=str(body.contact_email or ""),
    )
    db.add(org)
    await db.flush()
    db.add(OrganizationMember(organization_id=org.id, user_id=principal.user.id, role="owner"))
    audit(
        db,
        "org.created",
        principal=principal,
        target_type="organization",
        target_id=org.id,
        organization_id=org.id,
        meta={"name": org.name},
    )
    await db.commit()
    await db.refresh(org)
    return _org_out(org, "owner")


@router.get("/orgs")
async def my_orgs(
    principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    assert principal.user is not None
    rows = (
        await db.execute(
            select(Organization, OrganizationMember.role)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == principal.user.id)
            .order_by(Organization.name)
        )
    ).all()
    return [_org_out(o, r) for o, r in rows]


@router.get("/orgs/{org_id}")
async def get_org(
    org_id: uuid.UUID, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    role = await require_org_role(db, principal, org_id, ANY_ROLE)
    org = await _org(db, org_id)
    ent = await _ent(db, principal, org_id)
    members_n, pending_n = await _seat_usage(db, org_id)
    return {
        **_org_out(org, role),
        "plan": {"code": ent.plan_code, "name": ent.plan_name, "entitlements": ent.data},
        "seats": {"used": members_n, "pending_invites": pending_n, "limit": int(ent.get("seats", 1) or 1)},
    }


@router.patch("/orgs/{org_id}")
async def patch_org(
    org_id: uuid.UUID,
    body: OrgPatch,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    role = await require_org_role(db, principal, org_id, MANAGERS)
    org = await _org(db, org_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name"):
        org.name = changes["name"].strip()
    if changes.get("industry") is not None:
        org.industry = changes["industry"].strip()
    if "contact_email" in changes:
        org.contact_email = str(changes["contact_email"] or "")
    audit(
        db,
        "org.updated",
        principal=principal,
        target_type="organization",
        target_id=org.id,
        organization_id=org.id,
        meta={"fields": sorted(changes)},
    )
    await db.commit()
    await db.refresh(org)
    return _org_out(org, role)


# --------------------------------------------------------------------------- members
@router.get("/orgs/{org_id}/members")
async def list_members(
    org_id: uuid.UUID, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    await require_org_role(db, principal, org_id, ANY_ROLE)
    rows = (
        await db.execute(
            select(OrganizationMember, User)
            .join(User, User.id == OrganizationMember.user_id)
            .where(OrganizationMember.organization_id == org_id)
            .order_by(OrganizationMember.joined_at)
        )
    ).all()
    counts = dict(
        (
            await db.execute(
                select(Scan.user_id, func.count())
                .where(Scan.organization_id == org_id, Scan.created_at >= now_utc() - timedelta(days=30))
                .group_by(Scan.user_id)
            )
        ).all()
    )
    return [
        {
            "user_id": str(u.id),
            "email": u.email,
            "full_name": u.full_name,
            "role": m.role,
            "joined_at": m.joined_at,
            "scans_30d": int(counts.get(u.id, 0)),
        }
        for m, u in rows
    ]


@router.patch("/orgs/{org_id}/members/{user_id}")
async def change_member_role(
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    body: RoleIn,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await require_org_role(db, principal, org_id, ("owner",))
    m = (
        await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org_id, OrganizationMember.user_id == user_id
            )
        )
    ).scalar_one_or_none()
    if m is None:
        raise AppError(404, "not_found", "member not found")
    if m.role == "owner":
        raise AppError(409, "cannot_change_owner", "The owner's role cannot be changed")
    old = m.role
    m.role = body.role
    await db.flush()
    await sync_user_roles(db, user_id)
    audit(
        db,
        "org.member_role_changed",
        principal=principal,
        target_type="user",
        target_id=user_id,
        organization_id=org_id,
        meta={"from": old, "to": body.role},
    )
    await db.commit()
    return {"user_id": str(user_id), "role": body.role}


@router.delete("/orgs/{org_id}/members/{user_id}", status_code=204)
async def remove_member(
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    assert principal.user is not None
    my_role = await require_org_role(db, principal, org_id, ANY_ROLE)
    leaving = user_id == principal.user.id
    if not leaving and my_role not in MANAGERS:
        raise AppError(403, "insufficient_org_role", "Only owners/admins can remove members")
    m = (
        await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org_id, OrganizationMember.user_id == user_id
            )
        )
    ).scalar_one_or_none()
    if m is None:
        raise AppError(404, "not_found", "member not found")
    if m.role == "owner":
        raise AppError(409, "cannot_remove_owner", "The owner cannot be removed")
    if m.role == "admin" and my_role != "owner" and not leaving:
        raise AppError(403, "insufficient_org_role", "Only the owner can remove an admin")
    await db.delete(m)
    await db.flush()
    await sync_user_roles(db, user_id)
    audit(
        db,
        "org.member_left" if leaving else "org.member_removed",
        principal=principal,
        target_type="user",
        target_id=user_id,
        organization_id=org_id,
    )
    await db.commit()


# --------------------------------------------------------------------------- invitations
@router.get("/orgs/{org_id}/invitations")
async def list_invitations(
    org_id: uuid.UUID, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    await require_org_role(db, principal, org_id, MANAGERS)
    rows = (
        await db.execute(
            select(OrganizationInvitation)
            .where(
                OrganizationInvitation.organization_id == org_id,
                OrganizationInvitation.accepted_at.is_(None),
                OrganizationInvitation.revoked_at.is_(None),
            )
            .order_by(OrganizationInvitation.created_at.desc())
        )
    ).scalars()
    now = now_utc()
    return [
        {
            "id": str(i.id),
            "email": i.email,
            "role": i.role,
            "created_at": i.created_at,
            "expires_at": i.expires_at,
            "expired": i.expires_at < now,
        }
        for i in rows
    ]


@router.post("/orgs/{org_id}/invitations", status_code=201)
async def invite(
    org_id: uuid.UUID,
    body: InviteIn,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    assert principal.user is not None
    await require_org_role(db, principal, org_id, MANAGERS)
    org = await _org(db, org_id)
    ent = await _ent(db, principal, org_id)
    seats = int(ent.get("seats", 1) or 1)
    email = str(body.email).lower()
    already = (
        await db.execute(
            select(OrganizationMember.id)
            .join(User, User.id == OrganizationMember.user_id)
            .where(OrganizationMember.organization_id == org_id, func.lower(User.email) == email)
        )
    ).first()
    if already:
        raise AppError(409, "already_member", "This user is already a member")
    old = (
        (
            await db.execute(
                select(OrganizationInvitation).where(
                    OrganizationInvitation.organization_id == org_id,
                    OrganizationInvitation.email == email,
                    OrganizationInvitation.accepted_at.is_(None),
                    OrganizationInvitation.revoked_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    for o in old:  # a re-invite replaces the previous pending invitation (frees its seat)
        o.revoked_at = now_utc()
    await db.flush()
    members_n, pending_n = await _seat_usage(db, org_id)
    if members_n + pending_n >= seats:
        raise AppError(
            403,
            "seat_limit_reached",
            "No free seats on the current plan",
            extra={"seats": seats, "plan": ent.plan_code},
        )
    token = new_token(32)
    inv = OrganizationInvitation(
        organization_id=org_id,
        email=email,
        role=body.role,
        token_hash=sha256_hex(token),
        invited_by=principal.user.id,
        expires_at=now_utc() + timedelta(days=INVITE_DAYS),
    )
    db.add(inv)
    await db.flush()
    audit(
        db,
        "org.invitation_created",
        principal=principal,
        target_type="invitation",
        target_id=inv.id,
        organization_id=org_id,
        meta={"role": body.role},
    )
    await db.commit()
    settings = get_settings()
    link = f"{settings.public_base_url.rstrip('/')}/{body.locale}/invite/{token}"
    await send_email(
        email,
        f"ScamShield KZ: invitation to {org.name}",
        f"You have been invited to join '{org.name}' on ScamShield KZ.\n\nAccept: {link}\n\n"
        f"The link expires in {INVITE_DAYS} days. Ignore this email if you did not expect it.",
    )
    out: dict[str, Any] = {"id": str(inv.id), "email": email, "role": inv.role, "expires_at": inv.expires_at}
    if settings.app_env != "production":
        out["dev_invite_link"] = link  # local development convenience only (email goes to the outbox)
    return out


@router.delete("/orgs/{org_id}/invitations/{invitation_id}", status_code=204)
async def revoke_invitation(
    org_id: uuid.UUID,
    invitation_id: uuid.UUID,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await require_org_role(db, principal, org_id, MANAGERS)
    inv = await db.get(OrganizationInvitation, invitation_id)
    if inv is None or inv.organization_id != org_id or inv.accepted_at is not None:
        raise AppError(404, "not_found", "invitation not found")
    inv.revoked_at = now_utc()
    audit(
        db,
        "org.invitation_revoked",
        principal=principal,
        target_type="invitation",
        target_id=inv.id,
        organization_id=org_id,
    )
    await db.commit()


async def _valid_invitation(db: AsyncSession, token: str) -> OrganizationInvitation:
    inv = (
        await db.execute(
            select(OrganizationInvitation).where(OrganizationInvitation.token_hash == sha256_hex(token))
        )
    ).scalar_one_or_none()
    if inv is None or inv.revoked_at is not None or inv.accepted_at is not None or inv.expires_at < now_utc():
        raise AppError(404, "invitation_invalid", "Invitation is invalid or expired")
    return inv


@router.post("/invitations/preview")
async def preview_invitation(
    body: TokenIn, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    assert principal.user is not None
    inv = await _valid_invitation(db, body.token)
    org = await _org(db, inv.organization_id)
    return {
        "organization": {"id": str(org.id), "name": org.name},
        "role": inv.role,
        "email_matches": inv.email.lower() == principal.user.email.lower(),
        "expires_at": inv.expires_at,
    }


@router.post("/invitations/accept")
async def accept_invitation(
    body: TokenIn, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    assert principal.user is not None
    inv = await _valid_invitation(db, body.token)
    if inv.email.lower() != principal.user.email.lower():
        raise AppError(
            403, "invitation_email_mismatch", "This invitation was sent to a different email address"
        )
    exists = (
        await db.execute(
            select(OrganizationMember.id).where(
                OrganizationMember.organization_id == inv.organization_id,
                OrganizationMember.user_id == principal.user.id,
            )
        )
    ).first()
    if not exists:
        ent = await _ent(db, principal, inv.organization_id)
        members_n, _ = await _seat_usage(db, inv.organization_id)
        if members_n >= int(ent.get("seats", 1) or 1):
            raise AppError(403, "seat_limit_reached", "The organization has no free seats")
        db.add(
            OrganizationMember(organization_id=inv.organization_id, user_id=principal.user.id, role=inv.role)
        )
    inv.accepted_at = now_utc()
    await db.flush()
    await sync_user_roles(db, principal.user.id)
    audit(
        db,
        "org.invitation_accepted",
        principal=principal,
        target_type="invitation",
        target_id=inv.id,
        organization_id=inv.organization_id,
        meta={"role": inv.role},
    )
    org_id, role = inv.organization_id, inv.role
    await db.commit()
    return _org_out(await _org(db, org_id), role)


# --------------------------------------------------------------------------- stats & usage
@router.get("/orgs/{org_id}/stats")
async def org_stats(
    org_id: uuid.UUID,
    days: int = Query(30, ge=7, le=90),
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await require_org_role(db, principal, org_id, ANY_ROLE)
    scoped = Principal(kind="user", user=principal.user, org_id=org_id)
    return await summary(db, scope_filter(scoped), days=days)


@router.get("/orgs/{org_id}/usage")
async def org_usage(
    org_id: uuid.UUID, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    await require_org_role(db, principal, org_id, ANY_ROLE)
    ent = await _ent(db, principal, org_id)
    since = kz_today() - timedelta(days=29)
    key = f"o:{org_id}"
    rows = dict(
        (
            await db.execute(
                select(UsageRecord.day, func.sum(UsageRecord.count))
                .where(UsageRecord.subject_key == key, UsageRecord.metric == "scan", UsageRecord.day >= since)
                .group_by(UsageRecord.day)
            )
        ).all()
    )
    series = [
        {
            "date": (since + timedelta(days=i)).isoformat(),
            "scans": int(rows.get(since + timedelta(days=i), 0) or 0),
        }
        for i in range(30)
    ]
    return {
        "today": await usage_today(db, key),
        "daily_limit": ent.daily_scan_limit,
        "plan": ent.plan_code,
        "series": series,
    }


# --------------------------------------------------------------------------- API keys
def _key_out(k: ApiKey) -> dict[str, Any]:
    return {
        "id": str(k.id),
        "name": k.name,
        "prefix": k.prefix,
        "scopes": k.scopes,
        "created_at": k.created_at,
        "last_used_at": k.last_used_at,
        "expires_at": k.expires_at,
        "revoked_at": k.revoked_at,
    }


@router.get("/orgs/{org_id}/api-keys")
async def list_keys(
    org_id: uuid.UUID, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    await require_org_role(db, principal, org_id, MANAGERS)
    rows = (
        await db.execute(
            select(ApiKey).where(ApiKey.organization_id == org_id).order_by(ApiKey.created_at.desc())
        )
    ).scalars()
    return [_key_out(k) for k in rows]


@router.post("/orgs/{org_id}/api-keys", status_code=201)
async def create_key(
    org_id: uuid.UUID,
    body: ApiKeyIn,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    assert principal.user is not None
    await require_org_role(db, principal, org_id, MANAGERS)
    ent = await _ent(db, principal, org_id)
    if not ent.get("api_access"):
        raise AppError(
            403,
            "plan_upgrade_required",
            "API access requires the Business plan",
            extra={"feature": "api_access"},
        )
    active = (
        await db.execute(
            select(func.count())
            .select_from(ApiKey)
            .where(ApiKey.organization_id == org_id, ApiKey.revoked_at.is_(None))
        )
    ).scalar_one()
    if active >= MAX_ACTIVE_KEYS:
        raise AppError(409, "api_key_limit", f"At most {MAX_ACTIVE_KEYS} active API keys per organization")
    prefix = secrets.token_hex(5)
    raw = f"{API_KEY_PREFIX}{prefix}_{secrets.token_hex(24)}"
    key = ApiKey(
        organization_id=org_id,
        created_by=principal.user.id,
        name=body.name.strip(),
        prefix=prefix,
        key_hash=hash_api_key(raw),
        scopes=["scan"],
        expires_at=now_utc() + timedelta(days=body.expires_in_days) if body.expires_in_days else None,
    )
    db.add(key)
    await db.flush()
    audit(
        db,
        "org.api_key_created",
        principal=principal,
        target_type="api_key",
        target_id=key.id,
        organization_id=org_id,
        meta={"name": key.name, "prefix": prefix},
    )
    await db.commit()
    await db.refresh(key)
    return {**_key_out(key), "key": raw, "warning": "Copy this key now - it will not be shown again."}


@router.delete("/orgs/{org_id}/api-keys/{key_id}", status_code=204)
async def revoke_key(
    org_id: uuid.UUID,
    key_id: uuid.UUID,
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await require_org_role(db, principal, org_id, MANAGERS)
    key = await db.get(ApiKey, key_id)
    if key is None or key.organization_id != org_id:
        raise AppError(404, "not_found", "API key not found")
    if key.revoked_at is None:
        key.revoked_at = now_utc()
        audit(
            db,
            "org.api_key_revoked",
            principal=principal,
            target_type="api_key",
            target_id=key.id,
            organization_id=org_id,
            meta={"prefix": key.prefix},
        )
        await db.commit()
