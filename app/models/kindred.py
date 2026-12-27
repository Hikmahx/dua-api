from sqlalchemy import JSON, Column, DateTime, ForeignKey, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func

from app.db.database import Base


class Kindred(Base):
    """
    A person a user saved. It goes one way: Ali saving Sara does not make Ali Sara's kindred.
    The row goes when either of the two accounts is deleted.
    """
    __tablename__ = "kindred"

    user_id    = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    kindred_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    groups     = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
