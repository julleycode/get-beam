"""Cross-tenant engagement benchmark — pooled, k-anonymous aggregates.

engage-learning-agent Phase 2 (AC-9/AC-10). Mirrors ``campaign_benchmark``: a row
says only "in this category, this reply approach reached this many contacts and
this many responded, pooled over N sites, for this week".

* **No tenant identifier, no contact key, no text authored by anyone.**
  ``category_normalized`` and ``strategy`` both come from closed vocabularies.
* **No prior-period or delta column**, and a published period is never rewritten —
  differencing two values near the k-floor could expose one tenant.
* Nothing references a person, so GDPR erasure has nothing to sweep here.

``contributing_site_count`` counts sites. The k-floor is applied to distinct site
owners, which are not stored, so this can be larger than what the floor saw. It must
never appear on a tenant-visible surface.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.models.database import Base


class EngageBenchmark(Base):
    __tablename__ = "engage_benchmarks"
    __table_args__ = (
        UniqueConstraint(
            "category_normalized",
            "strategy",
            "period",
            name="uq_engage_benchmarks_category_strategy_period",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    category_normalized: Mapped[str] = mapped_column(String(50), nullable=False)
    strategy: Mapped[str] = mapped_column(String(50), nullable=False)
    # ISO week label, e.g. "2026-W33", with its exact half-open UTC bounds.
    period: Mapped[str] = mapped_column(String(20), nullable=False)
    period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    sends: Mapped[int] = mapped_column(Integer, nullable=False)
    sample_contacts: Mapped[int] = mapped_column(Integer, nullable=False)
    positive_contacts: Mapped[int] = mapped_column(Integer, nullable=False)
    contributing_site_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
