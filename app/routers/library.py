from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.db.database import DbSession
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.library import BatchRequest, BatchResponse, LibraryResponse
from app.services import library as library_service

router = APIRouter()

MAX_BODY_BYTES = 1_000_000


async def limit_body_size(request: Request):
    if len(await request.body()) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="payload_too_large")


@router.get("", response_model=LibraryResponse, response_model_exclude_none=True)
def pull_changes(
    db: DbSession,
    since: Optional[str] = Query(None, pattern=r"^[0-9]{1,18}$"),  # the cursor from the last download
    user: User = Depends(get_current_user),
):
    return library_service.get_changes(db, user.id, None if since is None else int(since))


@router.post(
    "/batch",
    response_model=BatchResponse,
    response_model_exclude_none=True,
    dependencies=[Depends(limit_body_size)],
)
def push_changes(
    body: BatchRequest,
    db: DbSession,
    user: User = Depends(get_current_user),
):
    return library_service.apply_batch(db, user.id, body.operations)
