import uuid

from sqlalchemy import Column, DateTime, ForeignKey, String, Uuid
from sqlalchemy.sql import func

from app.db.database import Base


class RefreshToken(Base):
    """Stored hashed. Tokens made by rotating one sign-in share a family_id."""
    __tablename__ = "refresh_tokens"

    id         = Column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id    = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"),
                        nullable=False, index=True)
    family_id  = Column(Uuid, nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    rotated_at = Column(DateTime(timezone=True))  # swapped for a newer token
    revoked_at = Column(DateTime(timezone=True))  # logout, or reuse detected
    created_at = Column(DateTime(timezone=True), server_default=func.now())
