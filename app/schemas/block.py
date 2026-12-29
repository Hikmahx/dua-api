from datetime import datetime

from app.schemas.base import CamelModel
from app.schemas.kindred import UserSummary


class BlockResponse(CamelModel):
    user: UserSummary
    created_at: datetime


class BlockListResponse(CamelModel):
    items: list[BlockResponse]
