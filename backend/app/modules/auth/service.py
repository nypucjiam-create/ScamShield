from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import ACCESS_COOKIE, REFRESH_COOKIE, Principal
from app.core.errors import AppError
from app.core.middleware import CSRF_COOKIE
from app.core.security import (
    create_access_token,
    hash_password,
    new_token,
    sha256_hex,
    utcnow,
)
from app.models import Role, Session, User, UserRole

LOCK_THRESHOLD = 8
LOCK_MINUTES = 15


def set_auth_cookies(response: Response, access: str, refresh: str) -> None:
    s = get_settings()
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        max_age=s.access_token_minutes * 60,
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        max_age=s.refresh_token_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite="strict",
        path="/api/v1/auth",
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")


def set_csrf_cookie(response: Response) -> str:
    token = new_token(24)
    s = get_settings()
    response.set_cookie(
        CSRF_COOKIE,
        token,
        max_age=7 * 86400,
        httponly=False,
        secure=s.cookie_secure,
        samesite="lax",
        path="/",
    )
    return token


async def grant_role(db: AsyncSession, user: User, code: str) -> None:
    role = (await db.execute(select(Role).where(Role.code == code))).scalar_one_or_none()
    if role is None:
        return
    exists = await db.get(UserRole, (user.id, role.id))
    if exists is None:
        db.add(UserRole(user_id=user.id, role_id=role.id))


async def revoke_role(db: AsyncSession, user_id: uuid.UUID, code: str) -> None:
    role = (await db.execute(select(Role).where(Role.code == code))).scalar_one_or_none()
    if role is None:
        return
    link = await db.get(UserRole, (user_id, role.id))
    if link is not None:
        await db.delete(link)


async def create_session(
    db: AsyncSession, user: User, principal: Principal, family_id: uuid.UUID | None = None
) -> tuple[Session, str, str]:
    refresh = new_token(40)
    sess = Session(
        id=uuid.uuid4(),
        user_id=user.id,
        family_id=family_id or uuid.uuid4(),
        refresh_token_hash=sha256_hex(refresh),
        user_agent=(principal.user_agent or "")[:255],
        ip_hash=principal.ip_hash,
        expires_at=utcnow() + timedelta(days=get_settings().refresh_token_days),
    )
    db.add(sess)
    await db.flush()
    access = create_access_token(user.id, sess.id)
    return sess, access, refresh


async def rotate_refresh(db: AsyncSession, raw_refresh: str, principal: Principal) -> tuple[User, str, str]:
    sess = (
        await db.execute(select(Session).where(Session.refresh_token_hash == sha256_hex(raw_refresh)))
    ).scalar_one_or_none()
    now = utcnow()
    if sess is None:
        raise AppError(401, "invalid_refresh", "Session expired, please log in again")
    if sess.revoked_at is not None:
        if sess.replaced_by_id is not None:
            # Reuse of a rotated token: assume theft and revoke the entire session family.
            await db.execute(
                update(Session)
                .where(Session.family_id == sess.family_id, Session.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            audit(
                db,
                "auth.refresh_reuse_detected",
                actor_user_id=sess.user_id,
                target_type="session",
                target_id=sess.family_id,
            )
            await db.commit()
        raise AppError(401, "invalid_refresh", "Session expired, please log in again")
    if sess.expires_at < now:
        raise AppError(401, "invalid_refresh", "Session expired, please log in again")
    user = await db.get(User, sess.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AppError(401, "invalid_refresh", "Session expired, please log in again")
    new_sess, access, refresh = await create_session(db, user, principal, family_id=sess.family_id)
    sess.revoked_at = now
    sess.replaced_by_id = new_sess.id
    return user, access, refresh


async def revoke_all_sessions(
    db: AsyncSession, user_id: uuid.UUID, except_family: uuid.UUID | None = None
) -> None:
    q = update(Session).where(Session.user_id == user_id, Session.revoked_at.is_(None))
    if except_family is not None:
        q = q.where(Session.family_id != except_family)
    await db.execute(q.values(revoked_at=utcnow()))


def new_user(email: str, password: str, full_name: str, locale: str) -> User:
    return User(
        email=email.lower().strip(),
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        locale=locale,
    )
