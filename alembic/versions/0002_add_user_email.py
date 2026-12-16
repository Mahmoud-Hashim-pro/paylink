"""Add nullable unique email column on users for email-or-phone authentication.

Revision ID: 0002_add_user_email
Revises: 0001_initial_17_tables
Create Date: 2026-12-16 20:02:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_add_user_email"
down_revision = "0001_initial_17_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(255);"))
        op.execute(
            sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email "
                "ON users (email) WHERE email IS NOT NULL;"
            )
        )
    elif bind.dialect.name == "sqlite":
        cols = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(users)"))}
        if "email" not in cols:
            op.add_column("users", sa.Column("email", sa.String(length=255), nullable=True))
            op.create_index("ix_users_email", "users", ["email"], unique=True)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP INDEX IF EXISTS ix_users_email;"))
        op.execute(sa.text("ALTER TABLE users DROP COLUMN IF EXISTS email;"))
