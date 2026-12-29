from sqlalchemy import Column, DateTime, ForeignKey, Uuid
from sqlalchemy.sql import func

from app.db.database import Base


class Block(Base):
    """One person blocking another, one way. The row goes when either account is deleted."""
    __tablename__ = "blocks"

    blocker_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    blocked_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
