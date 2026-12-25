from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from app.db.database import DbSession

router = APIRouter()


@router.get("")
def health():
    return {"status": "ok"}


@router.get("/db")
def health_db(db: DbSession):
    """Checks the database connection."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ok", "database": "connected"}
