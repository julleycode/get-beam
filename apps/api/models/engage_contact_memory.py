"""What Beam remembers about one person it replied to on social (engage Phase 2).

Counts and timestamps only, never anything the person wrote. The handle is stored
encrypted, and the blind indexes are what the erasure sweep matches on. Written
only by ``services/engage_memory.record_engage_outcome``.

Known limit (KG-1, accepted): ``author_bidx`` derives from a handle, which its owner
can change. After a rename an erasure request can no longer reach rows written under
the old handle unless they also carry ``email_bidx``.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.models.database import Base
from apps.api.models.social_account import Platform

FACT_KINDS: tuple[str, ...] = ("reply_received", "attributed_visit")


class EngageContactMemory(Base):
    __tablename__ = "engage_contact_memory"
    __table_args__ = (
        CheckConstraint(
            "fact_kind IN ('reply_received', 'attributed_visit')",
            name="ck_engage_contact_memory_fact_kind",
        ),
        Index(
            "uq_engage_contact_memory_fact",
            "site_id",
            "platform",
            "author_bidx",
            "fact_kind",
            unique=True,
        ),
        # The erasure sweep matches across every site.
        Index("ix_engage_contact_memory_author_bidx", "author_bidx"),
        Index("ix_engage_contact_memory_email_bidx", "email_bidx"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    site_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("sites.site_id", ondelete="CASCADE"), nullable=False
    )
    platform: Mapped[Platform] = mapped_column(Enum(Platform), nullable=False)
    author_bidx: Mapped[str] = mapped_column(String(64), nullable=False)
    handle_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    email_bidx: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fact_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    fact_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
