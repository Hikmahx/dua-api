from typing import Optional

from pydantic import Field

from app.schemas.base import CamelModel
from app.schemas.user import UserResponse


class GoogleSignInRequest(CamelModel):
    id_token: str = Field(min_length=1)


class FacebookSignInRequest(CamelModel):
    access_token: str = Field(min_length=1)


class AppleFullName(CamelModel):
    given_name: Optional[str] = None
    family_name: Optional[str] = None


class AppleSignInRequest(CamelModel):
    identity_token: str = Field(min_length=1)
    authorization_code: str = Field(min_length=1)
    nonce: Optional[str] = None
    full_name: Optional[AppleFullName] = None


class RefreshRequest(CamelModel):
    refresh_token: str = Field(min_length=1)


class TokensResponse(CamelModel):
    access_token: str
    refresh_token: str
    expires_in: int


class AuthResponse(TokensResponse):
    user: UserResponse
    is_new_user: bool
