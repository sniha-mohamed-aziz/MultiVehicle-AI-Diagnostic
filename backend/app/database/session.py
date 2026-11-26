"""Database abstraction. SQLite by default; PostgreSQL via DATABASE_URL."""
from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None) -> Engine:
    url = url or get_settings().database_url
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url in ("sqlite://", "sqlite:///"):
            kwargs["poolclass"] = StaticPool
        return create_engine(url, **kwargs)
    return create_engine(url, pool_pre_ping=True)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db(bind: Engine | None = None) -> None:
    from app import models  # noqa: F401  (register tables)

    eng = bind or engine
    Base.metadata.create_all(eng)
    ensure_columns(eng)


# Columns added after the first release. create_all() never alters existing tables, so these are added
# idempotently at startup (a real migration tool such as Alembic is the recommended next step).
_ADDED_COLUMNS: dict[str, dict[str, str]] = {
    "customers": {"owner_uid": "VARCHAR(128)"},
    "vehicles": {"owner_uid": "VARCHAR(128)"},
    "diagnostics": {"owner_uid": "VARCHAR(128)", "owner_name": "VARCHAR(120)"},
    "reports": {"issued_by_uid": "VARCHAR(128)", "issued_by_name": "VARCHAR(120)"},
}


def ensure_columns(eng: Engine) -> None:
    insp = inspect(eng)
    with eng.begin() as conn:
        for table, cols in _ADDED_COLUMNS.items():
            existing = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
            if "owner_uid" in cols:
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_owner_uid ON {table} (owner_uid)"))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
