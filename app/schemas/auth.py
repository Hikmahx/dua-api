from typing import Optional

from app.schemas.base import CamelModel
from app.schemas.user import UserResponse


class AppleFullName(CamelModel):
    given_name: Optional[str] = None
    family_name: Optional[str] = None


class SessionRequest(CamelModel):
    """Both fields are only for Apple sign-in."""
    full_name: Optional[AppleFullName] = None
    apple_authorization_code: Optional[str] = None


class SessionResponse(CamelModel):
    user: UserResponse
    is_new_user: bool
