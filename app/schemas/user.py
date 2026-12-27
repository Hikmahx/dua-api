import re
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import EmailStr, Field, field_validator

from app.schemas.base import CamelModel

NAME_MAX_LENGTH = 40
HEX_COLOR = r"^#[0-9A-Fa-f]{6}$"


def _clean_name(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


class UserResponse(CamelModel):
    id: UUID
    user_code: str
    email: Optional[str] = None
    first_name: str
    last_name: Optional[str] = None
    avatar: dict
    auth_provider: str
    created_at: datetime
    updated_at: datetime


class UserCodeResponse(CamelModel):
    user_code: str


class Avatar(CamelModel):
    """All five colours are always stored, though only the cap or the hijab shows."""
    gender: Literal["male", "female"]
    skin: str = Field(pattern=HEX_COLOR)
    hair: str = Field(pattern=HEX_COLOR)
    shirt: str = Field(pattern=HEX_COLOR)
    cap: str = Field(pattern=HEX_COLOR)
    hijab: str = Field(pattern=HEX_COLOR)
    undercap: bool = False  # female only: the undercap
    niqab: bool = False  # female only: the face cover
    beard: Literal["none", "stubble", "fade", "goatee", "full", "long"] = "none"  # male only
    moustache: bool = False  # male only


class UpdateUserRequest(CamelModel):
    """Send only what changes. An empty lastName removes it."""
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[EmailStr] = None
    avatar: Optional[Avatar] = None

    @field_validator("avatar")
    @classmethod
    def check_avatar(cls, value):
        if value is None:
            raise ValueError("avatar cannot be empty")
        return value

    @field_validator("first_name")
    @classmethod
    def check_first_name(cls, value):
        if value is None:
            raise ValueError("firstName cannot be empty")
        value = _clean_name(value)
        if not 1 <= len(value) <= NAME_MAX_LENGTH:
            raise ValueError(f"firstName must be 1 to {NAME_MAX_LENGTH} characters")
        return value

    @field_validator("last_name")
    @classmethod
    def check_last_name(cls, value):
        value = _clean_name(value or "")
        if len(value) > NAME_MAX_LENGTH:
            raise ValueError(f"lastName must be at most {NAME_MAX_LENGTH} characters")
        return value  # "" means remove it
