from sqlalchemy import JSON, Column, DateTime, String, Text, Uuid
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
    """One profile per person. The id is the Supabase Auth user id."""
    __tablename__ = "users"

    id                      = Column(Uuid, primary_key=True)
    user_code               = Column(String(2 + USER_CODE_SUFFIX_LENGTH), unique=True,
                                     nullable=False, index=True)
    email                   = Column(String(320))
    first_name              = Column(String(40), nullable=False)
    last_name               = Column(String(40))
    avatar                  = Column(JSON().with_variant(JSONB(), "postgresql"),
                                     nullable=False, default=lambda: dict(DEFAULT_AVATAR))
    auth_provider           = Column(String(16), nullable=False)  # the first provider used
    apple_refresh_token_enc = Column(Text)
    created_at              = Column(DateTime(timezone=True), server_default=func.now())
    updated_at              = Column(DateTime(timezone=True), server_default=func.now(),
                                     onupdate=func.now())
