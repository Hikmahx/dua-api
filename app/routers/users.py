from fastapi import APIRouter, Depends, Response

from app.db.database import DbSession
from app.dependencies import get_current_user, get_own_user
from app.models.user import User
from app.schemas.kindred import UserCard
from app.schemas.user import UpdateUserRequest, UserCodeResponse, UserResponse
from app.services import kindred as kindred_service
from app.services import user as user_service

router = APIRouter()


@router.get("/by-code/{code}", response_model=UserCard, response_model_exclude_none=True)
def find_by_code(code: str, db: DbSession, user: User = Depends(get_current_user)):
    return kindred_service.find_by_code(db, user, code)


@router.patch("/{user_id}", response_model=UserResponse, response_model_exclude_none=True)
def update_user(
    body: UpdateUserRequest,
    db: DbSession,
    user: User = Depends(get_own_user),
):
    return user_service.update_user(db, user, body)


@router.post("/{user_id}/user-code/reset", response_model=UserCodeResponse)
def reset_user_code(
    db: DbSession,
    user: User = Depends(get_own_user),
):
    return {"user_code": user_service.reset_user_code(db, user)}


@router.delete("/{user_id}", status_code=204)
def delete_user(
    db: DbSession,
    user: User = Depends(get_own_user),
):
    user_service.delete_user(db, user)
    return Response(status_code=204)
