"""Checks the access tokens issued by Supabase Auth."""
from dataclasses import dataclass, field
from functools import lru_cache
from uuid import UUID

import jwt
from fastapi import HTTPException

from app.core.config import get_settings

import logging

logger = logging.getLogger(__name__)

settings = get_settings()


@dataclass
class TokenUser:
    id: UUID
    email: str | None = None
    provider: str = ""
    metadata: dict = field(default_factory=dict)  # editable by the user: display data only


def _issuer() -> str:
    return f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1"


@lru_cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{_issuer()}/.well-known/jwks.json", cache_jwk_set=True, lifespan=600)


def decode_access_token(token: str) -> TokenUser:
    try:
        key = _jwks().get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            issuer=_issuer(),
            leeway=30,  # seconds
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
        if claims.get("is_anonymous"):
            raise jwt.InvalidTokenError("anonymous user")
        return TokenUser(
            id=UUID(claims["sub"]),
            email=claims.get("email") or None,
            provider=(claims.get("app_metadata") or {}).get("provider", ""),
            metadata=claims.get("user_metadata") or {},
        )
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(status_code=503, detail="internal")
    except jwt.ExpiredSignatureError:
        logger.warning("Token rejected: expired")
        raise HTTPException(status_code=401, detail="token_expired")
    except (jwt.PyJWTError, ValueError) as error:
        logger.warning("Token rejected: %r", error)
        raise HTTPException(status_code=401, detail="unauthorized")
