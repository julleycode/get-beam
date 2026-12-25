"""Reach-out reasons on real Postgres: who gets them, from which rows, and that a
failed read does not take the draft down with it."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import apps.api.main  # noqa: F401  registers every ORM model
from apps.api.config import settings
from apps.api.models.draft import Draft, DraftStatus
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.models.job_change_event import JobChangeEvent
from apps.api.models.site import Site
from apps.api.models.suppression import SuppressionEntry
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services import ai_reply
from apps.api.services import enrichment_evidence as ev
from apps.api.services import job_change_detector as jcd
from apps.api.services import reach_out_reasons as ror
from apps.api.services.auto_drafter import AutoDrafter
from apps.api.services.pii_crypto import email_hash

pytestmark = pytest.mark.integration

SITE, OTHER_SITE, VID = "site_reasons", "site_reasons_b", "v-reasons"
PERSON = "jane@acme.example"
NOW = datetime.now(timezone.utc)
ALL = ["job_change", "commercial_pages", "ai_referral", "repeat_visits", "company_fact"]


def _visitor(vid: str = VID, site: str = SITE, **kw) -> Visitor:
    now = NOW.replace(tzinfo=None)
    values = {
        "identity_status": "identified",
        "pages_visited": ["https://s.example/pricing"],
        "ai_source": "chatgpt",
        "total_sessions": 4,
        **kw,
    }
    return Visitor(site_id=site, visitor_id=vid, first_seen=now, last_seen=now, **values)


@pytest_asyncio.fixture
async def db(test_engine, monkeypatch):
    monkeypatch.setattr(settings, "reach_out_reasons_enabled", True)
    monkeypatch.setattr(settings, "enrichment_extended_fields_enabled", True)
    factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        owner = User(id=uuid.uuid4(), email="owner@owner.example")
        s.add(owner)
        await s.flush()
        for site in (SITE, OTHER_SITE):
            s.add(Site(site_id=site, user_id=owner.id, name="S", url="https://s.example"))
        await s.flush()
        s.add_all(
            [
                _visitor(),
                # The same visitor id on another site, with nothing to say.
                _visitor(site=OTHER_SITE, pages_visited=[], ai_source=None, total_sessions=1),
                *(
                    IdentifiedVisitor(
                        site_id=site,
                        visitor_id=VID,
                        email=PERSON,
                        resolution_provider="form_capture",
                    )
                    for site in (SITE, OTHER_SITE)
                ),
                EnrichmentProfile(site_id=SITE, visitor_id=VID, company_name="Globex"),
                JobChangeEvent(
                    site_id=SITE,
                    visitor_id=VID,
                    prior_company="Acme",
                    new_company="Globex",
                    detected_at=NOW - timedelta(days=1),
                ),
            ]
        )
        await s.commit()
        out = await ev.record(
            s,
            site_id=SITE,
            visitor_id=VID,
            source="pdl",
            values={"company_headcount": 40, "phone": "+12025550147"},
            subject_email=PERSON,
            fetched_at=NOW,
        )
        assert out.status == "recorded"
        # Known before the job change, as the detector would have left it.
        await s.execute(
            update(EnrichmentFieldValue).values(created_at=NOW - timedelta(days=2))
        )
        await s.commit()
        yield s
        await s.rollback()


async def _load(db, vid=VID, site=SITE):
    row = (
        await db.execute(select(Visitor).where(Visitor.site_id == site, Visitor.visitor_id == vid))
    ).scalar_one()
    return await ror.load_reasons(db, row)


async def _codes(db, **kw):
    return [r["code"] for r in await _load(db, **kw)]


async def test_reasons_come_from_this_site_only(db):
    reasons = await _load(db)
    assert [r["code"] for r in reasons] == ALL
    assert reasons[-1]["evidence"] == [
        {"kind": "company_headcount", "value": 40, "source": "pdl", "observed_at": NOW}
    ]
    assert "2025550147" not in str(reasons)
    assert await _codes(db, site=OTHER_SITE) == []


async def test_company_facts_need_their_own_flag(db, monkeypatch):
    monkeypatch.setattr(settings, "enrichment_extended_fields_enabled", False)
    assert await _codes(db) == ALL[:-1]


@pytest.mark.parametrize(
    "scope", ["all", "do_not_email", "do_not_process", "do_not_sell", "erased"]
)
async def test_suppressed_people_get_none(db, scope):
    db.add(SuppressionEntry(email_hash=email_hash(PERSON), scope=scope))
    await db.commit()
    assert await _codes(db) == []


@pytest.mark.parametrize("flag", ror._STOP_FLAGS)
async def test_a_flag_set_after_loading_still_counts(db, flag):
    row = (await db.execute(select(Visitor).where(Visitor.site_id == SITE))).scalar_one()
    await db.execute(
        update(Visitor)
        .where(Visitor.site_id == SITE)
        .values({flag: True})
        .execution_options(synchronize_session=False)
    )
    assert getattr(row, flag) is False
    assert await ror.load_reasons(db, row) == []


async def test_a_merged_visitor_uses_the_identity_it_was_merged_into(db):
    db.add(
        _visitor("v-second-device", identity_status="merged", canonical_visitor_id=VID)
    )
    await db.commit()
    assert await _codes(db, vid="v-second-device") == ALL
    await db.execute(
        update(Visitor)
        .where(Visitor.site_id == SITE, Visitor.visitor_id == VID)
        .values(do_not_resolve=True)
    )
    assert await _codes(db, vid="v-second-device") == []


async def test_a_new_person_does_not_inherit_job_change_or_facts(db):
    new = "bob@initech.example"
    await db.execute(
        update(IdentifiedVisitor).where(IdentifiedVisitor.site_id == SITE).values(email=new)
    )
    out = await ev.record(
        db,
        site_id=SITE,
        visitor_id=VID,
        source="apollo",
        values={"job_title": "CTO"},
        subject_email=new,
    )
    await db.execute(
        update(EnrichmentProfile).where(EnrichmentProfile.site_id == SITE).values(**out.updates)
    )
    await db.commit()
    assert await _codes(db) == ALL[1:-1]


async def test_a_new_person_at_the_same_employer_does_not_inherit_the_job_change(db, monkeypatch):
    """The real detector writes the event. Then the visitor turns out to be somebody
    else who works at the very company the first person moved to."""

    async def no_draft(*args, **kwargs):
        return None

    monkeypatch.setattr(jcd, "_trigger_job_change_draft", no_draft)
    await db.execute(delete(JobChangeEvent).where(JobChangeEvent.site_id == SITE))
    profile = await db.scalar(select(EnrichmentProfile).where(EnrichmentProfile.site_id == SITE))
    profile.company_name = "Acme"
    await db.commit()
    event = await jcd.record_job_change(
        db,
        site=await db.scalar(select(Site).where(Site.site_id == SITE)),
        visitor=await db.scalar(select(Visitor).where(Visitor.site_id == SITE)),
        baseline=profile,
        fresh={"company_name": "Globex"},
        source="pdl",
        email=PERSON,
        confidence=0.8,
        signal="work_email_domain",
    )
    assert event is not None
    assert "job_change" in await _codes(db)

    new = "bob@globex.example"
    await db.execute(
        update(IdentifiedVisitor).where(IdentifiedVisitor.site_id == SITE).values(email=new)
    )
    await db.commit()
    # Before anything is known about the new person, and after.
    assert "job_change" not in await _codes(db)
    for source in ("pdl", "apollo"):
        out = await ev.record(
            db,
            site_id=SITE,
            visitor_id=VID,
            source=source,
            values={"company_name": "Globex"},
            subject_email=new,
            fetched_at=NOW,
        )
        for field, value in out.updates.items():
            setattr(profile, field, value)
        await db.commit()
    assert profile.company_name == "Globex"
    assert "job_change" not in await _codes(db)


@pytest.mark.parametrize("broken", [False, True])
async def test_draft_is_saved_pending_with_or_without_reasons(db, monkeypatch, broken):
    prompts = []

    async def model(system, user):
        prompts.append(user)
        return "A draft"

    async def no_key(*a):
        return None

    async def fail(session, visitor):
        # A real database error, which aborts the transaction it happens in.
        await session.execute(text("select * from no_such_table"))

    monkeypatch.setattr(ai_reply, "_resolve_ai_key", no_key)
    monkeypatch.setattr(ai_reply, "_gemini_draft", model)
    if broken:
        monkeypatch.setattr(ror, "load_reasons", fail)
    user = (await db.execute(select(User))).scalar_one()
    visitor = (await db.execute(select(Visitor).where(Visitor.site_id == SITE))).scalar_one()
    await AutoDrafter(db).generate_for_visitor(
        visitor=visitor,
        enrichment_data={"full_name": "Jane Doe"},
        social_context={"recent_posts": [{"content": "A post", "platform": "linkedin"}]},
        user=user,
    )
    drafts = (await db.execute(select(Draft))).scalars().all()
    assert [(d.status, d.visitor_id) for d in drafts] == [(DraftStatus.pending, VID)]
    assert ("Globex" in prompts[0]) is not broken
    assert "pricing" not in prompts[0] and "2025550147" not in prompts[0]
