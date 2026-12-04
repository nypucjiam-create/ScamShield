"""Profile, password change, session management and account deletion (self-service)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import Principal, require_user
from app.core.errors import AppError, not_found
from app.core.security import hash_password_async, utcnow, validate_password_strength, verify_password_async
from app.models import (
    AIConversation,
    Notification,
    Organization,
    OrganizationMember,
    Scan,
    Session,
    Subscription,
    UserRole,
)
from app.modules.auth.router import user_out
from app.modules.auth.schemas import UserOut
from app.modules.auth.service import clear_auth_cookies, revoke_all_sessions

router = APIRouter(prefix="/users", tags=["users"])


class ProfilePatch(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    locale: Literal["kk", "ru", "en"] | None = None
    theme: Literal["light", "dark", "system"] | None = None


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class DeleteAccount(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirm: Literal["DELETE"]


class SessionOut(BaseModel):
    id: uuid.UUID
    user_agent: str
    created_at: datetime
    expires_at: datetime
    current: bool


@router.get("/me")
async def get_me(principal: Principal = Depends(require_user)) -> UserOut:
    assert principal.user is not None
    return user_out(principal.user)


@router.patch("/me")
async def patch_me(
    body: ProfilePatch, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> UserOut:
    user = principal.user
    assert user is not None
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(user, k, v.strip() if isinstance(v, str) and k == "full_name" else v)
    if changes:
        audit(
            db,
            "user.profile_updated",
            principal=principal,
            target_type="user",
            target_id=user.id,
            meta={"fields": sorted(changes)},
        )
    await db.commit()
    return user_out(user)


@router.post("/me/password")
async def change_password(
    body: PasswordChange, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    user = principal.user
    assert user is not None
    if not await verify_password_async(body.current_password, user.password_hash):
        raise AppError(
            400,
            "invalid_current_password",
            "Current password is incorrect",
            extra={"field": "current_password"},
        )
    err = validate_password_strength(body.new_password)
    if err:
        raise AppError(422, err, "Password does not meet the requirements", extra={"field": "new_password"})
    user.password_hash = await hash_password_async(body.new_password)
    current = await db.get(Session, principal.session_id) if principal.session_id else None
    await revoke_all_sessions(db, user.id, except_family=current.family_id if current else None)
    audit(db, "user.password_changed", principal=principal, target_type="user", target_id=user.id)
    await db.commit()
    return {"status": "ok"}


@router.get("/me/sessions")
async def list_sessions(
    principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> list[SessionOut]:
    now = utcnow()
    rows = (
        (
            await db.execute(
                select(Session)
                .where(
                    Session.user_id == principal.user_id,
                    Session.revoked_at.is_(None),
                    Session.expires_at > now,
                )
                .order_by(Session.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [
        SessionOut(
            id=s.id,
            user_agent=s.user_agent,
            created_at=s.created_at,
            expires_at=s.expires_at,
            current=s.id == principal.session_id,
        )
        for s in rows
    ]


@router.delete("/me/sessions/{session_id}", status_code=204)
async def revoke_session(
    session_id: uuid.UUID, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> Response:
    sess = await db.get(Session, session_id)
    if sess is None or sess.user_id != principal.user_id:
        raise not_found("session")
    if sess.revoked_at is None:
        sess.revoked_at = utcnow()
        audit(db, "user.session_revoked", principal=principal, target_type="session", target_id=sess.id)
        await db.commit()
    return Response(status_code=204)


@router.delete("/me", status_code=204)
async def delete_account(
    body: DeleteAccount, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> Response:
    """Self-service deletion: personal data is removed or anonymised; audit trail keeps only ids."""
    user = principal.user
    assert user is not None
    if not await verify_password_async(body.password, user.password_hash):
        raise AppError(400, "invalid_current_password", "Password is incorrect", extra={"field": "password"})
    owned = (await db.execute(select(Organization.id).where(Organization.owner_id == user.id))).first()
    if owned is not None:
        raise AppError(
            409, "org_owner_cannot_delete", "Transfer or delete your organization before deleting the account"
        )
    now = utcnow()
    await db.execute(delete(Scan).where(Scan.user_id == user.id, Scan.organization_id.is_(None)))
    await db.execute(delete(AIConversation).where(AIConversation.user_id == user.id))
    await db.execute(delete(Notification).where(Notification.user_id == user.id))
    await db.execute(delete(UserRole).where(UserRole.user_id == user.id))
    await db.execute(delete(OrganizationMember).where(OrganizationMember.user_id == user.id))
    subs = (
        await db.execute(
            select(Subscription).where(
                Subscription.user_id == user.id, Subscription.status.in_(("active", "past_due", "pending"))
            )
        )
    ).scalars()
    for sub in subs:
        sub.status = "canceled"
        sub.canceled_at = now
    await revoke_all_sessions(db, user.id)
    user.email = f"deleted-{user.id}@deleted.invalid"
    user.full_name = ""
    user.password_hash = "!"  # noqa: S105
    user.is_active = False
    user.deleted_at = now
    audit(db, "user.account_deleted", actor_user_id=user.id, target_type="user", target_id=user.id)
    await db.commit()
    resp = Response(status_code=204)
    clear_auth_cookies(resp)
    return resp
