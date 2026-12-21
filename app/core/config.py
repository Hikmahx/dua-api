from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _split(value: str) -> List[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


class Settings(BaseSettings):
    APP_NAME: str = "Dua API"
    DEBUG: bool = False
    ALLOWED_ORIGINS_STR: str = "http://localhost:8081"

    @property
    def ALLOWED_ORIGINS(self) -> List[str]:
        return _split(self.ALLOWED_ORIGINS_STR)

    DATABASE_URL: str

    # Tokens
    JWT_SECRET: str = Field(min_length=32)
    ACCESS_TOKEN_EXPIRE_SECONDS: int = 900
    REFRESH_TOKEN_EXPIRE_DAYS: int = 60

    # Sign-in requests allowed per minute from one IP
    AUTH_RATE_LIMIT_PER_MINUTE: int = 10

    # Encrypts the Apple refresh token before it is stored
    ENCRYPTION_KEY: str = ""

    # Google
    GOOGLE_CLIENT_IDS_STR: str = ""

    @property
    def GOOGLE_CLIENT_IDS(self) -> List[str]:
        return _split(self.GOOGLE_CLIENT_IDS_STR)

    # Facebook
    FACEBOOK_APP_ID: str = ""
    FACEBOOK_APP_SECRET: str = ""

    # Apple
    APPLE_BUNDLE_ID: str = "com.hikmahx.myduacollection"
    APPLE_TEAM_ID: str = ""
    APPLE_KEY_ID: str = ""
    APPLE_PRIVATE_KEY: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
