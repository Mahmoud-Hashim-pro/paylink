"""Initial 17 normalized PayLink tables plus append-only immutability triggers.

Revision ID: 0001_initial_17_tables
Revises:
Create Date: 2026-12-07 11:42:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial_17_tables"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    from src.infrastructure import models  # noqa: F401
    from src.infrastructure.database import Base, ensure_immutability_triggers

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    if bind.dialect.name == "postgresql":
        op.execute(
            sa.text(
                """
                CREATE OR REPLACE FUNCTION prevent_append_only_mutation()
                RETURNS trigger AS $$
                BEGIN
                    RAISE EXCEPTION 'Table % is append-only: UPDATE and DELETE are prohibited', TG_TABLE_NAME;
                END;
                $$ LANGUAGE plpgsql;
                """
            )
        )
        for tbl in ("ledger_entries", "audit_logs"):
            op.execute(sa.text(f"DROP TRIGGER IF EXISTS trg_immutable_{tbl} ON {tbl};"))
            op.execute(
                sa.text(
                    f"""
                    CREATE TRIGGER trg_immutable_{tbl}
                    BEFORE UPDATE OR DELETE ON {tbl}
                    FOR EACH ROW EXECUTE FUNCTION prevent_append_only_mutation();
                    """
                )
            )
    else:
        ensure_immutability_triggers(bind.engine)


def downgrade() -> None:
    from src.infrastructure import models  # noqa: F401
    from src.infrastructure.database import Base

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for tbl in ("ledger_entries", "audit_logs"):
            op.execute(sa.text(f"DROP TRIGGER IF EXISTS trg_immutable_{tbl} ON {tbl};"))
        op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_append_only_mutation();"))
    Base.metadata.drop_all(bind=bind)
