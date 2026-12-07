"""Authentication endpoints: register, login, refresh rotation, logout, password reset, CSRF, me."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import REFRESH_COOKIE, Principal, get_principal, require_user
from app.core.email import send_email
from app.core.errors import AppError
from app.core.ratelimit import get_limiter
from app.core.security import (
    hash_password_async,
    needs_rehash,
    new_token,
    sha256_hex,
    utcnow,
    validate_password_strength,
    verify_password_async,
)
from app.models import Organization, OrganizationMember, PasswordResetToken, Session, User
from app.modules.auth.emails import password_changed_email, reset_email
from app.modules.auth.schemas import ForgotIn, LoginIn, MeOut, OrgMembershipOut, RegisterIn, ResetIn, UserOut
from app.modules.auth.service import (
    LOCK_MINUTES,
    LOCK_THRESHOLD,
    clear_auth_cookies,
    create_session,
    grant_role,
    new_user,
    revoke_all_sessions,
    rotate_refresh,
    set_auth_cookies,
    set_csrf_cookie,
)
from app.modules.billing.entitlements import get_entitlements, usage_today

router = APIRouter(prefix="/auth", tags=["auth"])

RESET_TTL_MINUTES = 30


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        locale=user.locale,
        theme=user.theme,
        roles=sorted(user.role_codes),
        created_at=user.created_at,
        is_admin="admin" in user.role_codes,
    )


def _password_error(code: str | None) -> None:
    if code:
        raise AppError(422, code, "Password does not meet the requirements", extra={"field": "password"})


@router.get("/csrf")
async def csrf(response: Response) -> dict[str, str]:
    """Issue a double-submit CSRF token (readable by JS, echoed in the X-CSRF-Token header)."""
    return {"csrf_token": set_csrf_cookie(response)}


@router.post("/register", status_code=201)
async def register(
    body: RegisterIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
) -> UserOut:
    await get_limiter().enforce(f"register:{principal.ip_hash}", get_settings().register_limit_per_hour, 3600)
    if not body.accept_terms:
        raise AppError(
            422, "terms_not_accepted", "You must accept the terms", extra={"field": "accept_terms"}
        )
    _password_error(validate_password_strength(body.password))
    email = body.email.lower().strip()
    exists = (await db.execute(select(User.id).where(User.email == email))).scalar_one_or_none()
    if exists is not None:
        raise AppError(
            409, "email_taken", "An account with this email already exists", extra={"field": "email"}
        )
    user = new_user(email, await hash_password_async(body.password), body.full_name, body.locale)
    db.add(user)
    await db.flush()
    await grant_role(db, user, "free_user")
    _, access, refresh = await create_session(db, user, principal)
    audit(db, "auth.register", actor_user_id=user.id, target_type="user", target_id=user.id)
    await db.commit()
    await db.refresh(user, ["roles"])
    set_auth_cookies(response, access, refresh)
    set_csrf_cookie(response)
    return user_out(user)


@router.post("/login")
async def login(
    body: LoginIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
) -> UserOut:
    email = body.email.lower().strip()
    limiter = get_limiter()
    await limiter.enforce(f"login-ip:{principal.ip_hash}", 30, 300)
    await limiter.enforce(f"login-email:{sha256_hex(email)}", 10, 300)
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    now = utcnow()
    if user is not None and user.locked_until is not None and user.locked_until > now:
        raise AppError(
            423,
            "account_locked",
            "Too many failed attempts. Try again later.",
            extra={"locked_until": user.locked_until.isoformat()},
        )
    valid = await verify_password_async(body.password, user.password_hash if user else None)
    if user is None or not valid or not user.is_active or user.deleted_at is not None:
        if user is not None:
            user.failed_login_count += 1
            if user.failed_login_count >= LOCK_THRESHOLD:
                user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                user.failed_login_count = 0
                audit(db, "auth.account_locked", actor_user_id=user.id, target_type="user", target_id=user.id)
            audit(db, "auth.login_failed", actor_user_id=user.id, target_type="user", target_id=user.id)
            await db.commit()
        raise AppError(401, "invalid_credentials", "Invalid email or password")
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if needs_rehash(user.password_hash):
        user.password_hash = await hash_password_async(body.password)
    _, access, refresh = await create_session(db, user, principal)
    audit(db, "auth.login", actor_user_id=user.id, target_type="user", target_id=user.id)
    await db.commit()
    set_auth_cookies(response, access, refresh)
    set_csrf_cookie(response)
    return user_out(user)


@router.post("/refresh")
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
) -> UserOut:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise AppError(401, "invalid_refresh", "Session expired, please log in again")
    try:
        user, access, new_refresh = await rotate_refresh(db, raw, principal)
    except AppError:
        clear_auth_cookies(response)
        raise
    await db.commit()
    set_auth_cookies(response, access, new_refresh)
    return user_out(user)


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
) -> Response:
    raw = request.cookies.get(REFRESH_COOKIE)
    sess = None
    if raw:
        sess = (
            await db.execute(select(Session).where(Session.refresh_token_hash == sha256_hex(raw)))
        ).scalar_one_or_none()
    if sess is None and principal.session_id is not None:
        sess = await db.get(Session, principal.session_id)
    if sess is not None and sess.revoked_at is None:
        sess.revoked_at = utcnow()
        audit(db, "auth.logout", actor_user_id=sess.user_id, target_type="session", target_id=sess.id)
        await db.commit()
    resp = Response(status_code=204)
    clear_auth_cookies(resp)
    return resp


@router.post("/forgot-password", status_code=202)
async def forgot_password(
    body: ForgotIn, db: AsyncSession = Depends(get_db), principal: Principal = Depends(get_principal)
) -> dict[str, str]:
    await get_limiter().enforce(f"forgot-ip:{principal.ip_hash}", 10, 3600)
    email = body.email.lower().strip()
    await get_limiter().enforce(f"forgot-email:{sha256_hex(email)}", 3, 3600)
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is not None and user.is_active and user.deleted_at is None:
        raw = new_token(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=sha256_hex(raw),
                expires_at=utcnow() + timedelta(minutes=RESET_TTL_MINUTES),
            )
        )
        audit(
            db, "auth.password_reset_requested", actor_user_id=user.id, target_type="user", target_id=user.id
        )
        await db.commit()
        link = f"{get_settings().public_base_url.rstrip('/')}/{body.locale}/reset-password?token={raw}"
        await send_email(user.email, *reset_email(body.locale, link, RESET_TTL_MINUTES))
    # Same response whether or not the account exists (prevents account enumeration).
    return {"status": "accepted"}


@router.post("/reset-password")
async def reset_password(
    body: ResetIn, db: AsyncSession = Depends(get_db), principal: Principal = Depends(get_principal)
) -> dict[str, str]:
    await get_limiter().enforce(f"reset-ip:{principal.ip_hash}", 20, 3600)
    tok = (
        await db.execute(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == sha256_hex(body.token))
        )
    ).scalar_one_or_none()
    now = utcnow()
    if tok is None or tok.used_at is not None or tok.expires_at < now:
        raise AppError(400, "invalid_reset_token", "This reset link is invalid or has expired")
    _password_error(validate_password_strength(body.password))
    user = await db.get(User, tok.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AppError(400, "invalid_reset_token", "This reset link is invalid or has expired")
    user.password_hash = await hash_password_async(body.password)
    user.failed_login_count = 0
    user.locked_until = None
    tok.used_at = now
    await revoke_all_sessions(db, user.id)
    audit(db, "auth.password_reset", actor_user_id=user.id, target_type="user", target_id=user.id)
    await db.commit()
    # Tells the owner if someone else got into the mailbox and reset the password.
    await send_email(user.email, *password_changed_email(body.locale))
    return {"status": "ok"}


@router.get("/me")
async def me(principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)) -> MeOut:
    user = principal.user
    assert user is not None
    ent = await get_entitlements(db, principal)
    rows = (
        await db.execute(
            select(Organization, OrganizationMember.role)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == user.id)
            .order_by(Organization.name)
        )
    ).all()
    orgs = [OrgMembershipOut(organization_id=o.id, name=o.name, slug=o.slug, role=r) for o, r in rows]
    return MeOut(
        user=user_out(user),
        plan={"code": ent.plan_code, "name": ent.plan_name, "subject": ent.subject, "entitlements": ent.data},
        organizations=orgs,
        usage_today=await usage_today(db, principal.subject_key),
    )
