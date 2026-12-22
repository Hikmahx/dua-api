"""Calls to Supabase Auth that need the secret key."""
import logging
from uuid import UUID

import httpx
from fastapi import HTTPException

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def delete_auth_user(user_id: UUID) -> None:
    key = settings.SUPABASE_SECRET_KEY
    headers = {"apikey": key}
    if key.startswith("eyJ"):  # legacy service_role keys are JWTs
        headers["Authorization"] = f"Bearer {key}"
    url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/admin/users/{user_id}"
    try:
        status = httpx.delete(url, headers=headers, timeout=10).status_code
    except httpx.HTTPError:
        status = None
    if status not in (200, 204, 404):  # 404: already gone
        logger.warning("Deleting the Supabase auth user failed with status %s", status)
        raise HTTPException(status_code=503, detail="internal")
