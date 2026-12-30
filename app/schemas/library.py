"""
What POST /library/batch accepts and GET /library returns. The limits are never tighter than the app's own forms:
a rejected item rejects the whole batch, which would leave that phone unable to sync.
"""
import re
from typing import Annotated, Literal, Optional, Union
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, BeforeValidator, Field, model_validator

from app.schemas.base import CamelModel

LANGUAGES = Literal["en", "ar", "ur", "fr", "tr", "id", "bn", "es", "ha"]
QURAN_REFERENCE = re.compile(r"([0-9]{1,3}):([0-9]{1,3})(?:-([0-9]{1,3}))?")
MAX_OPERATIONS = 100


def _no_nul(value):
    """Postgres cannot store the NUL character."""
    return value.replace("\x00", "") if isinstance(value, str) else value


def _unique(ids: list[str]) -> list[str]:
    return list(dict.fromkeys(ids))  # keeps the order


def _uuid_or_none(value):
    """Only real user ids are kept. Sample data in the app uses other ids."""
    try:
        return UUID(str(value))
    except ValueError:
        return None


def text(max_length: int, min_length: int = 1):
    return Annotated[str, BeforeValidator(_no_nul), Field(min_length=min_length, max_length=max_length)]


ItemId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
IdList = Annotated[list[ItemId], Field(max_length=5000), AfterValidator(_unique)]
SharedBy = Annotated[Optional[UUID], BeforeValidator(_uuid_or_none)]


class DuaData(CamelModel):
    """A dua the user added or received. Fields not listed here are not stored."""
    title: text(500)
    arabic_text: text(20000)
    transliteration: Optional[text(20000, 0)] = None
    translations: dict[LANGUAGES, text(20000, 0)] = Field(min_length=1)
    tags: list[text(48)] = Field(default_factory=list, max_length=5)
    origin: Literal["manual", "ai", "image", "shared"]
    source: Optional[Literal["quran", "hadith"]] = None
    reference: Optional[text(200)] = None
    info: Optional[text(50000, 0)] = None
    repeat: Optional[int] = Field(default=None, ge=1, le=100000)
    shared_by: SharedBy = None
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def check_source(self):
        # the form lets a source be picked without a reference, but not the other way round
        if self.reference is None:
            return self
        if self.source is None:
            raise ValueError("a reference needs a source")
        if self.source == "quran":
            match = QURAN_REFERENCE.fullmatch(self.reference.strip())
            surah, start, end = (int(n or 0) for n in match.groups()) if match else (0, 0, 0)
            if not (1 <= surah <= 114 and start >= 1 and (end == 0 or end >= start)):
                raise ValueError("a Quran reference is surah:ayah or surah:start-end")
        return self


class CollectionData(CamelModel):
    name: text(200)
    icon_key: str = Field(pattern=r"^[a-z0-9-]{1,32}$")  # no fixed list: new icons must still sync
    is_user_created: Literal[True]
    dua_ids: IdList = Field(min_length=1)
    shared_by: SharedBy = None
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def clean_name(self):
        self.name = " ".join(self.name.split())
        if not 1 <= len(self.name) <= 40:
            raise ValueError("name must be 1 to 40 characters")
        return self


class FavoritesData(CamelModel):
    dua_ids: IdList
    updated_at: AwareDatetime


class PutDua(CamelModel):
    op: Literal["put"]
    type: Literal["dua"]
    id: ItemId
    data: DuaData


class PutCollection(CamelModel):
    op: Literal["put"]
    type: Literal["collection"]
    id: ItemId
    data: CollectionData


class PutFavorites(CamelModel):
    op: Literal["put"]
    type: Literal["favorites"]
    data: FavoritesData


class JournalListData(CamelModel):
    name: Optional[text(200)] = None
    name_key: Optional[str] = Field(default=None, pattern=r"^journal\.list\.[A-Za-z0-9_]{1,40}$")
    dua_ids: IdList = []  # a list may be empty
    shared_by: SharedBy = None
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def check_name(self):
        if self.name is not None:
            self.name = " ".join(self.name.split())
            if not 1 <= len(self.name) <= 40:
                raise ValueError("name must be 1 to 40 characters")
        elif self.name_key is None:
            raise ValueError("a list needs a name or a nameKey")
        return self


class JournalDuaData(CamelModel):
    list_id: ItemId
    text: text(500)
    updated_at: AwareDatetime


class JournalOrderData(CamelModel):
    list_ids: IdList
    updated_at: AwareDatetime


class PutJournalList(CamelModel):
    op: Literal["put"]
    type: Literal["journalList"]
    id: ItemId
    data: JournalListData


class PutJournalDua(CamelModel):
    op: Literal["put"]
    type: Literal["journalDua"]
    id: ItemId
    data: JournalDuaData


class PutJournalOrder(CamelModel):
    op: Literal["put"]
    type: Literal["journalOrder"]
    data: JournalOrderData


class Delete(CamelModel):
    op: Literal["delete"]
    type: Literal["dua", "collection", "journalList", "journalDua"]
    id: ItemId
    deleted_at: AwareDatetime


class AcceptShare(CamelModel):
    """Sent together with the puts that save the received copy."""
    op: Literal["acceptShare"]
    share_id: UUID


Operation = Union[
    PutDua, PutCollection, PutFavorites, PutJournalList, PutJournalDua, PutJournalOrder, Delete, AcceptShare
]


class BatchRequest(CamelModel):
    operations: list[Operation] = Field(max_length=MAX_OPERATIONS)


class OperationResult(CamelModel):
    type: str
    id: Optional[str] = None
    status: Literal["applied", "superseded", "rejected"]  # rejected: only shares
    current: Optional[dict] = None  # the server's copy, when the app should use it instead of its own


class BatchResponse(CamelModel):
    results: list[OperationResult]
    cursor: str


class Deleted(CamelModel):
    duas: list[dict] = []  # each is {id, deletedAt}
    collections: list[dict] = []
    journal_lists: list[dict] = []
    journal_duas: list[dict] = []


class LibraryResponse(CamelModel):
    cursor: str
    full: bool  # True: this is the whole library, not only what changed
    duas: list[dict]
    collections: list[dict]
    favorites: Optional[dict] = None  # missing when it has not changed
    journal_lists: list[dict]
    journal_duas: list[dict]
    journal_order: Optional[dict] = None  # missing when it has not changed
    deleted: Deleted
