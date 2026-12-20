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
