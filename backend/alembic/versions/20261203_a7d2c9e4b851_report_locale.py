"""report locale

Revision ID: a7d2c9e4b851
Revises: c1e4a0f67311
Create Date: 2026-12-03 10:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7d2c9e4b851"
down_revision: str | None = "c1e4a0f67311"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("reports", sa.Column("locale", sa.String(length=2), nullable=True))


def downgrade() -> None:
    op.drop_column("reports", "locale")
