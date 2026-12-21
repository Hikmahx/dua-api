from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.database import get_db_dependency
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)  # a missing token then uses our own error


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db_dependency),
) -> User:
    """
    Checks the access token and returns the user it was issued to.
    Protected routes use it: user: User = Depends(get_current_user)

    Scope every query by user.id, and answer 404 (not 403) for other people's rows.
    """
    if credentials is None:
        raise HTTPException(status_code=401, detail="unauthorized")
    user = db.get(User, decode_access_token(credentials.credentials))
    if user is None:  # the account no longer exists
        raise HTTPException(status_code=401, detail="unauthorized")
    return user


def get_own_user(user_id: UUID, user: User = Depends(get_current_user)) -> User:
    """
    For routes like /users/{user_id}: a person can only reach their own account.
    Any other id answers 404, not 403, so ids can't be probed.
    """
    if user.id != user_id:
        raise HTTPException(status_code=404, detail="not_found")
    return user
