"""
The synced library: saves a batch of changes, and returns what changed. Each request is one transaction.
When saving, the latest change wins, and a tie goes to the server.
"""
from datetime import datetime, timezone

import nh3
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.library import Collection, Dua, Favorites, SyncNumber
from app.schemas.library import Delete, PutDua, PutFavorites

# The tags the app can show (see lib/rich-text.ts). Everything else, and every attribute, is removed
INFO_TAGS = {"p", "div", "br", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6", "b", "strong", "i", "em"}
NAME_MAX_LENGTH = 40
MODELS = {"dua": Dua, "collection": Collection}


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
    if kind == "favorites":
        return {"duaIds": row.dua_ids, "updatedAt": _iso(row.updated_at)}
    if row.deleted_at:
        return {"id": row.id, "deletedAt": _iso(row.deleted_at)}
    if kind == "dua":
        return row.data
    shared = {"sharedBy": str(row.shared_by)} if row.shared_by else {}
    return {
        "id": row.id,
        "name": row.name,
        "iconKey": row.icon_key,
        "isUserCreated": True,
        "duaIds": row.dua_ids,
        "updatedAt": _iso(row.updated_at),
        **shared,
    }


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


def _apply(db: Session, user_id, operation, seq: int, now: datetime) -> dict:
    """Applies one operation and returns its result."""
    kind = operation.type
    deleting = isinstance(operation, Delete)
    changed_at = operation.deleted_at if deleting else operation.data.updated_at
    changed_at = min(changed_at, now)  # a fast phone clock cannot win every conflict

    if isinstance(operation, PutFavorites):
        item_id, row = None, db.get(Favorites, user_id)
    else:
        item_id, row = operation.id, db.get(MODELS[kind], (user_id, operation.id))
    result = {"type": kind, "id": item_id, "status": "applied"}

    if deleting and row is not None and row.deleted_at:
        return result  # already gone
    if row is not None and changed_at <= row.updated_at:
        return {**result, "status": "superseded", "current": _current(kind, row)}

    if row is None:
        if isinstance(operation, PutFavorites):
            row = Favorites(owner_id=user_id)
        else:
            row = MODELS[kind](owner_id=user_id, id=item_id)
        db.add(row)
    row.updated_at = changed_at
    row.change_seq = seq

    if deleting:
        # kept as a tombstone, so other devices learn about it. The content goes
        row.deleted_at = changed_at
        if kind == "dua":
            row.data = None
        else:
            row.name = row.icon_key = row.dua_ids = row.shared_by = None
    elif isinstance(operation, PutFavorites):
        row.dua_ids = operation.data.dua_ids
    elif isinstance(operation, PutDua):
        row.deleted_at = None
        row.data = _dua_json(item_id, operation.data, changed_at)
    else:
        data = operation.data
        row.deleted_at = None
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
    for operation in operations:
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

    changed = {"dua": [], "collection": []}
    deleted = {"duas": [], "collections": []}
    for kind, model in MODELS.items():
        rows = db.scalars(
            select(model)
            .where(model.owner_id == user_id, model.change_seq > after)
            .order_by(model.change_seq, model.id)
        )
        for row in rows:
            if not row.deleted_at:
                changed[kind].append(_current(kind, row))
            elif not full:  # a full reply replaces the phone's copy, so it needs no delete list
                deleted[f"{kind}s"].append(_current(kind, row))

    favorites = db.get(Favorites, user_id)
    return {
        "cursor": str(latest),
        "full": full,
        "duas": changed["dua"],
        "collections": changed["collection"],
        "favorites": _current("favorites", favorites) if favorites and favorites.change_seq > after else None,
        "deleted": deleted,
    }

