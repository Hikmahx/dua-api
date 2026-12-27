import uuid

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, String, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func

from app.db.database import Base


class Share(Base):
    """
    One thing sent to one person. The snapshot is a copy made when it was sent, so later changes by the
    sender do not reach it. The row goes when either account is deleted. Accepted copies stay.
    """
    __tablename__ = "shares"
    __table_args__ = (
        # the same item can only wait once for the same person
        Index("uq_shares_pending", "sender_id", "recipient_id", "type", "target_id", unique=True,
              postgresql_where=text("status = 'pending'")),
        Index("ix_shares_recipient", "recipient_id", "created_at"),
        Index("ix_shares_sender", "sender_id", "created_at"),
    )

    id           = Column(Uuid, primary_key=True, default=uuid.uuid4)
    type         = Column(String(16), nullable=False)  # dua, collection or journal
    target_id    = Column(String(64), nullable=False)  # the id on the sender's phone
    sender_id    = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    recipient_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status       = Column(String(16), nullable=False, default="pending")  # pending, accepted or declined
    snapshot     = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False)
    created_at   = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    responded_at = Column(DateTime(timezone=True))
