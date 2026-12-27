from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.schemas.base import CamelModel
from app.schemas.kindred import UserSummary
from app.schemas.library import ItemId, text

ShareType = Literal["dua", "collection", "journal"]
ShareStatus = Literal["pending", "accepted", "declined"]


class JournalLine(CamelModel):
    text: text(500)


class JournalSnapshot(CamelModel):
    """The app sends this, because only it knows a pre-made list's name in the user's language."""
    name: text(200)
    duas: list[JournalLine] = Field(min_length=1, max_length=500)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = " ".join(value.split())
        if not 1 <= len(value) <= 40:
            raise ValueError("name must be 1 to 40 characters")
        return value


class CreateShareRequest(CamelModel):
    type: ShareType
    target_id: ItemId
    recipient_ids: list[UUID] = Field(min_length=1, max_length=50)
    journal: Optional[JournalSnapshot] = None

    @model_validator(mode="after")
    def check_journal(self):
        if self.type == "journal" and self.journal is None:
            raise ValueError("a journal share needs the journal list")
        return self


class ShareItem(CamelModel):
    id: UUID
    type: ShareType
    target_id: str
    status: ShareStatus
    created_at: datetime
    responded_at: Optional[datetime] = None


class InboxShare(ShareItem):
    sender: UserSummary
    snapshot: dict


class SentShare(ShareItem):
    recipient: UserSummary


class Skipped(CamelModel):
    recipient_id: UUID
    reason: Literal["self", "already_pending", "user_not_found"]


class CreateShareResponse(CamelModel):
    shares: list[ShareItem]
    skipped: list[Skipped]


class InboxResponse(CamelModel):
    items: list[InboxShare]
    next_cursor: Optional[str] = None


class SentResponse(CamelModel):
    items: list[SentShare]
    next_cursor: Optional[str] = None
