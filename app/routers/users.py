from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.db.database import get_db_dependency
from app.dependencies import get_own_user
from app.models.user import User
from app.schemas.user import UpdateUserRequest, UserCodeResponse, UserResponse
from app.services import user as user_service

router = APIRouter()


@router.patch("/{user_id}", response_model=UserResponse, response_model_exclude_none=True)
def update_user(
    body: UpdateUserRequest,
    user: User = Depends(get_own_user),
    db: Session = Depends(get_db_dependency),
):
    return user_service.update_user(db, user, body)


@router.post("/{user_id}/user-code/reset", response_model=UserCodeResponse)
def reset_user_code(
    user: User = Depends(get_own_user),
    db: Session = Depends(get_db_dependency),
):
    return {"user_code": user_service.reset_user_code(db, user)}


@router.delete("/{user_id}", status_code=204)
def delete_user(
    user: User = Depends(get_own_user),
    db: Session = Depends(get_db_dependency),
):
    user_service.delete_user(db, user)
    return Response(status_code=204)
