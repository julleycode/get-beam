"""Does an address work? A background sweep asks; sending only reads the answer.

``invalid`` is the one status that stops a campaign email, so it needs proof: a
malformed address, a domain that says it takes no mail, or a definite answer from
the provider. An outage, a spent cap or a missing key gives ``unknown``, which
blocks nobody and vouches for nobody.
"""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import dns.name
import dns.resolver
import structlog
from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.definitions.predicates import identified_filter
from apps.api.models.database import async_session
from apps.api.models.email_verification import EmailVerification
from apps.api.models.site import Site
from apps.api.models.suppression import SuppressionEntry
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.models.visitor_email import VisitorEmail
from apps.api.services import email_verify_providers
from apps.api.services.email_validator import _DISPOSABLE_DOMAINS, _EMAIL_RE
from apps.api.services.enrichment_evidence import encryption_ready, lock_visitor
from apps.api.services.identity_classification import (
    GRAPH_CANDIDATE_PROVIDERS,
    PERSON_LEVEL_PROVIDERS,
)
from apps.api.services.pii_crypto import email_hash, normalize_email
from apps.api.services.usage_logger import log_api_call

logger = structlog.get_logger()

_SWEEP_LOCK_KEY = "beam_email_verify_sweep"
SWEEP_BATCH = 50
# After this many unanswered addresses in a row, leave the rest for a later sweep.
MAX_OUTAGE_STREAK = 3

RECHECK_ANSWERED = timedelta(days=90)
RECHECK_OTHERS = timedelta(days=7)
# An older "invalid" no longer blocks, so a long outage cannot block for ever.
INVALID_EXPIRES = timedelta(days=90)

# If this has no mail server, the resolver is broken, not the domain.
_KNOWN_GOOD_DOMAIN = "gmail.com"
_DNS_TIMEOUT_S = 5.0


@dataclass(frozen=True)
class Check:
    """One fresh check of an address. ``mail_server``: found, none or unknown."""

    status: str
    reason: str | None
    provider: str
    checked_at: datetime
    mail_server: str = "unknown"


@dataclass(frozen=True)
class EmailStatus:
    """What we know about a visitor's current address."""

    status: str = "unchecked"
    reason: str | None = None
    provider: str | None = None
    checked_at: datetime | None = None


# ─────────────────────────── one address ───────────────────────────


def _resolve_mail_server(domain: str) -> str:
    """``found``, ``none`` (the domain itself says so) or ``unknown``."""
    try:
        records = dns.resolver.resolve(domain, "MX", lifetime=_DNS_TIMEOUT_S)
        # A single "." is a null MX: this domain takes no mail.
        return "found" if any(r.exchange != dns.name.root for r in records) else "none"
    except dns.resolver.NXDOMAIN:
        return "none"
    except dns.resolver.NoAnswer:
        pass
    except Exception:
        return "unknown"
    # Without an MX record, mail goes to the host itself.
    result = "none"
    for kind in ("A", "AAAA"):
        try:
            dns.resolver.resolve(domain, kind, lifetime=_DNS_TIMEOUT_S)
            return "found"
        except dns.resolver.NoAnswer:
            continue
        except Exception:
            result = "unknown"
    return result


async def _mail_server(domain: str) -> str:
    if settings.mock_external_apis:
        return "found"
    return await asyncio.to_thread(_resolve_mail_server, domain)


async def resolver_works() -> bool:
    """False when our own DNS is broken; then no DNS answer may be believed."""
    return await _mail_server(_KNOWN_GOOD_DOMAIN) == "found"


async def verify_address(email: str, *, dns_trusted: bool = True) -> Check:
    """Check one address: its shape, its domain's mail server, then the provider."""
    now = datetime.now(timezone.utc)
    email = normalize_email(email)
    local, _, domain = email.rpartition("@")
    if not local or not domain or any(c.isspace() for c in email):
        return Check("invalid", "invalid_format", "basic", now)
    if not _EMAIL_RE.match(email):
        # The pattern also rejects international addresses, so this proves nothing.
        return Check("unknown", "unusual_format", "basic", now)
    if domain in _DISPOSABLE_DOMAINS:
        return Check("unknown", "disposable_domain", "basic", now)

    mail_server = await _mail_server(domain) if dns_trusted else "unknown"
    if mail_server == "none":
        return Check("invalid", "no_mx_record", "basic", now, mail_server)

    answer = await email_verify_providers.verify(email)
    if answer is None:
        reason = "basic_checks_only" if mail_server == "found" else "dns_unavailable"
        return Check("unknown", reason, "basic", now, mail_server)
    return Check(answer.status, answer.reason, "hunter", answer.checked_at or now, mail_server)


# ─────────────────────────── reading ───────────────────────────


async def get_statuses(
    db: AsyncSession, site_id: str, pairs: Iterable[tuple[str, str | None]]
) -> dict[str, EmailStatus]:
    """``{visitor_id: status}`` for ``(visitor_id, current address)`` pairs. A result
    for another address counts as unchecked."""
    emails = dict(pairs)
    statuses = {visitor_id: EmailStatus() for visitor_id in emails}
    rows = await db.scalars(
        select(EmailVerification).where(
            EmailVerification.site_id == site_id, EmailVerification.visitor_id.in_(emails)
        )
    )
    for row in rows:
        email = emails[row.visitor_id]
        if email and email_hash(email) == row.email_bidx:
            statuses[row.visitor_id] = EmailStatus(
                row.status, row.reason, row.provider, row.checked_at
            )
    return statuses


async def undeliverable_addresses(db: AsyncSession, site_id: str) -> dict[str, str]:
    """``{visitor_id: blind index}`` of this site's addresses proven not to work.

    Empty when the check is off or cannot be read: a problem here must not stop a
    send. The savepoint keeps a failed read from ending the caller's transaction.
    """
    if not settings.email_verification_enabled:
        return {}
    # The server has already seen these work.
    proven = (
        select(VisitorEmail.id)
        .where(
            VisitorEmail.site_id == EmailVerification.site_id,
            VisitorEmail.email_bidx == EmailVerification.email_bidx,
            VisitorEmail.server_verified.is_(True),
        )
        .exists()
    )
    try:
        async with db.begin_nested():
            rows = await db.execute(
                select(EmailVerification.visitor_id, EmailVerification.email_bidx).where(
                    EmailVerification.site_id == site_id,
                    EmailVerification.status == "invalid",
                    EmailVerification.checked_at > func.now() - INVALID_EXPIRES,
                    ~proven,
                )
            )
            return {visitor_id: bidx for visitor_id, bidx in rows}
    except Exception as exc:
        logger.warning(
            "email_verification_read_failed", site_id=site_id, error_type=type(exc).__name__
        )
        return {}


def is_undeliverable(addresses: dict[str, str], visitor_id: str, email: str) -> bool:
    """Whether this very address, not an earlier one, is known not to work."""
    bidx = addresses.get(visitor_id)
    return bidx is not None and bidx == email_hash(email)


# ─────────────────────────── the sweep ───────────────────────────


def _due():
    """People Beam may email, whose current address is unchecked or due again."""
    ident, seen = IdentifiedVisitor, EmailVerification
    conditions = [
        ident.email.isnot(None),
        ident.email_bidx.isnot(None),
        ident.do_not_email.is_(False),
        # Leaves out company guesses and captures nobody has confirmed.
        ident.resolution_provider.in_(PERSON_LEVEL_PROVIDERS),
        ident.source_agent_visit_id.is_(None),
        ident.is_abuse_flagged.is_(False),
        # Not human_only_visitor_filter(): it hides uploaded contacts, who are the
        # cold-outbound audience.
        Visitor.is_agent_derived.is_(False),
        Visitor.do_not_resolve.is_(False),
        ~select(SuppressionEntry.id)
        .where(SuppressionEntry.email_hash == ident.email_bidx)
        .exists(),
        or_(
            seen.id.is_(None),
            seen.email_bidx != ident.email_bidx,
            seen.updated_at < func.now() - RECHECK_ANSWERED,
            and_(
                seen.status.in_(("invalid", "unknown")),
                seen.updated_at < func.now() - RECHECK_OTHERS,
            ),
        ),
    ]
    if not settings.candidate_outreach_enabled:
        # The send loop holds these back too.
        conditions.append(
            or_(
                ident.resolution_provider.not_in(GRAPH_CANDIDATE_PROVIDERS),
                identified_filter(),
            )
        )
    return conditions


def _joined(*columns):
    ident = IdentifiedVisitor
    return (
        select(*columns)
        .select_from(ident)
        .join(Site, Site.site_id == ident.site_id)
        .join(
            Visitor,
            and_(Visitor.site_id == ident.site_id, Visitor.visitor_id == ident.visitor_id),
        )
        .outerjoin(
            EmailVerification,
            and_(
                EmailVerification.site_id == ident.site_id,
                EmailVerification.visitor_id == ident.visitor_id,
            ),
        )
    )


async def _select_batch(db: AsyncSession) -> list:
    """Never-checked first, taking turns between sites so one big import cannot
    hold up everyone else."""
    order = (EmailVerification.updated_at.asc().nulls_first(), IdentifiedVisitor.id)
    turn = func.row_number().over(partition_by=IdentifiedVisitor.site_id, order_by=order)
    rows = await db.scalars(
        _joined(IdentifiedVisitor.id).where(*_due()).order_by(turn, *order).limit(SWEEP_BATCH)
    )
    return list(rows)


async def _store(
    db: AsyncSession, site_id: str, visitor_id: str, email: str, check: Check
) -> bool:
    """Save a check. False when the person was erased or has a new address."""
    bidx = email_hash(email)
    if not await lock_visitor(db, site_id, visitor_id):
        return False
    row = (
        await db.execute(
            _joined(
                IdentifiedVisitor.email_bidx,
                EmailVerification.id,
                EmailVerification.email_bidx.label("checked_bidx"),
                EmailVerification.status,
                EmailVerification.reason,
            ).where(
                IdentifiedVisitor.site_id == site_id, IdentifiedVisitor.visitor_id == visitor_id
            )
        )
    ).first()
    if row is None or row.email_bidx != bidx:
        return False

    no_longer_true = row.reason == "no_mx_record" and check.mail_server == "found"
    if (
        check.status == "unknown"
        and row.checked_bidx == bidx
        and row.status in ("valid", "invalid")
        and not no_longer_true
    ):
        # Not knowing is no reason to forget. Note only that we asked.
        await db.execute(
            update(EmailVerification)
            .where(EmailVerification.id == row.id)
            .values(updated_at=func.now())
            .execution_options(synchronize_session=False)
        )
    else:
        values = {
            "email_bidx": bidx,
            "status": check.status,
            "reason": check.reason,
            "provider": check.provider,
            "checked_at": check.checked_at,
        }
        await db.execute(
            pg_insert(EmailVerification)
            .values(site_id=site_id, visitor_id=visitor_id, **values)
            .on_conflict_do_update(
                constraint="uq_email_verification_visitor",
                # Core skips the model's onupdate.
                set_={**values, "updated_at": func.now()},
            )
        )
    await db.commit()
    return True


async def _check_one(ident_id, *, dns_trusted: bool) -> Check | None:
    """Check and store one person. No database connection is held while asking."""
    async with async_session() as db:
        # Again: this person may have opted out since the batch was picked.
        row = (
            await db.execute(
                _joined(
                    IdentifiedVisitor.site_id, IdentifiedVisitor.visitor_id, IdentifiedVisitor.email
                ).where(IdentifiedVisitor.id == ident_id, *_due())
            )
        ).first()
    if row is None:
        return None
    site_id, visitor_id, email = row
    check = await verify_address(email, dns_trusted=dns_trusted)
    if check.provider == "hunter" and not settings.mock_external_apis:
        await log_api_call(
            site_id=site_id,
            visitor_id=visitor_id,
            provider="hunter",
            category="enrichment",
            operation="email_verify",
            success=check.reason != "provider_unavailable",
        )
    async with async_session() as db:
        await _store(db, site_id, visitor_id, email, check)
    return check


async def run_email_verification_sweep() -> None:
    """Check a bounded batch of addresses. One replica at a time."""
    if not settings.email_verification_enabled or not encryption_ready():
        return
    async with async_session() as lock_db:
        locked = await lock_db.scalar(
            text("SELECT pg_try_advisory_lock(hashtext(:key))"), {"key": _SWEEP_LOCK_KEY}
        )
        if not locked:
            logger.info("email_verify_sweep_lock_busy")
            return
        try:
            await _sweep(await _select_batch(lock_db))
        finally:
            await lock_db.execute(
                text("SELECT pg_advisory_unlock(hashtext(:key))"), {"key": _SWEEP_LOCK_KEY}
            )


async def _sweep(batch: list) -> None:
    if not batch:
        return
    dns_trusted = await resolver_works()
    if not dns_trusted:
        logger.warning("email_verify_dns_unavailable")
    counts: dict[str, int] = {}
    outage = 0
    for ident_id in batch:
        try:
            check = await _check_one(ident_id, dns_trusted=dns_trusted)
        except Exception as exc:
            # The type only: a database error repeats its parameters.
            logger.warning("email_verify_failed", error_type=type(exc).__name__)
            counts["error"] = counts.get("error", 0) + 1
            continue
        if check is None:
            continue
        counts[check.status] = counts.get(check.status, 0) + 1
        outage = outage + 1 if check.reason == "provider_unavailable" else 0
        if outage == MAX_OUTAGE_STREAK:
            logger.warning("email_verify_provider_outage")
            break
    logger.info("email_verify_sweep_complete", dns_trusted=dns_trusted, **counts)
