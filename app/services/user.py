import logging

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.encryption import decrypt
from app.models.user import User
from app.schemas.user import UpdateUserRequest
from app.services import apple, supabase_admin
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
        code = generate_user_code(user.first_name, user.last_name)
        try:
            # assigned inside: begin_nested() flushes pending changes before the savepoint starts
            with db.begin_nested():
                user.user_code = code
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
    if user.apple_refresh_token_enc:
        if not apple.revoke_apple_token(decrypt(user.apple_refresh_token_enc)):
            raise HTTPException(status_code=503, detail="internal")
    elif user.auth_provider == "apple":
        logger.warning("Apple account deleted without a stored token, so nothing was revoked")

    db.delete(user)
    db.flush()
    # Last, so that a failure here rolls the profile deletion back
    supabase_admin.delete_auth_user(user.id)
