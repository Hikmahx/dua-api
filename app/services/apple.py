"""Apple token handling that Supabase Auth does not do: keeping the refresh token
so that access can be revoked when an account is deleted."""
import logging
import time
from typing import Optional

import httpx
import jwt

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

APPLE_ISSUER = "https://appleid.apple.com"
APPLE_TOKEN_URL = f"{APPLE_ISSUER}/auth/token"
APPLE_REVOKE_URL = f"{APPLE_ISSUER}/auth/revoke"


def _client() -> httpx.Client:
    return httpx.Client(timeout=10)


def _apple_client_secret() -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "iss": settings.APPLE_TEAM_ID,
            "iat": now,
            "exp": now + 300,
            "aud": APPLE_ISSUER,
            "sub": settings.APPLE_BUNDLE_ID,
        },
        settings.APPLE_PRIVATE_KEY.replace("\\n", "\n"),
        algorithm="ES256",
        headers={"kid": settings.APPLE_KEY_ID},
    )


def exchange_apple_code(code: str) -> Optional[str]:
    """Trade Apple's one-time code for a refresh token (kept so it can be revoked when the account
    is deleted). Returns None if Apple isn't configured or the exchange fails: that must
    not block sign-in."""
    if not (settings.APPLE_TEAM_ID and settings.APPLE_KEY_ID and settings.APPLE_PRIVATE_KEY):
        logger.warning("Apple key settings missing: refresh token not stored")
        return None
    try:
        with _client() as client:
            res = client.post(
                APPLE_TOKEN_URL,
                data={
                    "client_id": settings.APPLE_BUNDLE_ID,
                    "client_secret": _apple_client_secret(),
                    "code": code,
                    "grant_type": "authorization_code",
                },
            )
        if res.status_code != 200:
            logger.warning("Apple code exchange failed with status %s", res.status_code)
            return None
        return res.json().get("refresh_token")
    except (httpx.HTTPError, jwt.PyJWTError, ValueError):
        logger.warning("Apple code exchange failed")
        return None


def revoke_apple_token(refresh_token: str) -> bool:
    """Cuts the app's access to the person's Apple account (Apple requires this when an
    account is deleted). True when done, or when Apple says the token is already invalid."""
    try:
        with _client() as client:
            res = client.post(
                APPLE_REVOKE_URL,
                data={
                    "client_id": settings.APPLE_BUNDLE_ID,
                    "client_secret": _apple_client_secret(),
                    "token": refresh_token,
                    "token_type_hint": "refresh_token",
                },
            )
        if res.status_code == 200:
            return True
        if res.status_code == 400 and res.json().get("error") == "invalid_grant":
            return True  # already revoked or expired, so there is nothing left to revoke
        logger.warning("Apple revoke failed with status %s", res.status_code)
        return False
    except (httpx.HTTPError, jwt.PyJWTError, ValueError):
        logger.warning("Apple revoke failed")
        return False
