import base64
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.block import Block
from app.models.library import Collection, Dua
from app.models.share import Share
from app.models.user import User
from app.schemas.share import CreateShareRequest

SHARES_PER_DAY = 100


def _public_dua(row: Dua) -> dict:
    # who shared it with the sender is not passed on
    return {key: value for key, value in row.data.items() if key != "sharedBy"}


def _snapshot(db: Session, user: User, body: CreateShareRequest) -> dict:
    """The copy the recipient gets. Duas and collections must already be synced."""
    if body.type == "journal":
        return {"type": "journal", "journal": body.journal.model_dump(by_alias=True)}

    model = Dua if body.type == "dua" else Collection
    row = db.get(model, (user.id, body.target_id))
    if row is None or row.deleted_at:
        raise HTTPException(status_code=404, detail="target_not_found")
    if body.type == "dua":
        return {"type": "dua", "dua": _public_dua(row)}

    own = {
        dua.id: dua
        for dua in db.scalars(select(Dua).where(Dua.owner_id == user.id, Dua.id.in_(row.dua_ids)))
    }
    duas = []
    for dua_id in row.dua_ids:  # keeps the order
        dua = own.get(dua_id)
        if dua is None:  # not one of the sender's, so it is built in
            duas.append({"builtinId": dua_id})
        elif not dua.deleted_at:
            duas.append({"dua": _public_dua(dua)})
    return {"type": "collection", "collection": {"name": row.name, "iconKey": row.icon_key}, "duas": duas}


def create_shares(db: Session, user: User, body: CreateShareRequest) -> dict:
    snapshot = _snapshot(db, user, body)
    recipients = list(dict.fromkeys(body.recipient_ids))

    since = datetime.now(timezone.utc) - timedelta(days=1)
    sent_today = db.scalar(
        select(func.count()).select_from(Share).where(Share.sender_id == user.id, Share.created_at > since)
    )
    if sent_today + len(recipients) > SHARES_PER_DAY:
        raise HTTPException(status_code=429, detail="rate_limited", headers={"Retry-After": "3600"})

    existing = set(db.scalars(select(User.id).where(User.id.in_(recipients))))
    # the people here who have blocked the sender
    blockers = set(db.scalars(
        select(Block.blocker_id).where(Block.blocked_id == user.id, Block.blocker_id.in_(recipients))
    ))
    shares, skipped = [], []
    for recipient_id in recipients:
        reason = None
        if recipient_id == user.id:
            reason = "self"
        elif recipient_id not in existing:
            reason = "user_not_found"
        else:
            # stored as already declined: it never reaches them, and the reply looks like any other
            answered = {}
            if recipient_id in blockers:
                answered = {"status": "declined", "responded_at": datetime.now(timezone.utc)}
            # does nothing when the same item is already waiting, even if two requests arrive at once
            share = db.scalar(
                insert(Share)
                .values(type=body.type, target_id=body.target_id, sender_id=user.id,
                        recipient_id=recipient_id, snapshot=snapshot, **answered)
                .on_conflict_do_nothing()
                .returning(Share)
            )
            if share is None:
                reason = "already_pending"
            else:
                shares.append(share)
        if reason:
            skipped.append({"recipient_id": recipient_id, "reason": reason})
    return {"shares": shares, "skipped": skipped}


def _fields(share: Share) -> dict:
    return {
        "id": share.id,
        "type": share.type,
        "target_id": share.target_id,
        "status": share.status,
        "created_at": share.created_at,
        "responded_at": share.responded_at,
    }


def _page(db: Session, query, cursor: str | None, limit: int):
    """Newest first. The cursor says where the last page ended."""
    if cursor:
        try:
            created_at, share_id = base64.urlsafe_b64decode(cursor).decode().split("|")
            after = (datetime.fromisoformat(created_at), UUID(share_id))
        except ValueError:
            raise HTTPException(status_code=422, detail="validation_failed")
        query = query.where(tuple_(Share.created_at, Share.id) < after)
    rows = db.execute(query.order_by(Share.created_at.desc(), Share.id.desc()).limit(limit + 1)).all()
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        last = rows[-1][0]
        next_cursor = base64.urlsafe_b64encode(f"{last.created_at.isoformat()}|{last.id}".encode()).decode()
    return rows, next_cursor


def inbox(db: Session, user: User, cursor: str | None, limit: int) -> dict:
    query = (
        select(Share, User)
        .join(User, User.id == Share.sender_id)
        .where(Share.recipient_id == user.id, Share.status == "pending",
               # covers a share sent at the same moment as the block
               Share.sender_id.not_in(select(Block.blocked_id).where(Block.blocker_id == user.id)))
    )
    rows, next_cursor = _page(db, query, cursor, limit)
    items = [{**_fields(share), "sender": sender, "snapshot": share.snapshot} for share, sender in rows]
    return {"items": items, "next_cursor": next_cursor}


def sent(db: Session, user: User, status: str | None, cursor: str | None, limit: int) -> dict:
    query = select(Share, User).join(User, User.id == Share.recipient_id).where(Share.sender_id == user.id)
    if status:
        query = query.where(Share.status == status)
    rows, next_cursor = _page(db, query, cursor, limit)
    blockers = set(db.scalars(select(Block.blocker_id).where(Block.blocked_id == user.id)))

    def card(other: User):
        if other.id not in blockers:
            return other
        # someone who blocked you no longer shows you their last name
        return {"id": other.id, "first_name": other.first_name, "avatar": other.avatar}

    items = [{**_fields(share), "recipient": card(recipient)} for share, recipient in rows]
    return {"items": items, "next_cursor": next_cursor}


def _received(db: Session, user_id, share_id) -> Share:
    """A share sent to this user, locked so it can only be answered once. Others look as if they do not exist."""
    share = db.scalar(
        select(Share).where(Share.id == share_id, Share.recipient_id == user_id).with_for_update()
    )
    if share is None:
        raise HTTPException(status_code=404, detail="not_found")
    return share


def _answer(share: Share, status: str) -> None:
    if share.status != "pending":
        raise HTTPException(status_code=409, detail="share_already_answered")
    share.status = status
    share.responded_at = datetime.now(timezone.utc)


def accept_journal(db: Session, user: User, share_id) -> dict:
    share = _received(db, user.id, share_id)
    if share.type != "journal":  # duas and collections are accepted in POST /library/batch
        raise HTTPException(status_code=422, detail="validation_failed")
    if share.status != "accepted":  # accepted already: the app is asking again after a lost reply
        _answer(share, "accepted")
    return _fields(share)


def decline(db: Session, user: User, share_id) -> dict:
    share = _received(db, user.id, share_id)
    _answer(share, "declined")
    return _fields(share)


def accept_in_batch(db: Session, user_id, share_id, saved_senders: set) -> str:
    """
    Called by POST /library/batch. `saved_senders` are the sharedBy ids of the items in that batch.
    A share that is gone or declined is "rejected", not an error: an error would stop the whole batch,
    and the phone would fail to sync every time it tried again.
    """
    share = db.scalar(
        select(Share).where(Share.id == share_id, Share.recipient_id == user_id).with_for_update()
    )
    if share is None or share.status == "declined":
        return "rejected"
    if share.status == "accepted":
        return "applied"  # the same batch sent again after a lost reply
    if share.type == "journal" or share.sender_id not in saved_senders:
        raise HTTPException(status_code=422, detail="validation_failed")
    _answer(share, "accepted")
    return "applied"
