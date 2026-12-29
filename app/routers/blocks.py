from uuid import UUID

from fastapi import APIRouter, Depends

from app.db.database import DbSession
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.block import BlockListResponse
from app.services import block as block_service

router = APIRouter()


@router.get("", response_model=BlockListResponse, response_model_exclude_none=True)
def list_blocks(db: DbSession, user: User = Depends(get_current_user)):
    return block_service.list_blocks(db, user)


@router.put("/{user_id}", status_code=204)
def block_user(user_id: UUID, db: DbSession, user: User = Depends(get_current_user)):
    block_service.block_user(db, user, user_id)


@router.delete("/{user_id}", status_code=204)
def unblock_user(user_id: UUID, db: DbSession, user: User = Depends(get_current_user)):
    block_service.unblock_user(db, user, user_id)
