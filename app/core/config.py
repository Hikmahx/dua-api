from functools import lru_cache
from typing import List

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

    # Supabase Auth
    SUPABASE_URL: str
    SUPABASE_SECRET_KEY: str  # server only: used to delete accounts

    # Session requests allowed per minute from one IP
    AUTH_RATE_LIMIT_PER_MINUTE: int = 10

    # AI (scan and generate answer 503 without a key)
    GROQ_API_KEY: str = ""
    GROQ_VISION_MODEL: str = "qwen/qwen3.8-27b"
    GROQ_TEXT_MODEL: str = "openai/gpt-oss-120b"

    # Encrypts the Apple refresh token before it is stored
    ENCRYPTION_KEY: str = ""

    # Apple (only needed to revoke access when an account is deleted)
    APPLE_BUNDLE_ID: str = "com.hikmahx.myduacollection"
    APPLE_TEAM_ID: str = ""
    APPLE_KEY_ID: str = ""
    APPLE_PRIVATE_KEY: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
