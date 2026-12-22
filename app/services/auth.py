"""Creates the app profile for someone who signed in through Supabase Auth."""
import re
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.encryption import encrypt
from app.core.security import TokenUser
from app.models.user import User
from app.schemas.auth import SessionRequest
from app.services import apple
from app.services.user_code import generate_user_code

NAME_MAX_LENGTH = 40
PLACEHOLDER_FIRST_NAME = "Friend"


def _clean_name(value: Optional[str]) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:NAME_MAX_LENGTH]


def _names(token: TokenUser, body: SessionRequest) -> tuple[str, Optional[str]]:
    # Apple's name only reaches the app (first sign-in), so what the app sends wins
    sent = body.full_name
    first = sent.given_name if sent else None
    last = sent.family_name if sent else None
    if not first:
        meta = token.metadata
        first, last = meta.get("given_name"), meta.get("family_name")
        if not first:
            full = _clean_name(meta.get("full_name") or meta.get("name"))
            first, _, last = full.partition(" ")
    return _clean_name(first) or PLACEHOLDER_FIRST_NAME, _clean_name(last) or None


def _create_user(db: Session, token: TokenUser, body: SessionRequest) -> tuple[User, bool]:
    first_name, last_name = _names(token, body)

    for _ in range(10):  # tries again if the user code is already taken
        user = User(
            id=token.id,
            user_code=generate_user_code(first_name, last_name),
            email=token.email,
            first_name=first_name,
            last_name=last_name,
            auth_provider=token.provider,
        )
        try:
            with db.begin_nested():  # a clash only rolls back this attempt
                db.add(user)
        except IntegrityError:
            existing = db.get(User, token.id)  # two requests at once
            if existing:
                return existing, False
            continue
        return user, True
    raise HTTPException(status_code=500, detail="internal")


def start_session(db: Session, token: TokenUser, body: SessionRequest) -> dict:
    """Finds the profile or creates it. Safe to call after every sign-in."""
    user = db.get(User, token.id)
    is_new_user = False
    if user is None:
        user, is_new_user = _create_user(db, token, body)

    if body.apple_authorization_code:
        refresh_token = apple.exchange_apple_code(body.apple_authorization_code)
        if refresh_token:
            user.apple_refresh_token_enc = encrypt(refresh_token)

    db.flush()
    db.refresh(user)
    return {"user": user, "is_new_user": is_new_user}
