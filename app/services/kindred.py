from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.rate_limit import RateLimit
from app.models.kindred import Kindred
from app.models.user import User
from app.services.user_code import is_valid_user_code, normalize_user_code

# Per user. The daily limit is what stops someone guessing codes
minute_limit = RateLimit(limit=10, window_seconds=60)
daily_limit = RateLimit(limit=100, window_seconds=86_400)


def find_by_code(db: Session, user: User, raw_code: str) -> dict:
    code = normalize_user_code(raw_code)
    if not is_valid_user_code(code):
        raise HTTPException(status_code=400, detail="invalid_user_code")
    minute_limit.check(str(user.id))
    daily_limit.check(str(user.id))

    found = db.scalar(select(User).where(User.user_code == code))
    # your own code looks the same as an unknown one
    if found is None or found.id == user.id:
        raise HTTPException(status_code=404, detail="user_code_not_found")
    return user_card(found)


def user_card(user: User) -> dict:
    """What one user may see of another."""
    return {
        "id": user.id,
        "first_name": user.first_name,
        "last_initial": user.last_name[0].upper() if user.last_name else None,
        "avatar": user.avatar,
    }


def _entry(row: Kindred, other: User) -> dict:
    return {"user": user_card(other), "groups": row.groups, "created_at": row.created_at}


def list_kindred(db: Session, user: User) -> dict:
    rows = db.execute(
        select(Kindred, User)
        .join(User, User.id == Kindred.kindred_id)
        .where(Kindred.user_id == user.id)
        .order_by(func.lower(User.first_name), func.lower(User.last_name))
    )
    return {"items": [_entry(row, other) for row, other in rows]}


def save_kindred(db: Session, user: User, other_id, groups: list[str]) -> dict:
    """Saves the person, or replaces their groups if already saved."""
    if other_id == user.id:
        raise HTTPException(status_code=400, detail="cannot_add_self")
    other = db.get(User, other_id)
    if other is None:
        raise HTTPException(status_code=404, detail="user_not_found")
    # one statement, so saving the same person twice at once cannot fail
    db.execute(
        insert(Kindred)
        .values(user_id=user.id, kindred_id=other_id, groups=groups)
        .on_conflict_do_update(
            index_elements=[Kindred.user_id, Kindred.kindred_id], set_={"groups": groups}
        )
    )
    return _entry(db.get(Kindred, (user.id, other_id)), other)


def remove_kindred(db: Session, user: User, other_id) -> None:
    db.execute(delete(Kindred).where(Kindred.user_id == user.id, Kindred.kindred_id == other_id))
