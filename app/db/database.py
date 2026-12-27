from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,  # drops stale connections before reuse
    echo=settings.DEBUG,  # logs all SQL when DEBUG is true
    hide_parameters=True,  # keeps users' data out of logs and errors
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Every model inherits from this."""


@contextmanager
def get_db():
    """
    Yields a Session and handles commit / rollback / close.

    Usage:
        with get_db() as db:
            db.add(some_model_instance)
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db_dependency():
    """get_db written for FastAPI. Routes use it through DbSession."""
    with get_db() as db:
        yield db


# scope="function" commits before the reply is sent, so a failed commit is never reported as success.
# Always use this alias: mixing scopes would give one request two sessions.
DbSession = Annotated[Session, Depends(get_db_dependency, scope="function")]


def init_db():
    """
    Creates every missing table. Safe to call on every startup.
    On Supabase it also turns on row level security (with no policies), which closes
    Supabase's public REST API for these tables. The server connects directly as the
    database owner, which skips RLS, so nothing changes for it.
    """
    from app import models  # noqa: F401  (registers the tables on Base)

    Base.metadata.create_all(bind=engine)

    if engine.dialect.name == "postgresql":
        with engine.connect() as conn:
            for table in Base.metadata.tables:
                conn.execute(text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
            conn.commit()

    print("Database initialised successfully")
