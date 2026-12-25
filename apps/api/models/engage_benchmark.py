"""Cross-tenant reply-strategy aggregate: pooled counts, k-anonymous (engage Phase 2).

Same privacy shape as ``campaign_benchmark``: no site, person or free text, so there
is nothing here for an erasure request to match. A row exists only when at least
``ENGAGE_BENCHMARK_K_FLOOR`` accounts contributed to it.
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
    # From the closed vocabulary in services/campaign_benchmark.py, never raw text.
    category_normalized: Mapped[str] = mapped_column(String(50), nullable=False)
    strategy: Mapped[str] = mapped_column(String(50), nullable=False)
    # ISO week label, e.g. "2026-W33".
    period: Mapped[str] = mapped_column(String(20), nullable=False)
    sends: Mapped[int] = mapped_column(Integer, nullable=False)
    replies: Mapped[int] = mapped_column(Integer, nullable=False)
    contacts: Mapped[int] = mapped_column(Integer, nullable=False)
    positive_contacts: Mapped[int] = mapped_column(Integer, nullable=False)
    # An anonymity parameter, not a stat: never show it to a tenant.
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
