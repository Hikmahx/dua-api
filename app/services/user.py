import logging

from fastapi import HTTPException
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.encryption import decrypt
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.user import UpdateUserRequest
from app.services import providers
from app.services.user_code import generate_user_code

logger = logging.getLogger(__name__)


def update_user(db: Session, user: User, body: UpdateUserRequest) -> User:
    changes = body.model_dump(exclude_unset=True)  # only what the app sent

    if "first_name" in changes:
        user.first_name = changes["first_name"]
    if "last_name" in changes:
        user.last_name = changes["last_name"] or None  # "" removes it
    if "avatar" in changes:
        user.avatar = changes["avatar"]

    # An email can only be added while the account has none. Sending the same one is fine.
    if changes.get("email") and changes["email"] != user.email:
        if user.email:
            raise HTTPException(status_code=422, detail="validation_failed")
        user.email = changes["email"]

    # The user code is not touched here, even when the name changes.
    db.flush()
    db.refresh(user)
    return user


def reset_user_code(db: Session, user: User) -> str:
    """Makes a new code from the current name. The old one stops working at once."""
    for _ in range(10):  # tries again if the code is already taken
        user.user_code = generate_user_code(user.first_name, user.last_name)
        try:
            with db.begin_nested():
                db.flush()
        except IntegrityError:
            continue
        return user.user_code
    raise HTTPException(status_code=500, detail="internal")


def delete_user(db: Session, user: User) -> None:
    """
    Deletes the user and everything tied to them.
    When the library, kindred and shares tables exist, delete their rows here too.
    """
    # Apple needs its token revoked. If that fails, stop so the person can try again.
    if user.auth_provider == "apple":
        if user.apple_refresh_token_enc:
            if not providers.revoke_apple_token(decrypt(user.apple_refresh_token_enc)):
                raise HTTPException(status_code=503, detail="internal")
        else:
            logger.warning("Apple account deleted without a stored token, so nothing was revoked")

    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
    db.delete(user)
