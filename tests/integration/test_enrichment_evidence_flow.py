"""Enrichment evidence on real Postgres: what is stored, shown, scoped and erased.

Evidence writing swallows its own failures, so every test here also fails when one
is logged: otherwise "nothing stored" would look like "nothing to store".
"""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apps.api.config import settings
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.models.job_change_event import JobChangeEvent
from apps.api.models.site import Site
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services import enricher as enricher_mod
from apps.api.services import enrichment_evidence as ev
from apps.api.services import job_change_detector as jcd
from apps.api.services import tinyfish_reader
from apps.api.services.enricher import Enricher, ProviderUnavailable
from apps.api.services.redis_client import get_redis
from tests.integration.enrichment_world import waiting_or_done

pytestmark = pytest.mark.integration

SITE, VID = "site_evidence", "v-evidence"
PERSON = "jane@acme.example"
OTHER = "bob@globex.example"
LINKEDIN = "https://linkedin.com/in/jane-secret"
WEEK_AGO = datetime.now(timezone.utc) - timedelta(days=7)


@pytest.fixture(autouse=True)
def write_failures(monkeypatch):
    failures: list[dict] = []
    original = ev.logger.warning

    def warning(event, **kw):
        if event == "enrichment_evidence_write_failed":
            failures.append(kw)
        return original(event, **kw)

    monkeypatch.setattr(ev.logger, "warning", warning)
    yield failures
    assert failures == [], "evidence was not stored"


@pytest_asyncio.fixture
async def factory(test_engine):
    return async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


async def _add_site(s, site_id: str, owner: uuid.UUID) -> None:
    s.add(Site(site_id=site_id, user_id=owner, name="S", url="https://s.example"))
    await s.flush()


def _visitor(site_id: str = SITE, vid: str = VID, **kw) -> Visitor:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    kw.setdefault("identity_status", "identified")
    return Visitor(site_id=site_id, visitor_id=vid, first_seen=now, last_seen=now, **kw)


@pytest_asyncio.fixture
async def db(factory):
    async with factory() as s:
        await _add_site(s, SITE, uuid.uuid4())
        s.add(_visitor())
        s.add(IdentifiedVisitor(site_id=SITE, visitor_id=VID, email=PERSON))
        await s.commit()
        yield s
        await s.rollback()


async def _record(db, source, values, email=PERSON, **kw):
    out = await ev.record(
        db,
        site_id=SITE,
        visitor_id=VID,
        source=source,
        values=values,
        subject_email=email,
        **kw,
    )
    if not out.gone and out.updates:
        profile = await _profile(db)
        if profile is None:
            profile = EnrichmentProfile(site_id=SITE, visitor_id=VID)
            db.add(profile)
        for field, value in out.updates.items():
            setattr(profile, field, value)
    await db.commit()
    return out


async def _profile(db) -> EnrichmentProfile | None:
    return (
        await db.execute(
            select(EnrichmentProfile)
            .where(EnrichmentProfile.site_id == SITE, EnrichmentProfile.visitor_id == VID)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()


async def _sources(db, field: str) -> list[tuple]:
    entry = (await ev.load_evidence(db, SITE, VID)).get(field, {"sources": []})
    return [(s["source"], s["value"], s["displayed"]) for s in entry["sources"]]


# ─────────────────────────── storing and reading ───────────────────────────


async def test_every_field_is_stored_and_read_back(db):
    values = {
        "job_title": "Engineer",
        "company_name": "Acme",
        "company_size": "11-50",
        "industry": "Software",
        "seniority_level": "senior",
        "linkedin_url": LINKEDIN,
        "linkedin_headline": "Builds things",
        "twitter_handle": "jane",
        "facebook_url": "https://facebook.com/jane",
        "github_url": "https://github.com/jane",
        "personal_website": "https://jane.example",
        "company_headcount": 42,
        "company_revenue_range": "$1M-$10M",
        "company_funding_total_usd": 1000000,
        "company_funding_stage": "seed",
        "company_last_funding_date": "2024-01-01",
        "company_technologies": ["React"],
        "phone": "+14155550100",
    }
    assert set(values) == set(ev.EVIDENCE_FIELDS)
    out = await _record(
        db, "pdl", {**values, "_likelihood": 9, "city": "Paris"}, fetched_at=WEEK_AGO
    )

    assert out.status == "recorded"
    assert out.updates == {f: values[f] for f in ev.PROFILE_FIELDS}
    evidence = await ev.load_evidence(db, SITE, VID)
    assert {f: e["sources"][0]["value"] for f, e in evidence.items()} == values
    for entry in evidence.values():
        assert entry["status"] == "recorded" and entry["conflict"] is False
        assert entry["sources"][0]["displayed"] is True
        assert entry["sources"][0]["fetched_at"] == WEEK_AGO
        assert entry["sources"][0]["confidence"] is None

    raw = (await db.execute(text("SELECT * FROM enrichment_field_values"))).mappings().all()
    assert len(raw) == len(values)
    for row in raw:
        encrypted = row["field"] in ev.ENCRYPTED_FIELDS
        assert (row["value"] is None) is encrypted
        assert (row["value_ciphertext"] is not None) is encrypted
    assert LINKEDIN not in str([dict(r) for r in raw])
    assert PERSON not in str([dict(r) for r in raw])


async def test_disagreeing_sources_are_both_kept(db):
    await _record(db, "pdl", {"company_name": "Acme", "job_title": "Engineer"})
    await _record(db, "apollo", {"company_name": "Globex", "job_title": "engineer"})

    evidence = await ev.load_evidence(db, SITE, VID)
    assert evidence["company_name"]["conflict"] is True
    assert evidence["job_title"]["conflict"] is False
    assert await _sources(db, "company_name") == [
        ("pdl", "Acme", True),
        ("apollo", "Globex", False),
    ]
    assert (await _profile(db)).company_name == "Acme"


async def test_better_source_replaces_a_worse_one_whatever_the_order(db):
    await _record(db, "email_domain", {"company_name": "acme"})
    await _record(db, "apollo", {"company_name": "Globex"})
    assert (await _profile(db)).company_name == "Globex"
    await _record(db, "manual", {"company_name": "Owner Said"})
    await _record(db, "pdl", {"company_name": "Acme"})
    await _record(db, "email_domain", {"company_name": "acme"})
    assert (await _profile(db)).company_name == "Owner Said"
    assert len(await _sources(db, "company_name")) == 4


async def test_same_source_corrects_itself_without_a_leftover(db):
    await _record(db, "pdl", {"job_title": "Engineer"})
    await _record(db, "pdl", {"job_title": "Manager"})
    assert await _sources(db, "job_title") == [("pdl", "Manager", True)]


async def test_empty_answers_delete_nothing(db):
    await _record(db, "pdl", {"job_title": "Engineer"})
    out = await _record(db, "pdl", {"job_title": None, "industry": ""})
    assert out.updates == {}
    assert await _sources(db, "job_title") == [("pdl", "Engineer", True)]


# ─────────────────────────── legacy values ───────────────────────────


async def test_value_from_before_evidence_is_not_recorded(db):
    db.add(EnrichmentProfile(site_id=SITE, visitor_id=VID, job_title="Old title"))
    await db.commit()
    assert await ev.load_evidence(db, SITE, VID) == {
        "job_title": {"status": "not_recorded", "conflict": False, "sources": []}
    }


async def test_legacy_value_is_kept_when_replaced(db):
    db.add(EnrichmentProfile(site_id=SITE, visitor_id=VID, job_title="Old title"))
    await db.commit()
    await _record(db, "pdl", {"job_title": "New title"}, fetched_at=WEEK_AGO)
    entry = (await ev.load_evidence(db, SITE, VID))["job_title"]
    assert [(s["source"], s["value"], s["displayed"]) for s in entry["sources"]] == [
        ("pdl", "New title", True),
        ("unrecorded", "Old title", False),
    ]
    assert entry["sources"][1]["fetched_at"] is None


async def test_domain_guess_does_not_replace_a_legacy_value(db):
    db.add(EnrichmentProfile(site_id=SITE, visitor_id=VID, company_name="Acme Holdings"))
    await db.commit()
    await _record(db, "email_domain", {"company_name": "acme"})
    assert (await _profile(db)).company_name == "Acme Holdings"
    assert await _sources(db, "company_name") == [
        ("email_domain", "acme", False),
        ("unrecorded", "Acme Holdings", True),
    ]


# ─────────────────────────── another person ───────────────────────────


async def _becomes(db, email: str) -> None:
    await db.execute(
        update(IdentifiedVisitor)
        .where(IdentifiedVisitor.visitor_id == VID)
        .values(email=email)
        .execution_options(synchronize_session=False)
    )
    await db.commit()


async def test_previous_person_evidence_is_dropped(db):
    await _record(db, "manual", {"industry": "Typed about the old person"})
    await _record(db, "pdl", {"company_name": "Acme", "job_title": "CEO", "phone": "+14155550100"})
    await _becomes(db, OTHER)

    # Hidden at once, before anything is written for the new person.
    evidence = await ev.load_evidence(db, SITE, VID)
    assert "phone" not in evidence
    assert evidence["company_name"]["sources"] == []

    # A worse source than the old person's PDL row still wins.
    await _record(db, "apollo", {"company_name": "Globex"}, email=OTHER)
    profile = await _profile(db)
    assert (profile.company_name, profile.job_title) == ("Globex", None)
    assert profile.industry is None
    assert await _sources(db, "company_name") == [("apollo", "Globex", True)]
    left = (await db.execute(select(EnrichmentFieldValue.source))).scalars().all()
    assert left == ["apollo"]


async def test_a_guess_from_the_address_does_not_disagree_with_a_real_name(db):
    await _record(db, "pdl", {"company_name": "Beam"})
    await _record(db, "email_domain", {"company_name": "Getbeam"})
    assert (await ev.load_evidence(db, SITE, VID))["company_name"]["conflict"] is False
    await _record(db, "apollo", {"company_name": "Globex"})
    assert (await ev.load_evidence(db, SITE, VID))["company_name"]["conflict"] is True


async def test_late_answer_about_the_previous_person_is_refused(db):
    await _record(db, "pdl", {"company_name": "Acme"})
    await _becomes(db, OTHER)
    assert (await _record(db, "apollo", {"job_title": "CEO"}, email=PERSON)).gone
    assert "job_title" not in await ev.load_evidence(db, SITE, VID)


async def test_merged_visitor_uses_the_address_it_was_merged_into(db):
    db.add(_visitor(vid="v-canonical"))
    db.add(IdentifiedVisitor(site_id=SITE, visitor_id="v-canonical", email=OTHER))
    await db.execute(delete(IdentifiedVisitor).where(IdentifiedVisitor.visitor_id == VID))
    await db.execute(
        update(Visitor).where(Visitor.visitor_id == VID).values(canonical_visitor_id="v-canonical")
    )
    await db.commit()
    assert (await _record(db, "pdl", {"company_name": "Globex"}, email=OTHER)).status == "recorded"
    assert await _sources(db, "company_name") == [("pdl", "Globex", True)]


async def test_manual_identify_records_and_drops_the_old_person(db, test_client):
    from apps.api.dependencies import get_current_user
    from apps.api.main import app

    owner = (await db.execute(select(Site.user_id).where(Site.site_id == SITE))).scalar_one()
    app.dependency_overrides[get_current_user] = lambda: User(id=owner, email="o@x.example")
    try:
        await _record(db, "pdl", {"company_name": "Acme", "job_title": "CEO"})
        url = f"/api/v1/visitors/{SITE}/{VID}/identify"
        # An address alone is enough to make the old values somebody else's.
        assert (await test_client.post(url, json={"email": OTHER})).status_code == 200
        profile = await _profile(db)
        assert (profile.company_name, profile.job_title) == (None, None)
        resp = await test_client.post(url, json={"email": OTHER, "company_name": "Globex"})
        assert resp.status_code == 200
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert await _sources(db, "company_name") == [("manual", "Globex", True)]


# ─────────────────────────── erasure ───────────────────────────


async def test_erased_visitor_gets_nothing(db):
    await db.execute(delete(Visitor))
    await db.commit()
    assert (await _record(db, "pdl", {"company_name": "Acme"})).gone
    assert (await db.execute(select(EnrichmentFieldValue.id))).first() is None
    assert await _profile(db) is None


async def _erase(factory) -> None:
    """The lock and delete order of delete_visitor_data."""
    async with factory() as s:
        await s.execute(select(Visitor.id).where(Visitor.visitor_id == VID).with_for_update())
        for model in (EnrichmentProfile, EnrichmentFieldValue, Visitor):
            await s.execute(delete(model).where(model.visitor_id == VID))
        await s.commit()


async def test_erasure_waits_for_an_enrichment_and_removes_its_rows(db, factory):
    async with factory() as writer:
        out = await ev.record(
            writer,
            site_id=SITE,
            visitor_id=VID,
            source="pdl",
            values={"company_name": "Acme"},
            subject_email=PERSON,
        )
        assert out.status == "recorded"
        erasing = asyncio.create_task(_erase(factory))
        await waiting_or_done(factory, [erasing])
        assert not erasing.done(), "erasure must wait for the writer"
        await writer.commit()
        await asyncio.wait_for(erasing, 20)
    assert (await db.execute(select(EnrichmentFieldValue.id))).first() is None


async def test_enrichment_waits_for_an_erasure_and_writes_nothing(db, factory):
    async with factory() as eraser:
        await eraser.execute(
            select(Visitor.id).where(Visitor.visitor_id == VID).with_for_update()
        )
        writing = asyncio.create_task(_record(db, "pdl", {"company_name": "Acme"}))
        await waiting_or_done(factory, [writing])
        assert not writing.done(), "the writer must wait for the erasure"
        await eraser.execute(delete(Visitor).where(Visitor.visitor_id == VID))
        await eraser.commit()
        assert (await asyncio.wait_for(writing, 20)).gone
    assert (await db.execute(select(EnrichmentFieldValue.id))).first() is None


# ─────────────────────────── the waterfall ───────────────────────────


@pytest.fixture
def waterfall(monkeypatch):
    """enrich_tier1 with scripted people providers and no follow-up lookups."""
    monkeypatch.setattr(settings, "people_data_labs_api_key", "k")
    monkeypatch.setattr(settings, "tinyfish_enrichment_enabled", False)
    script = SimpleNamespace(pdl=None, apollo=None)

    def answer(value):
        if isinstance(value, Exception):
            raise value
        return value

    async def pdl(self, email, **kw):
        return answer(script.pdl)

    async def apollo(self, email, **kw):
        return answer(script.apollo)

    monkeypatch.setattr(Enricher, "_enrich_pdl", pdl)
    monkeypatch.setattr(Enricher, "_enrich_apollo", apollo)
    return script


async def _enrich(db):
    visitor = (await db.execute(select(Visitor).where(Visitor.visitor_id == VID))).scalar_one()
    identified = (await db.execute(select(IdentifiedVisitor))).scalars().first()
    return visitor, await Enricher(db).enrich_tier1(visitor, identified)


async def test_tier1_records_the_provider_and_its_own_date(db, waterfall):
    waterfall.pdl = {
        "company_name": "Acme",
        "job_title": "CEO",
        "_fetched_at": WEEK_AGO.isoformat(),
        "_likelihood": 9,
    }
    _, profile = await _enrich(db)
    assert profile.company_name == "Acme"
    source = (await ev.load_evidence(db, SITE, VID))["company_name"]["sources"][0]
    assert (source["source"], source["fetched_at"]) == ("pdl", WEEK_AGO)
    assert source["confidence"] is None


async def test_domain_company_during_an_outage_is_retried(db, waterfall, monkeypatch, factory):
    waterfall.pdl = ProviderUnavailable("down")
    visitor, _ = await _enrich(db)
    assert visitor.enrichment_status == "partial"
    source = (await ev.load_evidence(db, SITE, VID))["company_name"]["sources"][0]
    assert source["source"] == "email_domain"
    assert source["confidence_basis"] == "people_providers_unavailable"

    from apps.api.jobs import backfill_enrichment as job

    async def selected() -> int:
        async with factory() as s:
            query = (
                select(Visitor.visitor_id)
                .outerjoin(
                    EnrichmentProfile,
                    (EnrichmentProfile.site_id == Visitor.site_id)
                    & (EnrichmentProfile.visitor_id == Visitor.visitor_id),
                )
                .where(job._guessed_during_an_outage())
            )
            return len((await s.execute(query)).all())

    assert await selected() == 0, "not within 24 hours"
    await db.execute(
        update(EnrichmentFieldValue).values(
            updated_at=datetime.now(timezone.utc) - timedelta(hours=25)
        )
    )
    await db.commit()
    assert await selected() == 1, "once, not once per evidence row"

    waterfall.pdl = {"company_name": "Acme", "_fetched_at": WEEK_AGO.isoformat()}
    await _enrich(db)
    assert await selected() == 0, "found now"


async def test_conclusive_miss_removes_the_retry_marker(db, waterfall):
    waterfall.pdl = ProviderUnavailable("down")
    await _enrich(db)
    waterfall.pdl = None
    await _enrich(db)
    source = (await ev.load_evidence(db, SITE, VID))["company_name"]["sources"][0]
    assert source["confidence_basis"] is None


async def test_visitor_erased_during_the_provider_call(db, waterfall, factory, monkeypatch):
    async def pdl(self, email, **kw):
        await _erase(factory)
        return {"company_name": "Acme"}

    monkeypatch.setattr(Enricher, "_enrich_pdl", pdl)
    _, profile = await _enrich(db)
    assert profile is None
    async with factory() as s:
        assert (await s.execute(select(EnrichmentProfile.id))).first() is None
        assert (await s.execute(select(EnrichmentFieldValue.id))).first() is None


async def test_visitor_erased_after_the_first_write(db, waterfall, factory, monkeypatch):
    waterfall.pdl = {"company_name": "Acme", "twitter_handle": "jane"}
    monkeypatch.setattr(settings, "twitterapi_io_api_key", "k")

    async def twitter(self, *a, **kw):
        await _erase(factory)
        return None

    monkeypatch.setattr(Enricher, "_enrich_twitter", twitter)
    _, profile = await _enrich(db)
    assert profile is None
    async with factory() as s:
        assert (await s.execute(select(EnrichmentProfile.id))).first() is None


# ─────────────────────────── cache scope, real Redis ───────────────────────────


async def test_cached_record_belongs_to_one_owner(db, monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        return httpx.Response(200, json={"data": {"job_title": "CEO"}, "likelihood": 8})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        enricher_mod.httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setattr(settings, "people_data_labs_api_key", "k")
    monkeypatch.setattr(settings, "mock_external_apis", False)
    owner = (await db.execute(select(Site.user_id))).scalar_one()
    await _add_site(db, "site_same_owner", owner)
    await _add_site(db, "site_other_owner", uuid.uuid4())
    await db.commit()
    email = f"{uuid.uuid4().hex}@acme.example"

    for site_id in (SITE, SITE, "site_same_owner"):
        assert await Enricher(db)._enrich_pdl(email, visitor=_visitor(site_id))
    assert len(calls) == 1
    await Enricher(db)._enrich_pdl(email, visitor=_visitor("site_other_owner"))
    assert len(calls) == 2
    keys = [k async for k in get_redis().scan_iter(match="enrich:pdl:*")]
    assert not any(email in str(k) for k in keys)


# ─────────────────────────── job changes ───────────────────────────


@pytest.fixture
def recheck(monkeypatch):
    """The real run_recheck with open gates and a scripted Apollo answer."""

    async def fresh(db, visitor, email, full_name=None):
        return {"company_name": "Globex", "job_title": "CTO"}, "apollo"

    async def no(*a, **kw):
        return False

    async def private(ip):
        return {}

    monkeypatch.setattr(settings, "job_change_detection_enabled", True)
    monkeypatch.setattr(jcd, "_fetch_fresh_profile", fresh)
    monkeypatch.setattr(jcd, "is_datacenter_ip", no)
    monkeypatch.setattr(jcd, "check_ip_privacy", private)
    monkeypatch.setattr(jcd, "is_proxy_or_vpn", lambda p: False)
    monkeypatch.setattr(jcd, "is_email_suppressed", no)

    async def run(db):
        visitor = (
            await db.execute(select(Visitor).where(Visitor.visitor_id == VID))
        ).scalar_one()
        site = (await db.execute(select(Site).where(Site.site_id == SITE))).scalar_one()
        return await jcd.run_recheck(db, visitor, site)

    return run


async def test_job_change_is_shown_and_not_undone(db, recheck):
    await _record(db, "pdl", {"company_name": "Acme", "job_title": "Engineer"})
    assert await recheck(db) is not None
    await db.commit()
    assert (await _profile(db)).company_name == "Globex"
    assert await _sources(db, "company_name") == [
        ("pdl", "Acme", False),
        ("apollo", "Globex", True),
    ]
    # PDL still reports the employer this person has left.
    await _record(db, "pdl", {"company_name": "Acme, Inc.", "job_title": "Engineer"})
    profile = await _profile(db)
    assert (profile.company_name, profile.job_title) == ("Globex", "CTO")
    # A genuinely new employer still moves it.
    await _record(db, "pdl", {"company_name": "Initech"})
    assert (await _profile(db)).company_name == "Initech"


async def test_job_change_drops_facts_about_the_old_employer(db, recheck):
    await _record(db, "pdl", {"company_name": "Acme", "company_headcount": 40})
    assert await recheck(db) is not None
    evidence = await ev.load_evidence(db, SITE, VID)
    assert "company_headcount" not in evidence and "company_name" in evidence


async def test_job_change_does_not_replace_what_the_owner_typed(db, recheck):
    await _record(db, "manual", {"company_name": "Acme"})
    assert await recheck(db) is not None
    await db.commit()
    assert (await _profile(db)).company_name == "Acme"
    assert (await ev.latest_job_change(db, SITE, VID)).new_company == "Globex"
    # The page still differs from the provider, but this change was reported.
    assert await recheck(db) is None


async def test_job_change_after_erasure_writes_nothing(db, factory):
    await _record(db, "pdl", {"company_name": "Acme"})
    baseline = await _profile(db)
    visitor = (await db.execute(select(Visitor))).scalar_one()
    site = (await db.execute(select(Site))).scalar_one()
    await db.commit()
    await _erase(factory)
    assert (
        await jcd.record_job_change(
            db,
            site=site,
            visitor=visitor,
            baseline=baseline,
            fresh={"company_name": "Globex"},
            source="pdl",
            email=PERSON,
            confidence=0.8,
            signal=None,
        )
        is None
    )
    await db.rollback()
    assert (await db.execute(select(JobChangeEvent.id))).first() is None


# ─────────────────────────── web pages ───────────────────────────


async def _read_web(db, monkeypatch, pages: list[str]) -> bool:
    async def cached(key):
        return {
            "job_title": "Founder",
            "personal_website": "https://jane.example",
            "sources": pages,
            "fetched_at": WEEK_AGO.isoformat(),
        }

    monkeypatch.setattr(settings, "tinyfish_enrichment_enabled", True)
    monkeypatch.setattr(settings, "tinyfish_api_key", "k")
    monkeypatch.setattr(tinyfish_reader, "_cache_get", cached)
    visitor = (await db.execute(select(Visitor))).scalar_one()
    identified = (await db.execute(select(IdentifiedVisitor))).scalar_one()
    identified.full_name = "Jane Doe"
    ok = await tinyfish_reader.enrich_from_web(visitor, identified, await _profile(db), db)
    await db.commit()
    return ok


async def test_web_values_fill_gaps_and_name_a_single_page(db, monkeypatch):
    await _record(db, "pdl", {"job_title": "CEO", "company_name": "Acme"})
    assert await _read_web(db, monkeypatch, ["https://jane.example/about?utm=1"])
    entry = await ev.load_evidence(db, SITE, VID)
    assert entry["job_title"]["conflict"] is True
    assert await _sources(db, "job_title") == [("pdl", "CEO", True), ("tinyfish", "Founder", False)]
    web = entry["personal_website"]["sources"][0]
    assert (web["source"], web["displayed"], web["fetched_at"]) == ("tinyfish", True, WEEK_AGO)
    assert web["source_url"] == "https://jane.example/about"


async def test_several_pages_name_none(db, monkeypatch):
    await _record(db, "pdl", {"company_name": "Acme"})
    assert await _read_web(db, monkeypatch, ["https://a.example", "https://b.example"])
    evidence = await ev.load_evidence(db, SITE, VID)
    assert evidence["job_title"]["sources"][0]["source_url"] is None


async def test_web_page_about_the_previous_person_is_refused(db, monkeypatch):
    await _record(db, "pdl", {"company_name": "Acme"})
    real = ev.current_identity

    async def changed_meanwhile(*a, **kw):
        await real(*a, **kw)
        return OTHER, None

    monkeypatch.setattr(ev, "current_identity", changed_meanwhile)
    assert await _read_web(db, monkeypatch, ["https://a.example"]) is False
    assert (await _profile(db)).job_title is None


# ─────────────────────────── failure and sweeps ───────────────────────────


async def test_missing_table_keeps_enrichment_working(db, waterfall, write_failures):
    await db.execute(text("DROP TABLE enrichment_field_values"))
    await db.commit()
    waterfall.pdl = {"company_name": "Acme", "job_title": "CEO"}
    visitor, profile = await _enrich(db)
    assert (profile.company_name, profile.job_title) == ("Acme", "CEO")
    assert visitor.enrichment_status == "partial"
    assert set(write_failures[0]) == {"visitor_id", "error_type"}
    write_failures.clear()


async def test_without_a_key_nothing_is_stored(db, monkeypatch):
    monkeypatch.setattr(ev, "_get_fernet", lambda: None)
    out = await _record(db, "pdl", {"company_name": "Acme", "linkedin_url": LINKEDIN})
    assert out.status == "skipped"
    assert (await _profile(db)).company_name == "Acme"
    assert (await db.execute(select(EnrichmentFieldValue.id))).first() is None


async def test_proxy_sweep_removes_every_row_of_the_visitor(db):
    from apps.api.models.visitor_email import VisitorEmail
    from apps.api.services.proxy_ptr_sweep import _delete_proxy_visitors

    await _record(db, "pdl", {"company_name": "Acme"})
    db.add(VisitorEmail(site_id=SITE, visitor_id=VID, email=PERSON, source="form"))
    await db.execute(update(Visitor).values(ip_address="203.0.113.9"))
    await db.commit()
    models = (EnrichmentFieldValue, EnrichmentProfile, VisitorEmail, IdentifiedVisitor)
    for model in models:
        assert (await db.execute(select(model.id))).first(), model.__name__
    assert await _delete_proxy_visitors(db, ["203.0.113.9"]) == 1
    for model in models:
        assert (await db.execute(select(model.id))).first() is None, model.__name__
