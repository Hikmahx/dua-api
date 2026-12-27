from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.db.database import DbSession
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.kindred import KindredListResponse, KindredResponse, SaveKindredRequest
from app.services import kindred as kindred_service

router = APIRouter()


@router.get("", response_model=KindredListResponse, response_model_exclude_none=True)
def list_kindred(db: DbSession, user: User = Depends(get_current_user)):
    return kindred_service.list_kindred(db, user)


@router.put("/{user_id}", response_model=KindredResponse, response_model_exclude_none=True)
def save_kindred(
    user_id: UUID,
    body: SaveKindredRequest,
    db: DbSession,
    user: User = Depends(get_current_user),
):
    return kindred_service.save_kindred(db, user, user_id, body.groups)


@router.delete("/{user_id}", status_code=204)
def remove_kindred(user_id: UUID, db: DbSession, user: User = Depends(get_current_user)):
    kindred_service.remove_kindred(db, user, user_id)
    return Response(status_code=204)
