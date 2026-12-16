"""SQLAlchemy 2.0 database engine, session factory, and cross-dialect immutability triggers."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool, StaticPool

from src.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all 17 normalized PayLink tables."""


def build_engine(database_url: str | None = None) -> Engine:
    url = database_url or get_settings().database_url
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False, "timeout": 30}
        if ":memory:" in url:
            engine = create_engine(
                url,
                connect_args=connect_args,
                poolclass=StaticPool,
                future=True,
            )
        else:
            engine = create_engine(url, connect_args=connect_args, poolclass=NullPool, future=True)

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_conn: object, _record: object) -> None:
            cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()

        return engine

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=30,
        max_overflow=70,
        future=True,
    )


def ensure_schema_extensions(engine: Engine) -> None:
    """Idempotently add backward-compatible columns (e.g. users.email) on existing databases."""
    dialect = engine.dialect.name
    with engine.begin() as conn:
        if dialect == "postgresql":
            conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(255);"))
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email "
                    "ON users (email) WHERE email IS NOT NULL;"
                )
            )
        elif dialect == "sqlite":
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(users)"))}
            if cols and "email" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR(255);"))
                conn.execute(
                    text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email);")
                )


def ensure_immutability_triggers(engine: Engine) -> None:
    """Install database-level append-only triggers blocking UPDATE/DELETE on ledger_entries & audit_logs."""
    dialect = engine.dialect.name
    with engine.begin() as conn:
        if dialect == "postgresql":
            conn.execute(
                text(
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
            for table in ("ledger_entries", "audit_logs"):
                conn.execute(text(f"DROP TRIGGER IF EXISTS trg_immutable_{table} ON {table};"))
                conn.execute(
                    text(
                        f"""
                        CREATE TRIGGER trg_immutable_{table}
                        BEFORE UPDATE OR DELETE ON {table}
                        FOR EACH ROW EXECUTE FUNCTION prevent_append_only_mutation();
                        """
                    )
                )
        elif dialect == "sqlite":
            for table in ("ledger_entries", "audit_logs"):
                conn.execute(
                    text(
                        f"""
                        CREATE TRIGGER IF NOT EXISTS trg_no_update_{table}
                        BEFORE UPDATE ON {table}
                        BEGIN
                            SELECT RAISE(ABORT, 'Table {table} is append-only: UPDATE is prohibited');
                        END;
                        """
                    )
                )
                conn.execute(
                    text(
                        f"""
                        CREATE TRIGGER IF NOT EXISTS trg_no_delete_{table}
                        BEFORE DELETE ON {table}
                        BEGIN
                            SELECT RAISE(ABORT, 'Table {table} is append-only: DELETE is prohibited');
                        END;
                        """
                    )
                )


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _session_factory


def reset_engine(database_url: str | None = None) -> Engine:
    """Reset module-level engine (primarily used by tests when switching DB URLs)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = build_engine(database_url)
    _session_factory = sessionmaker(
        bind=_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return _engine


def get_db() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
