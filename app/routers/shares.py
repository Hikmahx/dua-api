from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.db.database import DbSession
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.share import (
    CreateShareRequest,
    CreateShareResponse,
    InboxResponse,
    SentResponse,
    ShareItem,
    ShareStatus,
)
from app.services import share as share_service

router = APIRouter()


@router.post("", status_code=201, response_model=CreateShareResponse, response_model_exclude_none=True)
def create_shares(body: CreateShareRequest, db: DbSession, user: User = Depends(get_current_user)):
    return share_service.create_shares(db, user, body)


@router.get("/inbox", response_model=InboxResponse, response_model_exclude_none=True)
def inbox(
    db: DbSession,
    cursor: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    user: User = Depends(get_current_user),
):
    return share_service.inbox(db, user, cursor, limit)


@router.get("/sent", response_model=SentResponse, response_model_exclude_none=True)
def sent(
    db: DbSession,
    status: Optional[ShareStatus] = None,
    cursor: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    user: User = Depends(get_current_user),
):
    return share_service.sent(db, user, status, cursor, limit)


@router.post("/{share_id}/accept", response_model=ShareItem, response_model_exclude_none=True)
def accept_journal(share_id: UUID, db: DbSession, user: User = Depends(get_current_user)):
    return share_service.accept_journal(db, user, share_id)


@router.post("/{share_id}/decline", response_model=ShareItem, response_model_exclude_none=True)
def decline(share_id: UUID, db: DbSession, user: User = Depends(get_current_user)):
    return share_service.decline(db, user, share_id)
