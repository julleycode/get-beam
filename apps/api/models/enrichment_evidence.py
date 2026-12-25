from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.models.database import Base

EVIDENCE_SOURCES = ("manual", "pdl", "apollo", "tinyfish", "email_domain", "unrecorded")


class EnrichmentFieldValue(Base):
    """The latest value one source gave for one enriched field of one visitor.

    Written and read only through ``services/enrichment_evidence.py``, which owns
    the display order, the locking and the encryption.
    """

    __tablename__ = "enrichment_field_values"
    __table_args__ = (
        UniqueConstraint(
            "site_id", "visitor_id", "field", "source", name="uq_enrichment_field_value"
        ),
        CheckConstraint(
            "(value IS NULL) <> (value_ciphertext IS NULL)",
            name="ck_enrichment_field_values_one_value",
        ),
        CheckConstraint(
            "source IN ('manual', 'pdl', 'apollo', 'tinyfish', 'email_domain', 'unrecorded')",
            name="ck_enrichment_field_values_source",
        ),
    )

    site_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("sites.site_id", ondelete="CASCADE"), nullable=False
    )
    visitor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    field: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(30), nullable=False)
    # Blind index of the address this value was looked up for. A different current
    # address means the value describes somebody else.
    subject_bidx: Mapped[str | None] = mapped_column(String(64))
    # none_as_null: the default stores JSON null, which the check above counts as a value.
    value: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    value_ciphertext: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    confidence_basis: Mapped[str | None] = mapped_column(String(40))
    # NULL means not known. Never filled with "now" instead.
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_url: Mapped[str | None] = mapped_column(String(500))
