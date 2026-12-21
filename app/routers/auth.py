from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import RateLimit
from app.db.database import get_db_dependency
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.auth import (
    AppleSignInRequest, AuthResponse, FacebookSignInRequest, GoogleSignInRequest,
    RefreshRequest, TokensResponse,
)
from app.schemas.user import UserResponse
from app.services import auth as auth_service
from app.services import providers

settings = get_settings()

auth_limit = RateLimit(limit=settings.AUTH_RATE_LIMIT_PER_MINUTE, window_seconds=60)
limited = [Depends(auth_limit)]

router = APIRouter()


@router.get("", response_model=UserResponse, response_model_exclude_none=True)
def get_logged_in_user(user: User = Depends(get_current_user)):
    return user


@router.post("/google", response_model=AuthResponse, response_model_exclude_none=True, dependencies=limited)
def sign_in_with_google(body: GoogleSignInRequest, db: Session = Depends(get_db_dependency)):
    return auth_service.authenticate(db, providers.verify_google(body.id_token))


@router.post("/facebook", response_model=AuthResponse, response_model_exclude_none=True, dependencies=limited)
def sign_in_with_facebook(body: FacebookSignInRequest, db: Session = Depends(get_db_dependency)):
    return auth_service.authenticate(db, providers.verify_facebook(body.access_token))


@router.post("/apple", response_model=AuthResponse, response_model_exclude_none=True, dependencies=limited)
def sign_in_with_apple(body: AppleSignInRequest, db: Session = Depends(get_db_dependency)):
    identity = providers.verify_apple(body.identity_token, body.nonce)

    # Apple sends the name only the first time, so it is only used when the account is created
    if body.full_name:
        identity.first_name = body.full_name.given_name
        identity.last_name = body.full_name.family_name

    identity.apple_refresh_token = providers.exchange_apple_code(body.authorization_code)
    return auth_service.authenticate(db, identity)


@router.post("/refresh", response_model=TokensResponse, dependencies=limited)
def refresh_tokens(body: RefreshRequest, db: Session = Depends(get_db_dependency)):
    return auth_service.rotate_refresh_token(db, body.refresh_token)


@router.post("/logout", status_code=204, dependencies=limited)
def logout(body: RefreshRequest, db: Session = Depends(get_db_dependency)):
    auth_service.revoke_refresh_token(db, body.refresh_token)
    return Response(status_code=204)
