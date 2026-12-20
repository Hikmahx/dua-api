import uuid

from sqlalchemy import JSON, Column, DateTime, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func

from app.db.database import Base
from app.services.user_code import USER_CODE_SUFFIX_LENGTH

DEFAULT_AVATAR = {
    "gender": "male",
    "skin": "#C68642",
    "hair": "#00233F",
    "shirt": "#08775E",
    "cap": "#F6EEDC",
    "hijab": "#08775E",
}


class User(Base):
    """One row per person, found by (auth_provider, provider_user_id) and never by email."""
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("auth_provider", "provider_user_id", name="uq_users_provider_account"),
    )

    id                      = Column(Uuid, primary_key=True, default=uuid.uuid4)
    user_code               = Column(String(2 + USER_CODE_SUFFIX_LENGTH), unique=True,
                                     nullable=False, index=True)
    email                   = Column(String(320))
    first_name              = Column(String(40), nullable=False)
    last_name               = Column(String(40))
    avatar                  = Column(JSON().with_variant(JSONB(), "postgresql"),
                                     nullable=False, default=lambda: dict(DEFAULT_AVATAR))
    auth_provider           = Column(String(16), nullable=False)  # google | facebook | apple
    provider_user_id        = Column(String(255), nullable=False)
    apple_refresh_token_enc = Column(Text)
    created_at              = Column(DateTime(timezone=True), server_default=func.now())
    updated_at              = Column(DateTime(timezone=True), server_default=func.now(),
                                     onupdate=func.now())
