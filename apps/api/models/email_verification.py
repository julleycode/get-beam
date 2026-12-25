from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.models.database import Base


class EmailVerification(Base):
    """The latest answer to "does this visitor's address work?".

    ``updated_at`` is when we last asked and drives rechecks; ``checked_at`` is when
    the answer was true, which a provider may date weeks earlier. No row means the
    address was never checked.
    """

    __tablename__ = "email_verifications"
    __table_args__ = (
        UniqueConstraint("site_id", "visitor_id", name="uq_email_verification_visitor"),
        CheckConstraint(
            "status IN ('valid', 'invalid', 'catch_all', 'unknown')",
            name="ck_email_verifications_status",
        ),
    )

    site_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("sites.site_id", ondelete="CASCADE"), nullable=False
    )
    visitor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    # Blind index of the address that was checked. Another current address means
    # "not checked yet".
    email_bidx: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(40))
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
