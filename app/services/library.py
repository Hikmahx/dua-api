"""
The synced library: saves a batch of changes, and returns what changed. Each request is one transaction.
When saving, the latest change wins, and a tie goes to the server.
"""
from datetime import datetime, timezone

import nh3
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.library import (
    Collection,
    Dua,
    Favorites,
    JournalDua,
    JournalList,
    JournalOrder,
    SyncNumber,
)
from app.schemas.library import AcceptShare, Delete
from app.services import share as share_service

# The tags the app can show (see lib/rich-text.ts). Everything else, and every attribute, is removed
INFO_TAGS = {"p", "div", "br", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6", "b", "strong", "i", "em"}
NAME_MAX_LENGTH = 40
MAX_JOURNAL_LISTS = 10
# many rows per user, each with an id: the model, and its name in replies
ITEMS = {
    "dua": (Dua, "duas"),
    "collection": (Collection, "collections"),
    "journalList": (JournalList, "journal_lists"),
    "journalDua": (JournalDua, "journal_duas"),
}
# one row per user: the model, and its name in replies
SINGLES = {"favorites": (Favorites, "favorites"), "journalOrder": (JournalOrder, "journal_order")}
# what is wiped when an item is deleted
CONTENT = {
    "dua": ("data",),
    "collection": ("name", "icon_key", "dua_ids", "shared_by"),
    "journalList": ("name", "name_key", "dua_ids", "shared_by"),
    "journalDua": ("list_id", "text"),
}


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def next_change_seq(db: Session, user_id) -> int:
    """
    Adds 1 to the user's sync number, creating the row on the first sync. The row stays locked until the
    transaction ends, so two syncs from one user run one after the other.
    """
    statement = (
        insert(SyncNumber)
        .values(user_id=user_id, change_seq=1)
        .on_conflict_do_update(
            index_elements=[SyncNumber.user_id], set_={"change_seq": SyncNumber.change_seq + 1}
        )
        .returning(SyncNumber.change_seq)
    )
    return db.execute(statement).scalar_one()


def _current(kind: str, row) -> dict:
    """The stored copy, in the shape the app uses."""
    if kind in SINGLES:
        ids = {"duaIds": row.dua_ids} if kind == "favorites" else {"listIds": row.list_ids}
        return {**ids, "updatedAt": _iso(row.updated_at)}
    if row.deleted_at:
        return {"id": row.id, "deletedAt": _iso(row.deleted_at)}
    if kind == "dua":
        return row.data

    item = {"id": row.id, "updatedAt": _iso(row.updated_at)}
    if kind == "journalDua":
        return {**item, "listId": row.list_id, "text": row.text}
    item["duaIds"] = row.dua_ids
    if row.shared_by:
        item["sharedBy"] = str(row.shared_by)
    if kind == "collection":
        return {**item, "name": row.name, "iconKey": row.icon_key, "isUserCreated": True}
    return {**item, **({"name": row.name} if row.name else {"nameKey": row.name_key})}


def _free_name(db: Session, user_id, collection_id: str, name: str) -> str:
    """The same rule as the app: "Morning" becomes "Morning (2)", then "(3)"."""
    rows = db.scalars(
        select(Collection.name).where(
            Collection.owner_id == user_id,
            Collection.id != collection_id,
            Collection.deleted_at.is_(None),
        )
    )
    taken = {other.casefold() for other in rows}
    candidate, n = name, 2
    while candidate.casefold() in taken:
        suffix = f" ({n})"
        candidate = name[: NAME_MAX_LENGTH - len(suffix)].rstrip() + suffix
        n += 1
    return candidate


def _dua_json(item_id: str, data, updated_at: datetime) -> dict:
    stored = data.model_dump(mode="json", by_alias=True, exclude_none=True)
    if data.info is not None:
        stored["info"] = nh3.clean(data.info, tags=INFO_TAGS, attributes={})
    if data.origin != "shared":
        stored.pop("sharedBy", None)
    # collection is for pre-made collections only: the user's collections list their own duas
    return {**stored, "id": item_id, "collection": [], "updatedAt": _iso(updated_at)}


def _delete(row, kind: str, at: datetime, seq: int) -> None:
    """Keeps the row as a tombstone, so other devices learn about it. The content goes."""
    row.updated_at = row.deleted_at = at
    row.change_seq = seq
    for column in CONTENT[kind]:
        setattr(row, column, None)


def _delete_list_duas(db: Session, user_id, list_id: str, at: datetime, seq: int) -> None:
    """A deleted journal list takes its duas with it, so none are left without a list."""
    rows = db.scalars(
        select(JournalDua).where(JournalDua.owner_id == user_id, JournalDua.list_id == list_id)
    )
    for row in rows:
        _delete(row, "journalDua", at, seq)


def _journal_is_full(db: Session, user_id) -> bool:
    count = db.scalar(
        select(func.count())
        .select_from(JournalList)
        .where(JournalList.owner_id == user_id, JournalList.deleted_at.is_(None))
    )
    return count >= MAX_JOURNAL_LISTS


def _apply(db: Session, user_id, operation, seq: int, now: datetime) -> dict:
    """Applies one operation and returns its result."""
    kind = operation.type
    deleting = isinstance(operation, Delete)
    data = None if deleting else operation.data
    changed_at = operation.deleted_at if deleting else data.updated_at
    changed_at = min(changed_at, now)  # a fast phone clock cannot win every conflict

    if kind in SINGLES:
        model, item_id = SINGLES[kind][0], None
        row = db.get(model, user_id)
    else:
        model, item_id = ITEMS[kind][0], operation.id
        row = db.get(model, (user_id, item_id))
    result = {"type": kind, "id": item_id, "status": "applied"}

    if deleting and row is not None and row.deleted_at:
        return result  # already gone
    if row is not None and changed_at <= row.updated_at:
        return {**result, "status": "superseded", "current": _current(kind, row)}

    if kind == "journalDua" and not deleting:
        parent = db.get(JournalList, (user_id, data.list_id))
        if parent is None:
            return {**result, "status": "rejected"}
        if parent.deleted_at:
            gone = {"id": item_id, "deletedAt": _iso(parent.deleted_at)}
            return {**result, "status": "superseded", "current": gone}

    # a new list, or a deleted one coming back, needs a free place
    if kind == "journalList" and not deleting and (row is None or row.deleted_at):
        if _journal_is_full(db, user_id):
            return {**result, "status": "rejected"}

    if row is None:
        row = model(owner_id=user_id) if kind in SINGLES else model(owner_id=user_id, id=item_id)
        db.add(row)

    if deleting:
        _delete(row, kind, changed_at, seq)
        if kind == "journalList":
            _delete_list_duas(db, user_id, item_id, changed_at, seq)
        return result

    row.updated_at = changed_at
    row.change_seq = seq
    if kind == "favorites":
        row.dua_ids = data.dua_ids
        return result
    if kind == "journalOrder":
        row.list_ids = data.list_ids
        return result

    row.deleted_at = None
    if kind == "dua":
        row.data = _dua_json(item_id, data, changed_at)
    elif kind == "journalDua":
        row.list_id, row.text = data.list_id, data.text
    elif kind == "journalList":
        row.name, row.name_key = data.name, None if data.name else data.name_key
        row.dua_ids, row.shared_by = data.dua_ids, data.shared_by
    else:
        row.name = _free_name(db, user_id, item_id, data.name)
        row.icon_key, row.dua_ids, row.shared_by = data.icon_key, data.dua_ids, data.shared_by
        if row.name != data.name:
            # sent back so the phone takes the new name
            return {**result, "status": "superseded", "current": _current(kind, row)}
    return result


def apply_batch(db: Session, user_id, operations: list) -> dict:
    seq = next_change_seq(db, user_id)  # first, so the lock covers everything below
    now = datetime.now(timezone.utc)
    results = []
    # who the items in this batch were received from, which accepting a share needs
    senders = {getattr(getattr(op, "data", None), "shared_by", None) for op in operations}
    for operation in operations:
        if isinstance(operation, AcceptShare):
            status = share_service.accept_in_batch(db, user_id, operation.share_id, senders)
            results.append({"type": "share", "id": str(operation.share_id), "status": status})
        else:
            results.append(_apply(db, user_id, operation, seq, now))
        db.flush()  # later operations in the batch must see this one
    return {"results": results, "cursor": str(seq)}


def get_changes(db: Session, user_id, since: int | None) -> dict:
    """Everything when there is no `since`, otherwise the rows stamped after that sync number."""
    # a shared lock: a push cannot save halfway through this read
    latest = db.scalar(
        select(SyncNumber.change_seq).where(SyncNumber.user_id == user_id).with_for_update(read=True)
    ) or 0
    # a number the server never gave out (a reset database, say) also gets everything
    full = since is None or since > latest
    after = 0 if full else since

    changed = {}
    deleted = {}
    for kind, (model, key) in ITEMS.items():
        changed[key], deleted[key] = [], []
        rows = db.scalars(
            select(model)
            .where(model.owner_id == user_id, model.change_seq > after)
            .order_by(model.change_seq, model.id)
        )
        for row in rows:
            if not row.deleted_at:
                changed[key].append(_current(kind, row))
            elif not full:  # a full reply replaces the phone's copy, so it needs no delete list
                deleted[key].append(_current(kind, row))

    singles = {}
    for kind, (model, key) in SINGLES.items():
        row = db.get(model, user_id)
        singles[key] = _current(kind, row) if row and row.change_seq > after else None

    return {"cursor": str(latest), "full": full, **changed, **singles, "deleted": deleted}
