from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.block import Block
from app.models.share import Share
from app.models.user import User


def has_blocked(db: Session, blocker_id, blocked_id) -> bool:
    return db.get(Block, (blocker_id, blocked_id)) is not None


def list_blocks(db: Session, user: User) -> dict:
    rows = db.execute(
        select(Block, User)
        .join(User, User.id == Block.blocked_id)
        .where(Block.blocker_id == user.id)
        .order_by(Block.created_at.desc())
    )
    return {"items": [{"user": other, "created_at": row.created_at} for row, other in rows]}


def block_user(db: Session, user: User, other_id) -> None:
    """Blocking twice is fine. Shares from them that are still waiting are declined."""
    if other_id == user.id:
        raise HTTPException(status_code=400, detail="cannot_block_self")
    if db.get(User, other_id) is None:
        raise HTTPException(status_code=404, detail="user_not_found")
    db.execute(insert(Block).values(blocker_id=user.id, blocked_id=other_id).on_conflict_do_nothing())
    db.execute(
        update(Share)
        .where(Share.sender_id == other_id, Share.recipient_id == user.id, Share.status == "pending")
        .values(status="declined", responded_at=datetime.now(timezone.utc))
    )


def unblock_user(db: Session, user: User, other_id) -> None:
    db.execute(delete(Block).where(Block.blocker_id == user.id, Block.blocked_id == other_id))
