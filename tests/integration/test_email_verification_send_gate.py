"""Address checks on real Postgres: who is checked, what is kept, who is not emailed.

DNS and Hunter are faked. Nothing is sent: both mail clients are replaced.
"""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select, text, update
from structlog.testing import capture_logs

from apps.api.config import settings
from apps.api.models.api_usage import ApiUsageLog
from apps.api.models.campaign import Campaign, CampaignTouchpoint
from apps.api.models.database import async_session
from apps.api.models.email_verification import EmailVerification
from apps.api.models.segment import Segment, SegmentMember
from apps.api.models.site import Site
from apps.api.models.suppression import SuppressionEntry
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.models.visitor_email import VisitorEmail
from apps.api.services import campaign_sender, cold_outreach, email_verifier
from apps.api.services.email_verify_providers import ProviderAnswer
from apps.api.services.pii_crypto import email_hash

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

ADDRESS = "1 Test Street, Springfield 12345"


def _utc() -> datetime:
    return datetime.now(timezone.utc)


@pytest.fixture(autouse=True)
def world(monkeypatch):
    """Flags on, working mail servers, a provider that answers from ``answers``."""
    w = SimpleNamespace(asked=[], answers={}, mail={}, sent=[], gmail=[], during=None)
    for name, value in {
        "email_verification_enabled": True,
        "mock_external_apis": False,
        "candidate_outreach_enabled": False,
    }.items():
        monkeypatch.setattr(settings, name, value)

    async def mail_server(domain):
        return w.mail.get(domain, w.mail.get("*", "found"))

    async def provider(email):
        w.asked.append(email)
        if w.during:
            await w.during(email)
        return w.answers.get(email, w.answers.get("*"))

    monkeypatch.setattr(email_verifier, "_mail_server", mail_server)
    monkeypatch.setattr(email_verifier.email_verify_providers, "verify", provider)

    async def beam(self, *, to_email, **kw):
        w.sent.append(to_email)

    async def gmail(_db, _sender, *, to_email, **kw):
        w.gmail.append(to_email)

    async def sender_for_site(_db, _site_id):
        return w.gmail_account

    async def reserve(_site_id):
        return True

    async def release(_site_id):
        return None

    w.gmail_account = None
    monkeypatch.setattr(campaign_sender.EmailSender, "send", beam)
    monkeypatch.setattr(campaign_sender, "send_via_gmail", gmail)
    monkeypatch.setattr(campaign_sender, "resolve_sender_for_site", sender_for_site)
    monkeypatch.setattr(campaign_sender, "check_and_reserve_email", reserve)
    monkeypatch.setattr(campaign_sender, "release_email_reservation", release)
    return w


@pytest_asyncio.fixture
async def site(test_db):
    user = User(email=f"ev-{uuid.uuid4().hex[:8]}@test.example", full_name="Owner")
    test_db.add(user)
    await test_db.flush()
    row = Site(
        site_id=f"ev_{uuid.uuid4().hex[:8]}",
        user_id=user.id,
        name="Ev",
        url="https://ev.example.com",
        postal_address=ADDRESS,
    )
    test_db.add(row)
    await test_db.commit()
    return row.site_id


def _email(name: str) -> str:
    return f"{name.removeprefix('import:')}@acme.example"


async def _person(db, site, name, *, provider="form_capture", visitor=None, **ident) -> str:
    now = _utc().replace(tzinfo=None)
    db.add(
        Visitor(
            site_id=site,
            visitor_id=name,
            first_seen=now,
            last_seen=now,
            **{"identity_status": "identified", **(visitor or {})},
        )
    )
    db.add(
        IdentifiedVisitor(
            site_id=site,
            visitor_id=name,
            resolution_provider=provider,
            **{"email": _email(name), **ident},
        )
    )
    await db.commit()
    return _email(name)


async def _checked(db, site, name, status="invalid", *, email=None, days=0, reason=None, asked=0):
    db.add(
        EmailVerification(
            site_id=site,
            visitor_id=name,
            email_bidx=email_hash(email or _email(name)),
            status=status,
            reason=reason,
            provider="hunter",
            checked_at=_utc() - timedelta(days=days),
            updated_at=_utc() - timedelta(days=asked),
        )
    )
    await db.commit()


async def _campaign(db, site, *names) -> Campaign:
    segment = Segment(site_id=site, name="Seg", visitor_count=len(names))
    db.add(segment)
    await db.flush()
    db.add_all(SegmentMember(segment_id=segment.id, visitor_id=n, site_id=site) for n in names)
    campaign = Campaign(
        site_id=site,
        segment_id=segment.id,
        name="C",
        campaign_type="email",
        status="active",
        plan={"touchpoints": [{"channel": "email", "step": 1, "subject": "Hi", "body": "Hello"}]},
    )
    db.add(campaign)
    await db.commit()
    return campaign


async def _row(site, name) -> EmailVerification | None:
    async with async_session() as db:
        return await db.scalar(
            select(EmailVerification).where(
                EmailVerification.site_id == site, EmailVerification.visitor_id == name
            )
        )


# ─────────────────────────── sending ───────────────────────────


async def test_only_a_current_invalid_is_skipped(test_db, site, world):
    for name in ("bad", "good", "anyone", "unsure", "unseen"):
        await _person(test_db, site, name)
    await _checked(test_db, site, "bad", "invalid")
    await _checked(test_db, site, "good", "valid")
    await _checked(test_db, site, "anyone", "catch_all")
    await _checked(test_db, site, "unsure", "unknown")
    campaign = await _campaign(test_db, site, "bad", "good", "anyone", "unsure", "unseen")

    summary = await campaign_sender.send_campaign_emails(test_db, campaign)

    assert sorted(world.sent) == [
        f"{n}@acme.example" for n in ("anyone", "good", "unseen", "unsure")
    ]
    assert summary["skipped_invalid_email"] == 1 and summary["sent"] == 4
    claims = await test_db.scalars(select(CampaignTouchpoint.visitor_id))
    assert "bad" not in claims.all()


async def test_a_changed_address_is_not_blocked(test_db, site, world):
    await _person(test_db, site, "moved")
    await _checked(test_db, site, "moved", email="old@acme.example")
    summary = await campaign_sender.send_campaign_emails(
        test_db, await _campaign(test_db, site, "moved")
    )
    assert summary["sent"] == 1 and summary["skipped_invalid_email"] == 0


async def test_an_old_invalid_expires(test_db, site, world):
    for name, days in (("fresh", 89), ("stale", 91)):
        await _person(test_db, site, name)
        await _checked(test_db, site, name, days=days)
    await campaign_sender.send_campaign_emails(
        test_db, await _campaign(test_db, site, "fresh", "stale")
    )
    assert world.sent == ["stale@acme.example"]


async def test_an_address_the_server_saw_working_is_never_blocked(test_db, site, world):
    for name, proven in (("proven", True), ("claimed", False)):
        email = await _person(test_db, site, name)
        await _checked(test_db, site, name)
        test_db.add(
            VisitorEmail(site_id=site, visitor_id=name, email=email, server_verified=proven)
        )
    await test_db.commit()
    await campaign_sender.send_campaign_emails(
        test_db, await _campaign(test_db, site, "proven", "claimed")
    )
    assert world.sent == ["proven@acme.example"]


async def test_failed_status_read_still_sends(test_db, site, world):
    """The read fails in Postgres, which would otherwise end the transaction."""
    for name in ("one", "two"):
        await _person(test_db, site, name)
    campaign = await _campaign(test_db, site, "one", "two")
    await test_db.execute(text("ALTER TABLE email_verifications RENAME COLUMN status TO gone"))
    await test_db.commit()
    with capture_logs() as logs:
        summary = await campaign_sender.send_campaign_emails(test_db, campaign)
    assert summary["sent"] == 2
    assert "email_verification_read_failed" in [entry["event"] for entry in logs]


async def test_flag_off_changes_nothing(test_db, site, world, monkeypatch):
    monkeypatch.setattr(settings, "email_verification_enabled", False)
    await _person(test_db, site, "bad")
    await _checked(test_db, site, "bad")
    summary = await campaign_sender.send_campaign_emails(
        test_db, await _campaign(test_db, site, "bad")
    )
    assert summary["sent"] == 1
    assert "skipped_invalid_email" not in summary

    await _person(test_db, site, "due")
    await email_verifier.run_email_verification_sweep()
    assert not world.asked and await _row(site, "due") is None


async def test_cold_send_checks_uploaded_contacts_too(test_db, site, world):
    world.gmail_account = object()
    for name in ("import:ok", "import:bad"):
        await _person(
            test_db, site, name, provider="contact_import", visitor={"is_imported_contact": True}
        )
    campaign = await _campaign(test_db, site, "import:ok", "import:bad")
    world.answers = {"bad@acme.example": ProviderAnswer("invalid", "provider_invalid")}
    await email_verifier.run_email_verification_sweep()
    assert (await _row(site, "import:bad")).status == "invalid"

    summary = await campaign_sender.send_campaign_emails(test_db, campaign)
    assert world.gmail == ["ok@acme.example"] and world.sent == []
    assert summary["skipped_invalid_email"] == 1 and summary["held_needs_gmail"] == 0


async def test_new_cold_audience_leaves_out_dead_addresses(test_db, site, monkeypatch):
    for name in ("import:ok", "import:bad"):
        await _person(
            test_db, site, name, provider="contact_import", visitor={"is_imported_contact": True}
        )
    await _checked(test_db, site, "import:bad")
    assert await cold_outreach.eligible_contact_ids(test_db, site) == ["import:ok"]
    monkeypatch.setattr(settings, "email_verification_enabled", False)
    assert len(await cold_outreach.eligible_contact_ids(test_db, site)) == 2


# ─────────────────────────── the sweep ───────────────────────────


async def test_sweep_stores_the_answer_and_logs_the_call(test_db, site, world):
    when = _utc() - timedelta(days=20)
    email = await _person(test_db, site, "ada")
    world.answers = {"*": ProviderAnswer("valid", None, when)}
    with capture_logs() as logs:
        await email_verifier.run_email_verification_sweep()
    row = await _row(site, "ada")
    assert (row.status, row.provider, row.checked_at) == ("valid", "hunter", when)
    assert row.email_bidx == email_hash(email)
    assert _utc() - row.updated_at < timedelta(minutes=1)
    assert email not in str(logs)
    calls = (await test_db.scalars(select(ApiUsageLog).where(ApiUsageLog.site_id == site))).all()
    assert [(c.provider, c.operation, c.success) for c in calls] == [
        ("hunter", "email_verify", True)
    ]

    # Hunter's date is weeks old, but we asked just now.
    await email_verifier.run_email_verification_sweep()
    assert world.asked == [email]


async def test_without_the_provider_nobody_becomes_valid(test_db, site, world):
    await _person(test_db, site, "ada")
    await email_verifier.run_email_verification_sweep()
    row = await _row(site, "ada")
    assert (row.status, row.reason, row.provider) == ("unknown", "basic_checks_only", "basic")


async def test_people_beam_may_not_contact_are_never_checked(test_db, site, world):
    await _person(test_db, site, "opted", do_not_email=True)
    await _person(test_db, site, "private", visitor={"do_not_resolve": True})
    await _person(test_db, site, "claimed", provider="browser_capture")
    await _person(test_db, site, "company", provider="hunter")
    await _person(test_db, site, "agent", source_agent_visit_id="a-1")
    await _person(test_db, site, "flood", is_abuse_flagged=True)
    await _person(
        test_db, site, "guess", provider="rb2b", visitor={"identity_status": "candidate"}
    )
    suppressed = await _person(test_db, site, "suppressed")
    test_db.add(SuppressionEntry(email_hash=email_hash(suppressed), scope="do_not_process"))
    await test_db.commit()
    await _person(test_db, site, "confirmed", provider="rb2b")
    await email_verifier.run_email_verification_sweep()
    assert world.asked == ["confirmed@acme.example"]


async def test_recheck_periods(test_db, site, world):
    for status, days in (
        ("valid", 89), ("valid", 91), ("catch_all", 89), ("catch_all", 91),
        ("invalid", 6), ("invalid", 8), ("unknown", 6), ("unknown", 8),
    ):
        name = f"{status}-{days}"
        await _person(test_db, site, name)
        await _checked(test_db, site, name, status, asked=days)
    await _person(test_db, site, "moved")
    await _checked(test_db, site, "moved", "valid", email="old@acme.example")
    await email_verifier.run_email_verification_sweep()
    assert sorted(world.asked) == [
        f"{n}@acme.example" for n in ("catch_all-91", "invalid-8", "moved", "unknown-8", "valid-91")
    ]


async def test_not_knowing_does_not_erase_an_answer(test_db, site, world):
    world.answers = {"*": ProviderAnswer("unknown", "provider_pending")}
    for name, status in (("yes", "valid"), ("no", "invalid")):
        await _person(test_db, site, name)
        await _checked(test_db, site, name, status, days=100, asked=100, reason="provider_invalid")
    await _person(test_db, site, "moved")
    await _checked(test_db, site, "moved", "invalid", email="old@acme.example")
    await email_verifier.run_email_verification_sweep()
    for name, status in (("yes", "valid"), ("no", "invalid"), ("moved", "unknown")):
        row = await _row(site, name)
        assert row.status == status
        assert _utc() - row.updated_at < timedelta(minutes=1), "asked just now, so not again soon"
    assert _utc() - (await _row(site, "no")).checked_at > timedelta(days=99)


async def test_a_domain_that_accepts_mail_again_stops_blocking(test_db, site, world):
    for name in ("back", "refused"):
        await _person(test_db, site, name)
    await _checked(test_db, site, "back", reason="no_mx_record", asked=8)
    await _checked(test_db, site, "refused", reason="provider_invalid", asked=8)
    world.mail = {"gmail.com": "found", "*": "unknown"}
    await email_verifier.run_email_verification_sweep()
    assert (await _row(site, "back")).status == "invalid", "an outage proves nothing"

    await test_db.execute(
        update(EmailVerification).values(updated_at=_utc() - timedelta(days=8))
    )
    await test_db.commit()
    world.mail = {}
    await email_verifier.run_email_verification_sweep()
    assert (await _row(site, "back")).status == "unknown"
    assert (await _row(site, "refused")).status == "invalid"


async def test_a_broken_resolver_condemns_nobody(test_db, site, world):
    await _person(test_db, site, "ada")
    world.mail = {"*": "none"}
    await email_verifier.run_email_verification_sweep()
    row = await _row(site, "ada")
    assert (row.status, row.reason) == ("unknown", "dns_unavailable")


async def test_a_provider_outage_ends_the_sweep_early(test_db, site, world):
    world.answers = {"*": ProviderAnswer("unknown", "provider_unavailable")}
    for i in range(6):
        await _person(test_db, site, f"p{i}")
    await email_verifier.run_email_verification_sweep()
    assert len(world.asked) == email_verifier.MAX_OUTAGE_STREAK


async def test_a_big_import_does_not_hold_up_another_site(test_db, site, world, monkeypatch):
    monkeypatch.setattr(email_verifier, "SWEEP_BATCH", 4)
    owner = await test_db.scalar(select(Site.user_id).where(Site.site_id == site))
    small = f"small_{uuid.uuid4().hex[:6]}"
    test_db.add(Site(site_id=small, user_id=owner, name="S", url="https://s.example.com"))
    await test_db.commit()
    for i in range(8):
        await _person(test_db, site, f"big{i}")
    await _person(test_db, small, "only")
    await email_verifier.run_email_verification_sweep()
    assert len(world.asked) == 4 and "only@acme.example" in world.asked


async def test_someone_erased_or_moved_while_asking_gets_no_row(test_db, site, world):
    async def meanwhile(email):
        async with async_session() as db:
            if email.startswith("erased"):
                for model in (IdentifiedVisitor, Visitor):
                    await db.execute(delete(model).where(model.visitor_id == "erased"))
            else:
                ident = await db.scalar(
                    select(IdentifiedVisitor).where(IdentifiedVisitor.visitor_id == "moved")
                )
                ident.email = "new@acme.example"
            await db.commit()

    for name in ("erased", "moved"):
        await _person(test_db, site, name)
    world.during = meanwhile
    world.answers = {"*": ProviderAnswer("invalid", "provider_invalid")}
    await email_verifier.run_email_verification_sweep()
    assert len(world.asked) == 2
    async with async_session() as db:
        assert await db.scalar(select(func.count()).select_from(EmailVerification)) == 0


async def test_opting_out_mid_sweep_is_respected(test_db, site, world):
    async def meanwhile(_email):
        async with async_session() as db:
            await db.execute(update(IdentifiedVisitor).values(do_not_email=True))
            await db.commit()

    world.during = meanwhile
    for name in ("a", "b"):
        await _person(test_db, site, name)
    await email_verifier.run_email_verification_sweep()
    assert len(world.asked) == 1


async def test_only_one_replica_sweeps(test_db, site, world):
    await _person(test_db, site, "ada")
    key = {"key": email_verifier._SWEEP_LOCK_KEY}
    async with async_session() as other:
        await other.execute(text("SELECT pg_advisory_lock(hashtext(:key))"), key)
        await email_verifier.run_email_verification_sweep()
        assert not world.asked
        await other.execute(text("SELECT pg_advisory_unlock(hashtext(:key))"), key)
    await email_verifier.run_email_verification_sweep()
    assert len(world.asked) == 1


async def test_statuses_for_the_page(test_db, site):
    for name in ("ada", "moved"):
        await _person(test_db, site, name)
    await _checked(test_db, site, "ada", "valid")
    await _checked(test_db, site, "moved", "valid", email="old@acme.example")
    found = await email_verifier.get_statuses(
        test_db,
        site,
        [("ada", "ADA@acme.example"), ("moved", "moved@acme.example"), ("none", None)],
    )
    assert {k: v.status for k, v in found.items()} == {
        "ada": "valid",
        "moved": "unchecked",
        "none": "unchecked",
    }
    assert found["ada"].provider == "hunter" and found["ada"].checked_at
