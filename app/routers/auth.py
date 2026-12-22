from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import RateLimit
from app.core.security import TokenUser
from app.db.database import get_db_dependency
from app.dependencies import get_current_user, get_token_user
from app.models.user import User
from app.schemas.auth import SessionRequest, SessionResponse
from app.schemas.user import UserResponse
from app.services import auth as auth_service

settings = get_settings()

auth_limit = RateLimit(limit=settings.AUTH_RATE_LIMIT_PER_MINUTE, window_seconds=60)

router = APIRouter()


@router.get("", response_model=UserResponse, response_model_exclude_none=True)
def get_logged_in_user(user: User = Depends(get_current_user)):
    return user


@router.post("/session", response_model=SessionResponse, response_model_exclude_none=True,
             dependencies=[Depends(auth_limit)])
def start_session(
    body: SessionRequest,
    token: TokenUser = Depends(get_token_user),
    db: Session = Depends(get_db_dependency),
):
    return auth_service.start_session(db, token, body)
