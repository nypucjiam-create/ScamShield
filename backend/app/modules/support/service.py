"""Support tickets shared by the public contact form, the sender's own view and the admin panel.

A ticket sent while signed in becomes a thread: the sender and the admins reply to each other, and
each side gets an in-app notification. Notifications carry no message text, only who and which ticket.
A ticket sent without an account has nobody to show replies to, so admins answer it by email.
"""

from __future__ import annotations

import uuid
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutil import now_utc
from app.models import Notification, Role, SupportTicket, TicketMessage, User, UserRole

STATUSES = ("open", "in_progress", "closed")
TicketStatus = Literal["open", "in_progress", "closed"]
MAX_BODY = 4000


def short(ticket: SupportTicket) -> str:
    return str(ticket.id)[:8]


async def admin_ids(db: AsyncSession) -> list[uuid.UUID]:
    rows = await db.execute(
        select(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.code == "admin", User.is_active.is_(True), User.deleted_at.is_(None))
    )
    return list(rows.scalars().all())


async def notify_admins(
    db: AsyncSession, ticket: SupportTicket, key: str, *, skip: uuid.UUID | None = None
) -> None:
    for uid in await admin_ids(db):
        if uid == skip:
            continue
        db.add(
            Notification(
                user_id=uid,
                type=key,
                severity="warning" if key == "false_positive_report" else "info",
                title_key=f"notifications.{key}",
                params={"name": ticket.name[:60], "ticket": short(ticket)},
                link=f"/admin#tickets/{ticket.id}",
            )
        )


def notify_sender(db: AsyncSession, ticket: SupportTicket, key: str, **params: Any) -> None:
    if ticket.user_id is None:
        return
    db.add(
        Notification(
            user_id=ticket.user_id,
            type=key,
            severity="info",
            title_key=f"notifications.{key}",
            params={"ticket": short(ticket), **params},
            link=f"/app/support#{ticket.id}",
        )
    )


async def thread(db: AsyncSession, ticket: SupportTicket) -> list[dict[str, Any]]:
    """The sender's first message, then every reply, oldest first. Admins are shown by role, not name."""
    rows = (
        (
            await db.execute(
                select(TicketMessage)
                .where(TicketMessage.ticket_id == ticket.id)
                .order_by(TicketMessage.created_at, TicketMessage.id)
            )
        )
        .scalars()
        .all()
    )
    first = {
        "id": f"{ticket.id}-0",
        "author": "user",
        "body": ticket.message,
        "created_at": ticket.created_at,
    }
    return [first] + [
        {"id": str(m.id), "author": m.author_role, "body": m.body, "created_at": m.created_at} for m in rows
    ]


def add_message(db: AsyncSession, ticket: SupportTicket, author: User, role: str, body: str) -> None:
    db.add(TicketMessage(ticket_id=ticket.id, author_user_id=author.id, author_role=role, body=body))
    ticket.updated_at = now_utc()
