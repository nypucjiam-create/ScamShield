"""Principal resolution (who is calling) and authorization dependencies."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from fastapi import Depends, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.core.ratelimit import get_limiter
from app.core.security import constant_time_eq, decode_access_token, hash_ip, hmac_hex
from app.models import ApiKey, OrganizationMember, Session, User

ACCESS_COOKIE = "ss_access"
REFRESH_COOKIE = "ss_refresh"
API_KEY_PREFIX = "ssk_"


@dataclass
class Principal:
    kind: str  # guest | user | api_key
    user: User | None = None
    session_id: uuid.UUID | None = None
    org_id: uuid.UUID | None = None
    org_role: str | None = None
    api_key: ApiKey | None = None
    ip: str | None = None
    user_agent: str | None = None
    extras: dict[str, object] = field(default_factory=dict)

    @property
    def ip_hash(self) -> str | None:
        return hash_ip(self.ip)

    @property
    def is_authenticated(self) -> bool:
        return self.kind in ("user", "api_key")

    @property
    def is_admin(self) -> bool:
        return self.user is not None and "admin" in self.user.role_codes

    @property
    def user_id(self) -> uuid.UUID | None:
        return self.user.id if self.user else None

    @property
    def subject_key(self) -> str:
        if self.org_id:
            return f"o:{self.org_id}"
        if self.user:
            return f"u:{self.user.id}"
        return f"g:{self.ip_hash}"


def client_ip(request: Request) -> str | None:
    settings = get_settings()
    if settings.trust_forwarded_for:
        # Each proxy appends the address it saw, so only the last `hops` entries are ours.
        # Everything to the left was written by the caller and would let a guest mint new quotas.
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(chain) >= settings.trusted_proxy_hops:
            return chain[-settings.trusted_proxy_hops][:64]
    return request.client.host if request.client else None


def hash_api_key(raw: str) -> str:
    return hmac_hex(get_settings().api_key_pepper, raw)


async def _principal_from_api_key(db: AsyncSession, raw: str, request: Request) -> Principal:
    parts = raw.split("_")
    if len(parts) != 3 or not raw.startswith(API_KEY_PREFIX):
        raise AppError(401, "invalid_api_key", "Invalid API key")
    prefix = parts[1]
    key = (await db.execute(select(ApiKey).where(ApiKey.prefix == prefix))).scalar_one_or_none()
    now = datetime.now(UTC)
    if (
        key is None
        or not constant_time_eq(key.key_hash, hash_api_key(raw))
        or key.revoked_at is not None
        or (key.expires_at is not None and key.expires_at < now)
    ):
        raise AppError(401, "invalid_api_key", "Invalid API key")
    await get_limiter().enforce(f"apikey:{key.id}", 60, 60)
    await db.execute(update(ApiKey).where(ApiKey.id == key.id).values(last_used_at=now))
    await db.commit()
    return Principal(
        kind="api_key",
        api_key=key,
        org_id=key.organization_id,
        org_role="api",
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


async def resolve_principal(request: Request, db: AsyncSession) -> Principal:
    ip = client_ip(request)
    ua = request.headers.get("user-agent")
    raw_key = request.headers.get("x-api-key")
    if raw_key:
        return await _principal_from_api_key(db, raw_key.strip(), request)

    token = request.cookies.get(ACCESS_COOKIE)
    claims = decode_access_token(token) if token else None
    if not claims:
        return Principal(kind="guest", ip=ip, user_agent=ua)
    try:
        uid = uuid.UUID(claims["sub"])
        sid = uuid.UUID(claims["sid"])
    except (ValueError, KeyError):
        return Principal(kind="guest", ip=ip, user_agent=ua)
    now = datetime.now(UTC)
    sess = await db.get(Session, sid)
    if sess is None or sess.user_id != uid or sess.revoked_at is not None or sess.expires_at < now:
        return Principal(kind="guest", ip=ip, user_agent=ua)
    user = await db.get(User, uid)
    if user is None or not user.is_active or user.deleted_at is not None:
        return Principal(kind="guest", ip=ip, user_agent=ua)

    principal = Principal(kind="user", user=user, session_id=sid, ip=ip, user_agent=ua)
    org_header = request.headers.get("x-org-id")
    if org_header:
        try:
            org_id = uuid.UUID(org_header)
        except ValueError:
            raise AppError(400, "invalid_org", "Invalid organization id")
        role = await get_member_role(db, org_id, user.id)
        if role is None:
            raise AppError(404, "not_found", "organization not found")
        principal.org_id = org_id
        principal.org_role = role
    return principal


async def get_member_role(db: AsyncSession, org_id: uuid.UUID, user_id: uuid.UUID) -> str | None:
    return (
        await db.execute(
            select(OrganizationMember.role).where(
                OrganizationMember.organization_id == org_id, OrganizationMember.user_id == user_id
            )
        )
    ).scalar_one_or_none()


async def get_principal(request: Request, db: AsyncSession = Depends(get_db)) -> Principal:
    cached = getattr(request.state, "principal", None)
    if cached is not None:
        return cached
    p = await resolve_principal(request, db)
    request.state.principal = p
    return p


async def require_user(principal: Principal = Depends(get_principal)) -> Principal:
    if principal.kind != "user" or principal.user is None:
        raise AppError(401, "unauthorized", "Authentication required")
    return principal


async def require_authenticated(principal: Principal = Depends(get_principal)) -> Principal:
    if not principal.is_authenticated:
        raise AppError(401, "unauthorized", "Authentication required")
    return principal


async def require_admin(principal: Principal = Depends(require_user)) -> Principal:
    if not principal.is_admin:
        # 404 instead of 403: do not reveal that the admin surface exists to normal users.
        raise AppError(404, "not_found", "Not found")
    return principal


async def require_org_role(
    db: AsyncSession, principal: Principal, org_id: uuid.UUID, allowed: tuple[str, ...]
) -> str:
    """Membership check for /orgs/{org_id}/... routes. Non-members get 404 (tenant isolation)."""
    if principal.user is None:
        raise AppError(401, "unauthorized", "Authentication required")
    role = await get_member_role(db, org_id, principal.user.id)
    if role is None:
        raise AppError(404, "not_found", "organization not found")
    if role not in allowed:
        raise AppError(403, "insufficient_org_role", "Your organization role does not allow this action")
    return role
