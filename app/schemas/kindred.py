"""What other people can see of a user. It never holds an email, a user code or the sign-in provider."""
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import Field, field_validator

from app.schemas.base import CamelModel

Group = Literal["family", "friends", "mosque", "classmates"]


class UserCard(CamelModel):
    """Shown after a code lookup: only the first letter of the last name."""
    id: UUID
    first_name: str
    last_initial: Optional[str] = None
    avatar: dict


class UserSummary(CamelModel):
    """Shown for saved people and shares."""
    id: UUID
    first_name: str
    last_name: Optional[str] = None
    avatar: dict


class SaveKindredRequest(CamelModel):
    groups: list[Group] = Field(default_factory=list)

    @field_validator("groups")
    @classmethod
    def no_repeats(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("a group can only be listed once")
        return value


class KindredResponse(CamelModel):
    user: UserSummary
    groups: list[Group]
    created_at: datetime


class KindredListResponse(CamelModel):
    items: list[KindredResponse]
