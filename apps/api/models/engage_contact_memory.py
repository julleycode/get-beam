"""Per-contact engagement memory (engage-learning-agent Phase 2, AC-5/6/7).

One row = "this kind of thing has happened N times on replies Beam posted to this
contact, last on this date", scoped to one site. A contact is the author of the
post Beam replied to. Facts, counts and timestamps ONLY.

**No third-party text may ever live here (AC-6).** No body, post, bio or reply
column — the guarantee is structural, not procedural.

**This is PII and is erasable by two independent keys.** ``author_bidx`` is the
blind index of the social handle; ``email_bidx`` is the same blind index the rest
of the erasure machinery uses. The table is registered in ``ERASURE_TARGETS`` and
swept by ``services/graph_erasure.py``. ``services/engage_memory.py`` is the ONLY
writer.

**Known limit — handle-rename drift (KG-1, accepted by the owner 17-08-26).** The
only social identifiers this repo stores (``Post.author_username``,
``EnrichmentProfile.twitter_handle``) are mutable. If a contact renames, a later
erasure request carries the NEW handle's key, so pre-rename rows are reachable
only through ``email_bidx``. The same limit applies to
``engage_outcomes.contact_bidx``, which has no email key at all. See
``process/features/campaigns-outreach/backlog/engage-memory-handle-rename-drift_NOTE_17-08-26.md``.
"""

import uuid
from datetime import datetime
from typing import Optional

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

# Closed vocabulary, enforced by a CHECK constraint as well. A subset of
# ``OUTCOME_TYPES``: only the discrete events. A metrics snapshot describes our
# own reply's counters, not the contact, so it is not a fact about them.
FACT_KINDS: tuple[str, ...] = ("reply_received", "attributed_visit")


class EngageContactMemory(Base):
    __tablename__ = "engage_contact_memory"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # The site SLUG (sites.site_id), never the UUID PK. CASCADE: deleting a site
    # must delete the contact PII it accrued.
    site_id: Mapped[str] = mapped_column(
        String(50),
        ForeignKey("sites.site_id", ondelete="CASCADE"),
        nullable=False,
    )
    platform: Mapped[Platform] = mapped_column(Enum(Platform), nullable=False)
    # services/engage_memory.derive_author_bidx — the same function the erasure
    # enqueue path calls, so the two key spaces cannot diverge.
    author_bidx: Mapped[str] = mapped_column(String(64), nullable=False)
    # Ciphertext ONLY. There is deliberately no plaintext sibling column.
    handle_ciphertext: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Second, rename-proof erasure key.
    email_bidx: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    fact_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    observation_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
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

    __table_args__ = (
        CheckConstraint(
            "fact_kind IN ('reply_received', 'attributed_visit')",
            name="ck_engage_contact_memory_fact_kind",
        ),
        # Upsert arbiter. Declared here AND in the migration: the integration
        # lane builds schema from the models and never runs alembic.
        Index(
            "uq_engage_contact_memory_fact",
            "site_id",
            "platform",
            "author_bidx",
            "fact_kind",
            unique=True,
        ),
        # The erasure sweep matches cross-tenant, i.e. WITHOUT a site filter.
        Index("ix_engage_contact_memory_author_bidx", "author_bidx"),
        Index("ix_engage_contact_memory_email_bidx", "email_bidx"),
    )
