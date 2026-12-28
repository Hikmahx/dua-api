from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.db.database import DbSession
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.ai import DuaDraft, GenerateRequest
from app.schemas.library import LANGUAGES
from app.services import ai as ai_service

router = APIRouter()


@router.post("/scan", response_model=DuaDraft, response_model_exclude_none=True)
def scan(
    db: DbSession,
    image: UploadFile = File(...),
    language: LANGUAGES = Form("en"),
    user: User = Depends(get_current_user),
):
    user_id = user.id
    db.commit()  # gives the database connection back while the model works
    content = image.file.read(ai_service.MAX_IMAGE_BYTES + 1)
    return ai_service.scan(user_id, content, language)


@router.post("/generate", response_model=DuaDraft, response_model_exclude_none=True)
def generate(body: GenerateRequest, db: DbSession, user: User = Depends(get_current_user)):
    user_id = user.id
    db.commit()
    return ai_service.generate(user_id, body.prompt, body.language)
