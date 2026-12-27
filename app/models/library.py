"""
The synced library. Ids come from the device, so they are unique per owner, not globally.
change_seq is the value of the owner's sync number when the row last changed: GET /library?since= reads it.
Every table goes with its user (ON DELETE CASCADE).
"""
from sqlalchemy import JSON, BigInteger, Column, DateTime, ForeignKey, Index, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB

from app.db.database import Base

Json = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


def _owner(**kwargs) -> Column:
    return Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **kwargs)


class Dua(Base):
    __tablename__ = "duas"
    __table_args__ = (Index("ix_duas_owner_change", "owner_id", "change_seq"),)

    owner_id   = _owner(primary_key=True)
    id         = Column(String(64), primary_key=True)
    data       = Column(Json)  # the dua as the app sends it. Empty once deleted
    updated_at = Column(DateTime(timezone=True), nullable=False)  # when the user made the change
    deleted_at = Column(DateTime(timezone=True))
    change_seq = Column(BigInteger, nullable=False)


class Collection(Base):
    __tablename__ = "collections"
    __table_args__ = (Index("ix_collections_owner_change", "owner_id", "change_seq"),)

    owner_id   = _owner(primary_key=True)
    id         = Column(String(64), primary_key=True)
    name       = Column(String(40))  # these three are empty once deleted
    icon_key   = Column(String(32))
    dua_ids    = Column(Json)  # in the user's order. Plain text ids, built-in or the user's own
    shared_by  = Column(Uuid)  # no foreign key: the copy stays if the sender leaves
    updated_at = Column(DateTime(timezone=True), nullable=False)
    deleted_at = Column(DateTime(timezone=True))
    change_seq = Column(BigInteger, nullable=False)


class Favorites(Base):
    """One ordered list per user."""
    __tablename__ = "favorites"

    owner_id   = _owner(primary_key=True)
    dua_ids    = Column(Json, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)
    change_seq = Column(BigInteger, nullable=False)


class SyncNumber(Base):
    """Each user's latest sync number (sent to the app as the cursor). A push locks this row, so a user's syncs take turns."""
    __tablename__ = "sync_numbers"

    user_id    = _owner(primary_key=True)
    change_seq = Column(BigInteger, nullable=False, default=0)


class JournalList(Base):
    """A list of the Dua journal. Its duas are separate rows in journal_duas."""
    __tablename__ = "journal_lists"
    __table_args__ = (Index("ix_journal_lists_owner_change", "owner_id", "change_seq"),)

    owner_id   = _owner(primary_key=True)
    id         = Column(String(64), primary_key=True)
    name       = Column(String(40))  # a list has a name, or a name_key when it is a pre-made one
    name_key   = Column(String(64))
    dua_ids    = Column(Json)  # the order of its duas
    shared_by  = Column(Uuid)
    updated_at = Column(DateTime(timezone=True), nullable=False)
    deleted_at = Column(DateTime(timezone=True))
    change_seq = Column(BigInteger, nullable=False)


class JournalDua(Base):
    """One dua the user wrote."""
    __tablename__ = "journal_duas"
    __table_args__ = (
        Index("ix_journal_duas_owner_change", "owner_id", "change_seq"),
        Index("ix_journal_duas_owner_list", "owner_id", "list_id"),
    )

    owner_id   = _owner(primary_key=True)
    id         = Column(String(64), primary_key=True)
    list_id    = Column(String(64))
    text       = Column(String(500))  # empty once deleted, like list_id
    updated_at = Column(DateTime(timezone=True), nullable=False)
    deleted_at = Column(DateTime(timezone=True))
    change_seq = Column(BigInteger, nullable=False)


class JournalOrder(Base):
    """The order of a user's journal lists."""
    __tablename__ = "journal_order"

    owner_id   = _owner(primary_key=True)
    list_ids   = Column(Json, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)
    change_seq = Column(BigInteger, nullable=False)
