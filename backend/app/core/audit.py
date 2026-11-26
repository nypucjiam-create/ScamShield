from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redaction import redact
from app.models import AuditLog

if TYPE_CHECKING:
    from app.core.deps import Principal


def _clean(meta: dict[str, Any] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in (meta or {}).items():
        out[k] = redact(v) if isinstance(v, str) else v
    return out


def audit(
    db: AsyncSession,
    action: str,
    *,
    principal: Principal | None = None,
    actor_user_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: object | None = None,
    organization_id: uuid.UUID | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    """Add an audit record to the current transaction (committed together with the change)."""
    actor_type = "system"
    ip_hash = ua = None
    if principal is not None:
        actor_type = principal.kind if principal.kind != "guest" else "guest"
        actor_user_id = actor_user_id or (principal.user.id if principal.user else None)
        ip_hash = principal.ip_hash
        ua = principal.user_agent[:255] if principal.user_agent else None
        organization_id = organization_id or principal.org_id
    elif actor_user_id is not None:
        actor_type = "user"
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            actor_type=actor_type,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            organization_id=organization_id,
            ip_hash=ip_hash,
            user_agent=ua,
            meta=_clean(meta),
        )
    )
