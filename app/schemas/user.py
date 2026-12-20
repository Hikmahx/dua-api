from datetime import datetime
from typing import Optional
from uuid import UUID

from app.schemas.base import CamelModel


class UserResponse(CamelModel):
    id: UUID
    user_code: str
    email: Optional[str] = None
    first_name: str
    last_name: Optional[str] = None
    avatar: dict
    auth_provider: str
    provider_user_id: str
    created_at: datetime
    updated_at: datetime
