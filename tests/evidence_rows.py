"""One row in each enrichment-with-proof table, for tests about deleting them."""

from datetime import datetime, timezone

from apps.api.models.email_verification import EmailVerification
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.services.pii_crypto import email_hash

EVIDENCE_MODELS = (EnrichmentFieldValue, EmailVerification)


def evidence_rows(site_id: str, visitor_id: str, email: str) -> list:
    subject = email_hash(email)
    return [
        EnrichmentFieldValue(
            site_id=site_id,
            visitor_id=visitor_id,
            field="company_name",
            source="pdl",
            subject_bidx=subject,
            value="Acme",
        ),
        EmailVerification(
            site_id=site_id,
            visitor_id=visitor_id,
            email_bidx=subject,
            status="valid",
            provider="basic",
            checked_at=datetime.now(timezone.utc),
        ),
    ]
