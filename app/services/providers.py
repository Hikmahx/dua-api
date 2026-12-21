"""Checks sign-in tokens with Google, Facebook and Apple.
Name, email and provider id are only ever taken from the verified token, never from the request."""
import hashlib
import hmac
import logging
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

import httpx
import jwt
from fastapi import HTTPException

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ["https://accounts.google.com", "accounts.google.com"]
FACEBOOK_GRAPH = "https://graph.facebook.com"
APPLE_ISSUER = "https://appleid.apple.com"
APPLE_JWKS_URL = f"{APPLE_ISSUER}/auth/keys"
APPLE_TOKEN_URL = f"{APPLE_ISSUER}/auth/token"
APPLE_REVOKE_URL = f"{APPLE_ISSUER}/auth/revoke"


@dataclass
class ProviderIdentity:
    """What we trust after a provider token has been verified."""
    provider: str  # google | facebook | apple
    provider_user_id: str
    email: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    apple_refresh_token: Optional[str] = None


# Helpers
def _invalid() -> HTTPException:
    return HTTPException(status_code=401, detail="unauthorized")


def _unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail="internal")


@lru_cache
def _jwks(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_jwk_set=True, lifespan=3600)


def _client() -> httpx.Client:
    return httpx.Client(timeout=10)


def _verify_jwt(token: str, jwks_url: str, **checks) -> dict:
    """Signature (provider's public keys), expiry, issuer and audience."""
    try:
        key = _jwks(jwks_url).get_signing_key_from_jwt(token).key
        return jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            options={"require": ["exp", "iss", "aud", "sub"]},
            **checks,
        )
    except jwt.PyJWKClientConnectionError:
        raise _unavailable()
    except jwt.PyJWTError:
        raise _invalid()


# Google
def verify_google(id_token: str) -> ProviderIdentity:
    if not settings.GOOGLE_CLIENT_IDS:
        logger.error("GOOGLE_CLIENT_IDS_STR is not set")
        raise HTTPException(status_code=500, detail="internal")

    claims = _verify_jwt(
        id_token, GOOGLE_JWKS_URL, audience=settings.GOOGLE_CLIENT_IDS, issuer=GOOGLE_ISSUERS
    )

    first, last = claims.get("given_name"), claims.get("family_name")
    if not first and claims.get("name"):
        first, _, last = claims["name"].partition(" ")

    return ProviderIdentity(
        provider="google",
        provider_user_id=claims["sub"],
        email=claims.get("email") if claims.get("email_verified") else None,
        first_name=first,
        last_name=last or None,
    )


# Facebook
def verify_facebook(access_token: str) -> ProviderIdentity:
    if not settings.FACEBOOK_APP_ID or not settings.FACEBOOK_APP_SECRET:
        logger.error("Facebook app settings are not set")
        raise HTTPException(status_code=500, detail="internal")

    try:
        with _client() as client:
            # 1. Was this token issued for OUR app, and is it still valid?
            #    (Without this, a token from any other Facebook app would work.)
            debug = client.get(
                f"{FACEBOOK_GRAPH}/debug_token",
                params={
                    "input_token": access_token,
                    "access_token": f"{settings.FACEBOOK_APP_ID}|{settings.FACEBOOK_APP_SECRET}",
                },
            )
            data = debug.json().get("data", {}) if debug.status_code == 200 else {}
            if not data.get("is_valid") or str(data.get("app_id")) != settings.FACEBOOK_APP_ID:
                raise _invalid()

            # 2. Read the profile from Facebook.
            profile_response = client.get(
                f"{FACEBOOK_GRAPH}/me",
                params={"fields": "id,first_name,last_name,email", "access_token": access_token},
            )
            if profile_response.status_code != 200:
                raise _invalid()
            profile = profile_response.json()
    except httpx.HTTPError:
        raise _unavailable()

    if not profile.get("id") or str(profile["id"]) != str(data.get("user_id")):
        raise _invalid()

    return ProviderIdentity(
        provider="facebook",
        provider_user_id=str(profile["id"]),
        email=profile.get("email"),  # Facebook may not share one
        first_name=profile.get("first_name"),
        last_name=profile.get("last_name"),
    )


# Apple
def _nonce_matches(token_nonce: Optional[str], sent_nonce: str) -> bool:
    # The app may send the raw nonce (Apple then stores its SHA-256) or the hash itself.
    if not token_nonce:
        return False
    hashed = hashlib.sha256(sent_nonce.encode()).hexdigest()
    return hmac.compare_digest(token_nonce, hashed) or hmac.compare_digest(token_nonce, sent_nonce)


def verify_apple(identity_token: str, nonce: Optional[str] = None) -> ProviderIdentity:
    claims = _verify_jwt(
        identity_token, APPLE_JWKS_URL, audience=settings.APPLE_BUNDLE_ID, issuer=APPLE_ISSUER
    )

    if nonce and not _nonce_matches(claims.get("nonce"), nonce):
        raise _invalid()

    # The name is not in the token (the route passes it separately, first sign-in only).
    # The email may be a private relay address: stored, never used as a key.
    return ProviderIdentity(
        provider="apple",
        provider_user_id=claims["sub"],
        email=claims.get("email"),
    )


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
