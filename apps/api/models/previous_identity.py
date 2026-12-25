from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.models.database import Base


class PreviousIdentity(Base):
    """What was known about somebody a visitor is no longer taken for.

    Nothing reads this as current: the live tables hold only today's identity.
    Written and read only through ``services/identity_history.py``. It is personal
    data, so every erasure of a visitor, a site or an address covers it, and it is
    kept as long as the visitor's profile is.
    """

    __tablename__ = "previous_identities"
    __table_args__ = (
        Index("idx_previous_identities_visitor", "site_id", "visitor_id"),
        Index("idx_previous_identities_email_bidx", "email_bidx"),
        CheckConstraint(
            "reason IN ('identity_change', 'job_change')", name="ck_previous_identities_reason"
        ),
    )

    site_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("sites.site_id", ondelete="CASCADE"), nullable=False
    )
    visitor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    # Blind index of the previous address: how an erasure of that address finds this.
    email_bidx: Mapped[str | None] = mapped_column(String(64))
    # Encrypted JSON, see identity_history.
    snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    # "job_change": the same person's figures about an employer they have left.
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    # When a member said "same person" and the values were made current again.
    kept_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
