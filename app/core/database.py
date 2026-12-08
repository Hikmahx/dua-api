from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings

settings = get_settings()

# Engine + session factory
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,  # drops stale connections before reuse
    echo=settings.DEBUG,  # logs all SQL when DEBUG is true
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Every ORM model inherits from this."""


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
    """
    FastAPI version of get_db, for Depends().

    Usage:
        @router.get("/items")
        def read_items(db: Session = Depends(get_db_dependency)):
            ...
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
