import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.encryption import encrypt
from app.core.security import create_access_token, hash_token, new_refresh_token
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.services.providers import ProviderIdentity
from app.services.user_code import generate_user_code

settings = get_settings()

NAME_MAX_LENGTH = 40
PLACEHOLDER_FIRST_NAME = "Friend"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clean_name(value: Optional[str]) -> str:
    return re.sub(r"\s+", " ", value or "").strip()[:NAME_MAX_LENGTH]


def _find_user(db: Session, identity: ProviderIdentity) -> Optional[User]:
    return db.scalar(
        select(User).where(
            User.auth_provider == identity.provider,
            User.provider_user_id == identity.provider_user_id,
        )
    )


def _create_user(db: Session, identity: ProviderIdentity) -> tuple[User, bool]:
    first_name = _clean_name(identity.first_name) or PLACEHOLDER_FIRST_NAME
    last_name = _clean_name(identity.last_name) or None

    for _ in range(10):  # tries again if the user code is already taken
        user = User(
            user_code=generate_user_code(first_name, last_name),
            email=identity.email,
            first_name=first_name,
            last_name=last_name,
            auth_provider=identity.provider,
            provider_user_id=identity.provider_user_id,
        )
        try:
            with db.begin_nested():  # savepoint, so a clash doesn't break the transaction. If the insert fails because the user code is taken, only that attempt rolls back, and the retry loop generates a new code.
                db.add(user)
        except IntegrityError:
            # The code was taken, or the same person signed in twice at once
            # and the other request created the account first.
            existing = _find_user(db, identity)
            if existing:
                return existing, False
            continue
        return user, True
    raise HTTPException(status_code=500, detail="internal")


def issue_tokens(db: Session, user_id: UUID, family_id: Optional[UUID] = None) -> dict:
    raw_token = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user_id,
            family_id=family_id or uuid4(),
            token_hash=hash_token(raw_token),
            expires_at=_now() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
    )
    return {
        "access_token": create_access_token(user_id),
        "refresh_token": raw_token,
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_SECONDS,
    }


def _revoke_family(db: Session, family_id: UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


def authenticate(db: Session, identity: ProviderIdentity) -> dict:
    """Finds the account by (provider, provider user id) or creates it, then issues tokens."""
    user = _find_user(db, identity)
    is_new_user = False
    if user is None:
        user, is_new_user = _create_user(db, identity)
    if identity.apple_refresh_token:
        user.apple_refresh_token_enc = encrypt(identity.apple_refresh_token)

    tokens = issue_tokens(db, user.id)
    db.flush()
    return {"user": user, "is_new_user": is_new_user, **tokens}


def rotate_refresh_token(db: Session, raw_token: str) -> dict:
    row = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw_token))
        .with_for_update()
    )
    if row is None or row.revoked_at is not None:
        raise HTTPException(status_code=401, detail="unauthorized")

    if row.rotated_at is not None:
        # An old token was used again, so it may have been copied.
        # Revoke the whole family, committing first because raising rolls back.
        _revoke_family(db, row.family_id)
        db.commit()
        raise HTTPException(status_code=401, detail="token_reused")

    expires_at = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= _now():
        raise HTTPException(status_code=401, detail="token_expired")

    row.rotated_at = _now()
    return issue_tokens(db, row.user_id, family_id=row.family_id)


def revoke_refresh_token(db: Session, raw_token: str) -> None:
    """Unknown tokens are ignored, so logout always succeeds."""
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
    if row is not None:
        _revoke_family(db, row.family_id)
