"""An identity is an address and a name. When it changes, what was known about the
previous one is set aside: never shown as current, never destroyed."""

import asyncio
import random
import unicodedata
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select, text

from apps.api.config import settings
from apps.api.dependencies import get_current_user
from apps.api.main import app
from apps.api.models.draft import Draft, DraftStatus, DraftType
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.job_change_event import JobChangeEvent
from apps.api.models.previous_identity import PreviousIdentity
from apps.api.models.segment import Segment, SegmentMember
from apps.api.models.site import Site
from apps.api.models.team_member import TeamMember
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services import graph_erasure, identity_history
from apps.api.services import job_change_detector as jcd
from apps.api.services.enricher import Enricher
from apps.api.services.identity_resolver import IdentityResolver
from apps.api.services.pii_crypto import email_hash
from apps.api.services.redis_client import get_redis
from tests.integration.enrichment_world import (  # noqa: F401  fixtures
    BOB,
    JANE,
    JANE_AT_PDL,
    JANE_AT_TWITTER,
    PDL,
    SITE,
    TWITTER,
    VID,
    net,
    world,
)

pytestmark = pytest.mark.integration

PERSONAL = (
    "job_title",
    "company_name",
    "linkedin_url",
    "twitter_handle",
    "twitter_bio",
    "avatar_url",
    "phone",
    "city",
)

# Two people. Most of these pairs look like one to a rule that guesses from names.
TWO_PEOPLE = {
    "shared inbox": (("info@acme.example", "Jane Doe"), ("info@acme.example", "Bob Ray")),
    "same title": (("jane@acme.example", "Dr. Jane Doe"), ("paul@acme.example", "Dr. Paul Doe")),
    "mr": (("p@x.example", "Mr Paul Doe"), ("m@x.example", "Mr Mark Doe")),
    "jr": (("a@x.example", "John Smith Jr"), ("b@x.example", "John Brown Jr")),
    "phd": (("a@x.example", "Anna Lee PhD"), ("b@x.example", "Anna Kim PhD")),
    "vi middle": (("a@x.example", "Nguyễn Hoàng Anh"), ("b@x.example", "Nguyễn Minh Anh")),
    "vi middle, one address": (
        ("lienhe@x.example", "Nguyễn Hoàng Anh"),
        ("lienhe@x.example", "Nguyễn Minh Anh"),
    ),
    "vi tone": (("ht@x.example", "Trần Tú"), ("ht@x.example", "Trần Tư")),
    "es": (("a@x.example", "Maria Lopez Garcia"), ("b@x.example", "Maria Perez Garcia")),
    "hi": (("a@x.example", "प्रिया शर्मा"), ("b@x.example", "प्रवीण वर्मा")),
    "zh": (("info@x.example", "王伟"), ("info@x.example", "李娜")),
    "ja": (("a@x.example", "佐藤健"), ("b@x.example", "佐藤健")),
    "role inbox": (("customer.service@a.example", None), ("customer.service@b.example", None)),
    "team inbox": (("sales.team@a.example", None), ("sales.team@b.example", None)),
    "one name": (("jane@a.example", "Jane"), ("jane@b.example", "Jane")),
    "family": (("j.doe@a.example", "Jane Doe"), ("john.doe@a.example", None)),
}
# One person, but nothing can prove it.
ONE_PERSON = {
    "Robert": (("bob@a.example", "Bob Ray"), ("bob@a.example", "Robert Ray")),
    "zh": (("a@x.example", "王伟"), ("b@x.example", "王伟")),
    "ko": (("a@x.example", "김민수"), ("b@x.example", "김민수")),
    "vi": (("a@x.example", "Nguyễn Hoàng Anh"), ("b@x.example", "Nguyễn Hoàng Anh")),
    "order": (("a@x.example", "Jane Doe"), ("a@x.example", "Doe, Jane")),
    "typo": (("jnae@acme.example", "Jane Doe"), ("jane@acme.example", None)),
    "marriage": (("jane.doe@a.example", "Jane Doe"), ("jane.roe@a.example", "Jane Roe")),
    "one word": (("a@x.example", "Jane"), ("b@x.example", "Jane")),
    "doctor": (("a@x.example", "Jane Doe"), ("a@x.example", "Dr Jane Doe")),
}


@pytest.fixture(autouse=True, params=[False, True], ids=["off", "on"])
def _flags(request, monkeypatch, net):
    for name in (
        "provider_phone_enabled",
        "enrichment_extended_fields_enabled",
        "email_verification_enabled",
        "reach_out_reasons_enabled",
    ):
        monkeypatch.setattr(settings, name, request.param)
    monkeypatch.setattr(settings, "twitterapi_io_api_key", "k")

    async def valid(_email):
        return True, ""

    monkeypatch.setattr("apps.api.services.email_validator.validate_email", valid)


def current(page: dict) -> dict:
    return {f: page[f] for f in PERSONAL if page.get(f)}


async def match(world, email, name, provider="form_capture", vid=VID, **more):
    """A new answer from an identity provider."""
    async with world.sessions() as db:
        visitor, _ = await world.load(db, vid)
        await IdentityResolver(db)._save_identified(
            visitor, {"email": email, "full_name": name, **more}, provider
        )


async def become(world, path, identity):
    if path == "manual":
        await world.identify(email=identity[0], full_name=identity[1])
    else:
        await match(world, *identity)


async def keep(world, entry):
    return await world.client.post(
        f"/api/v1/visitors/{SITE}/{VID}/earlier-details/{entry['id']}/keep"
    )


async def rows(world, model):
    async with world.sessions() as db:
        return list((await db.scalars(select(model))).all())


# ── the rule ──


@pytest.mark.parametrize("path", ["manual", "resolver"])
@pytest.mark.parametrize("who", TWO_PEOPLE)
async def test_two_people_never_share_details(world, net, who, path):
    first, second = TWO_PEOPLE[who]
    net.answers.update({PDL: (200, JANE_AT_PDL), TWITTER: (200, JANE_AT_TWITTER)})
    await world.person(email=first[0], name=first[1])
    await world.enrich()
    before = await world.page()
    assert current(before)["twitter_bio"] == "bio of jane"

    await become(world, path, second)
    net.answers[PDL] = (404, {})
    await world.enrich()
    page = await world.page()
    shown = current(page)
    # A company guessed from the new address is the new identity's own answer.
    if page["company_name"]:
        sources = page["enrichment_evidence"]["company_name"]["sources"]
        assert [s["source"] for s in sources] == ["email_domain"]
        shown.pop("company_name")
    assert not shown
    assert set(page["enrichment_evidence"]) <= {"company_name"}
    assert page["full_name"] == second[1]

    (entry,) = page["earlier_details"]
    assert (entry["email"], entry["full_name"]) == first
    assert {"field": "job_title", "value": "CEO", "source": "pdl"}.items() <= next(
        f for f in entry["fields"] if f["field"] == "job_title"
    ).items()

    await become(world, path, first)
    after = await world.page()
    assert current(after) == current(before)
    assert after["enrichment_evidence"] == before["enrichment_evidence"]
    assert after["enrichment_status"] == before["enrichment_status"]


@pytest.mark.parametrize("path", ["manual", "resolver"])
@pytest.mark.parametrize("who", ONE_PERSON)
async def test_a_false_alarm_costs_a_click(world, net, who, path):
    first, second = ONE_PERSON[who]
    await world.person(email=first[0], name=first[1])
    await world.identify(
        email=first[0], full_name=first[1], job_title="Typed", company_name="Typed Co"
    )
    await become(world, path, second)
    page = await world.page()
    assert not current(page)
    (entry,) = page["earlier_details"]
    assert {f["value"] for f in entry["fields"]} == {"Typed", "Typed Co"}

    calls = len(net.calls)
    assert (await keep(world, entry)).status_code == 200
    page = await world.page()
    assert (page["job_title"], page["company_name"]) == ("Typed", "Typed Co")
    assert page["email"] == second[0]
    assert page["full_name"] == (second[1] or first[1])
    assert page["enrichment_status"] == "enriched"
    assert page["earlier_details"][0]["kept_at"]
    assert len(net.calls) == calls, "keeping costs nothing"


@pytest.mark.parametrize(
    "again",
    [
        (JANE.upper() + " ", "Jane Doe"),
        (JANE, "  jane   DOE "),
        (JANE, None),
        ("JANE@acme.example", "Ｊane Doe"),
    ],
)
async def test_another_spelling_is_no_change(world, net, again):
    net.answers.update({PDL: (200, JANE_AT_PDL), TWITTER: (200, JANE_AT_TWITTER)})
    await world.person()
    await world.enrich()
    await match(world, *again, city="Hanoi")
    before = current(await world.page())
    assert before["city"] == "Hanoi"
    await match(world, *again)
    page = await world.page()
    assert current(page) == before, "a match that says less takes nothing away"
    assert page["full_name"] and page["earlier_details"] == []


async def test_vietnamese_composed_two_ways_is_one_name(world):
    await world.person(email="a@x.example", name="Nguyễn Hoàng Anh")
    await world.identify(email="a@x.example", full_name="Nguyễn Hoàng Anh", job_title="GĐ")
    await match(world, "a@x.example", unicodedata.normalize("NFD", "Nguyễn Hoàng Anh"))
    page = await world.page()
    assert page["job_title"] == "GĐ" and page["earlier_details"] == []


async def test_learning_the_name_or_the_address_is_no_change(world, net):
    net.answers.update({PDL: (200, JANE_AT_PDL), TWITTER: (200, JANE_AT_TWITTER)})
    await world.person(email=JANE, name=None)
    await world.enrich()
    before = current(await world.page())
    await match(world, JANE, "Jane Doe")
    page = await world.page()
    assert current(page) == before and page["full_name"] == "Jane Doe"


@pytest.mark.parametrize("answer", ["miss", "outage", "refused", "hit"])
async def test_typed_before_evidence_and_nobody_changed(world, net, answer):
    await world.person(email="bob77@gmail.com", name="Bob Ray", provider="manual")
    await world.profile_from_before_evidence(
        job_title="Typed Title", company_name="Typed Co", twitter_bio="hi"
    )
    net.answers[PDL] = {
        "miss": (404, {}),
        "outage": (503, {}),
        "refused": (402, {}),
        "hit": (200, {"data": {"full_name": "Someone Else", "job_title": "Other"}}),
    }[answer]
    await world.enrich()
    await get_redis().flushdb()
    await world.enrich()
    page = await world.page()
    assert page["company_name"] == "Typed Co" and page["twitter_bio"] == "hi"
    if answer == "hit":
        values = [s["value"] for s in page["enrichment_evidence"]["job_title"]["sources"]]
        assert values == ["Other", "Typed Title"]
    else:
        assert page["job_title"] == "Typed Title"
    assert page["earlier_details"] == []


async def test_deep_dive_keeps_what_was_typed(world, net, monkeypatch):
    from apps.api.services import maigret_engine, social_resolver

    async def nothing(*_a, **_kw):
        return []

    async def scan(*_a, **_kw):
        return {"status": "complete", "accounts": [], "engines": [], "summary": {}}

    monkeypatch.setattr(social_resolver, "run_osint_scan", scan)
    monkeypatch.setattr(social_resolver, "resolve_via_rules", nothing)
    for name in dir(maigret_engine):
        if name.startswith(("resolve", "run", "search")):
            monkeypatch.setattr(maigret_engine, name, nothing)
    await world.person(email="bob77@gmail.com", name="Bob Ray", provider="manual")
    await world.profile_from_before_evidence(job_title="Typed Title", company_name="Typed Co")
    async with world.sessions() as db:
        visitor, identified = await world.load(db)
        profile = await db.scalar(select(EnrichmentProfile))
        result = await social_resolver.resolve_social(
            db, visitor=visitor, identified=identified, profile=profile, run_gemini=False
        )
    assert result["status"] == "complete"
    page = await world.page()
    assert (page["job_title"], page["company_name"]) == ("Typed Title", "Typed Co")


async def test_a_guess_sets_typed_values_aside(world):
    await world.person()
    await world.identify(email=JANE, full_name="Jane Doe", job_title="Typed", company_name="Co")
    await match(world, "bob@acme.example", "Bob Ray", "leadpipe", confidence_score=0.3)
    page = await world.page()
    assert page["full_name"] == "Bob Ray" and not current(page)
    await world.identify(email=JANE, full_name="Jane Doe")
    page = await world.page()
    assert (page["job_title"], page["company_name"]) == ("Typed", "Co")
    assert [e["full_name"] for e in page["earlier_details"]] == ["Bob Ray"]


# ── where a value is current ──


async def test_nothing_else_still_uses_the_previous_person(world, net):
    net.answers.update({PDL: (200, JANE_AT_PDL), TWITTER: (200, JANE_AT_TWITTER)})
    await world.person()
    await world.enrich()
    async with world.sessions() as db:
        owner = await db.scalar(select(Site.user_id))
        segment = Segment(site_id=SITE, name="Hot")
        db.add(segment)
        await db.flush()
        db.add(SegmentMember(segment_id=segment.id, visitor_id=VID, site_id=SITE))
        for status in (DraftStatus.pending, DraftStatus.sent):
            db.add(
                Draft(
                    user_id=owner,
                    type=DraftType.comment,
                    platform="linkedin",
                    ai_content="Hi Jane",
                    status=status,
                    auto_generated=True,
                    visitor_id=VID,
                    site_id=SITE,
                )
            )
        db.add(
            JobChangeEvent(
                site_id=SITE,
                visitor_id=VID,
                prior_company="Old",
                new_company="Acme",
                detected_at=datetime.now(timezone.utc),
            )
        )
        await db.execute(text("UPDATE visitors SET icp_fit = 0.9"))
        await db.commit()

    async def state():
        async with world.sessions() as db:
            return (
                await db.scalar(select(func.count()).select_from(SegmentMember)),
                await db.scalar(select(func.count()).select_from(JobChangeEvent)),
                sorted(s.value for s in await db.scalars(select(Draft.status))),
                await db.scalar(select(Visitor.icp_fit)),
                (await world.page())["auto_draft_count"],
            )

    before = await state()
    assert before == (1, 1, ["pending", "sent"], 0.9, 2)
    await world.identify(email=BOB, full_name="Bob Ray")
    assert await state() == (0, 0, ["rejected", "sent"], None, 1)
    async with world.sessions() as db:
        raw = (await db.execute(text("SELECT * FROM enrichment_profiles"))).mappings().one()
        assert not {k for k, v in raw.items() if v and k.endswith("_ciphertext")}
        assert not await db.scalar(text("SELECT count(*) FROM enrichment_field_values"))
        assert not await db.scalar(text("SELECT count(*) FROM email_verifications"))
        # What is set aside holds personal data, so it is encrypted.
        stored = str((await db.execute(text("SELECT * FROM previous_identities"))).all())
        assert "jane" not in stored.lower() and "Acme" not in stored
    await world.identify(email=JANE, full_name="Jane Doe")
    assert await state() == before


async def test_the_email_status_belongs_to_the_address(world, monkeypatch):
    monkeypatch.setattr(settings, "email_verification_enabled", True)
    await world.person()
    async with world.sessions() as db:
        await db.execute(
            text(
                "INSERT INTO email_verifications (id, site_id, visitor_id, email_bidx, status,"
                " provider, checked_at) SELECT gen_random_uuid(), site_id, visitor_id,"
                " email_bidx, 'invalid', 'basic', now() FROM identified_visitors"
            )
        )
        await db.commit()

    async def status():
        return (await world.page())["email_verification"]["status"]

    assert await status() == "invalid"
    await world.identify(email=JANE, full_name="Janet Roe")
    assert await status() == "invalid", "the address is the same"
    await world.identify(email=BOB, full_name="Bob Ray")
    assert await status() == "unchecked"
    await world.identify(email=JANE, full_name="Janet Roe")
    assert await status() == "invalid"


async def test_a_visitor_merged_into_the_changed_one_changes_too(world, net):
    net.answers.update({PDL: (200, JANE_AT_PDL), TWITTER: (200, JANE_AT_TWITTER)})
    await world.person("v0", BOB, "Bob Ray", identity_status="anonymous")
    await world.person()
    await match(world, JANE, "Jane Doe", vid="v0")
    async with world.sessions() as db:
        merged = await db.scalar(select(Visitor).where(Visitor.visitor_id == "v0"))
        jane = await db.scalar(select(IdentifiedVisitor))
        assert (merged.canonical_visitor_id, jane.visitor_id) == (VID, VID)
        await Enricher(db).enrich_tier1(merged, jane)
    assert (await world.page("v0"))["job_title"] == "CEO"

    await world.identify(email="amy@else.example", full_name="Amy Poe")
    page = await world.page("v0")
    assert not current(page) and not page["enrichment_evidence"]
    await world.identify(email=JANE, full_name="Jane Doe")
    assert (await world.page("v0"))["job_title"] == "CEO"


async def test_joining_another_visitor_leaves_no_second_address(world, net):
    net.answers.update({PDL: (200, JANE_AT_PDL), TWITTER: (200, JANE_AT_TWITTER)})
    await world.person()
    await world.enrich()
    await world.person("v-bob", BOB, "Bob Ray")
    await match(world, BOB, "Bob Ray")
    page = await world.page()
    assert not current(page) and not page.get("email")
    assert [e["email"] for e in page["earlier_details"]] == [JANE]
    await world.identify(email=JANE, full_name="Jane Doe")
    page = await world.page()
    assert current(page)["job_title"] == "CEO" and page["identity_status"] == "identified"
    async with world.sessions() as db:
        assert not await db.scalar(
            select(Visitor.canonical_visitor_id).where(Visitor.visitor_id == VID)
        )


async def test_an_answer_about_the_previous_name_is_dropped(world, net):
    """Same address, another name, while the lookup is still running."""
    net.answers.update({PDL: (200, JANE_AT_PDL), TWITTER: (200, JANE_AT_TWITTER)})
    await world.person(email="info@acme.example")

    async def becomes_bob():
        await world.identify(email="info@acme.example", full_name="Bob Ray")

    for host in (PDL, TWITTER):
        net.during = {host: becomes_bob}
        assert await world.enrich() is None
        assert not current(await world.page())
        net.during = {}
        await get_redis().flushdb()
        await world.identify(email="info@acme.example", full_name="Jane Doe")


async def test_a_new_employer_keeps_the_old_figures_in_history(world, net, monkeypatch):
    monkeypatch.setattr(settings, "enrichment_extended_fields_enabled", True)
    net.answers[PDL] = (200, JANE_AT_PDL)
    await world.person()
    await world.enrich()
    async with world.sessions() as db:
        visitor, _ = await world.load(db)
        await jcd.record_job_change(
            db,
            site=await db.scalar(select(Site)),
            visitor=visitor,
            baseline=await db.scalar(select(EnrichmentProfile)),
            fresh={"company_name": "Globex", "job_title": "VP"},
            source="pdl",
            email=JANE,
            confidence=0.9,
            signal="work_email",
        )
    page = await world.page()
    assert page["company_name"] == "Globex" and not page["company_facts"]
    (entry,) = page["earlier_details"]
    assert entry["reason"] == "job_change"
    assert [(f["field"], f["value"]) for f in entry["fields"]] == [("company_headcount", 12)]
    assert (await keep(world, entry)).status_code == 409


async def test_when_history_cannot_be_written_nothing_changes(world, net, monkeypatch):
    net.answers.update({PDL: (200, JANE_AT_PDL), TWITTER: (200, JANE_AT_TWITTER)})
    await world.person()
    await world.enrich()
    before = await world.page()

    def broken(*_a, **_kw):
        raise RuntimeError("no")

    with monkeypatch.context() as m:
        m.setattr(identity_history, "encrypt_pii", broken)
        with pytest.raises(RuntimeError):
            await world.identify(email=BOB, full_name="Bob Ray")
    assert await world.page() == before


# ── who may see and keep ──


async def test_members_see_and_keep_viewers_do_not(world, monkeypatch, capsys):
    monkeypatch.setattr(settings, "team_seats_enabled", True)
    await world.person()
    await world.identify(email=JANE, full_name="Jane Doe", job_title="Typed", company_name="Co")
    await world.identify(email=BOB, full_name="Bob Ray")
    async with world.sessions() as db:
        owner = await db.scalar(select(User))
        owner.plan = "max"
        people = {}
        for role in ("viewer", "member", None):
            user = User(email=f"{role}@team.example")
            db.add(user)
            await db.flush()
            people[role] = user
            if role:
                db.add(
                    TeamMember(
                        owner_user_id=owner.id,
                        member_user_id=user.id,
                        email=user.email,
                        role=role,
                        status="active",
                    )
                )
        await db.commit()

    def be(role):
        app.dependency_overrides[get_current_user] = lambda: people[role]

    be("member")
    (entry,) = (await world.page())["earlier_details"]
    be("viewer")
    page = await world.page()
    assert page["earlier_details"] is None and "Typed" not in str(page)
    assert (await keep(world, entry)).status_code in (403, 404)
    be(None)
    assert (await keep(world, entry)).status_code == 404
    be("member")
    assert (await keep(world, {"id": "00000000-0000-0000-0000-000000000000"})).status_code == 404
    assert not current(await world.page())
    capsys.readouterr()
    assert (await keep(world, entry)).status_code == 200
    logged = capsys.readouterr().out
    if "earlier_details_kept" in logged:
        assert "Typed" not in logged and "jane" not in logged.lower()
    assert (await world.page())["job_title"] == "Typed"


async def test_keeping_does_not_overrule_a_newer_answer(world, net):
    await world.person()
    await world.identify(email=JANE, full_name="Jane Doe", company_name="Typed Co")
    net.answers[PDL] = (200, {"data": {"full_name": "Jane", "job_title": "Old title"}})
    await world.enrich()
    await world.identify(email="jane@new.example", full_name="Jane Doe")
    net.answers[PDL] = (
        200,
        {"data": {"full_name": "Jane", "job_title": "New title", "job_company_name": "New Co"}},
    )
    await world.enrich()
    (entry,) = (await world.page())["earlier_details"]
    assert (await keep(world, entry)).status_code == 200
    page = await world.page()
    assert page["job_title"] == "New title"
    assert page["company_name"] == "Typed Co", "typed values still rank first"
    assert (await keep(world, entry)).status_code == 200, "twice is harmless"
    assert await world.page() | {"earlier_details": 0} == page | {"earlier_details": 0}
    # And going back still gives the old address its own values.
    await world.identify(email=JANE, full_name="Jane Doe")
    assert (await world.page())["job_title"] == "Old title"


# ── erasure and export ──


async def _jane_then_bob(world, net):
    net.answers.update({PDL: (200, JANE_AT_PDL), TWITTER: (200, JANE_AT_TWITTER)})
    await world.person()
    await world.enrich()
    await world.identify(email=BOB, full_name="Bob Ray")
    assert len(await rows(world, PreviousIdentity)) == 1


async def test_the_export_includes_earlier_details(world, net):
    await _jane_then_bob(world, net)
    resp = await world.client.get(f"/api/v1/visitors/{SITE}/{VID}/data/export")
    (entry,) = resp.json()["earlier_details"]
    assert entry["email"] == JANE
    held = {f["field"]: f["value"] for f in entry["fields"]}
    if settings.provider_phone_enabled:
        assert held["phone"] == "+12025550147"
    assert held["linkedin_url"] == "linkedin.com/in/jane"
    if settings.enrichment_extended_fields_enabled:
        assert held["company_headcount"] == 12


@pytest.mark.parametrize("how", ["erase", "delete_site"])
async def test_erasing_the_visitor_or_the_site(world, net, how):
    await _jane_then_bob(world, net)
    assert await world.cached()
    await getattr(world, how)()
    assert not await rows(world, PreviousIdentity)
    assert await world.left() == []
    assert await world.cached() == []


async def test_erasing_somebody_by_their_earlier_address(world, net):
    """Jane is another visitor too. Erasing her reaches what is kept under Bob."""
    await _jane_then_bob(world, net)
    await world.person("v-jane", JANE, "Jane Doe")
    await world.erase("v-jane")
    await graph_erasure.run_graph_erasure_sweep()
    assert not await rows(world, PreviousIdentity)
    assert (await world.page())["email"] == BOB


async def test_erasing_the_visitor_also_covers_the_earlier_address(world, net):
    await _jane_then_bob(world, net)
    await world.erase()
    async with world.sessions() as db:
        asked = await db.scalar(text("SELECT email_bidx_list FROM erasure_requests"))
    assert {email_hash(JANE), email_hash(BOB)} <= set(asked)


@pytest.mark.parametrize("how", ["erase", "delete_site"])
@pytest.mark.parametrize("when", ["during", "after"])
async def test_the_cached_github_profile_goes_too(world, net, monkeypatch, how, when):
    monkeypatch.setattr(settings, "enable_github_reader", True)

    def github(request):
        if "repos" in request.url.path or "social" in request.url.path:
            return 200, []
        return 200, {"login": "janedoe", "bio": "bio of jane", "name": "Jane Doe"}

    net.answers.update(
        {
            PDL: (200, {"data": {**JANE_AT_PDL["data"], "github_url": "github.com/janedoe"}}),
            TWITTER: (200, JANE_AT_TWITTER),
            "api.github.com": github,
        }
    )
    await world.person(intent_score=100)
    if when == "during":
        net.during["api.github.com"] = getattr(world, how)
    await world.enrich()
    if when == "after":
        assert [k for k in await get_redis().keys("github:profile:*")]
        await world.identify(email=BOB, full_name="Bob Ray")
        await getattr(world, how)()
    assert not await get_redis().keys("github:profile:*")


async def test_a_keep_an_enrichment_and_a_change_at_once(world, net):
    """Whatever order they land in, the page is about one identity."""
    net.answers.update({PDL: (200, JANE_AT_PDL), TWITTER: (200, JANE_AT_TWITTER)})
    await world.person()
    await world.enrich()
    await world.identify(email=BOB, full_name="Bob Ray")
    net.answers[PDL] = (200, {"data": {"full_name": "Bob Ray", "job_title": "Bob's job"}})
    (entry,) = (await world.page())["earlier_details"]
    await asyncio.gather(
        world.enrich(),
        world.identify(email="amy@else.example", full_name="Amy Poe"),
        keep(world, entry),
        world.enrich(),
    )
    page = await world.page()
    assert page["email"] == "amy@else.example"
    assert "Bob" not in str({k: v for k, v in page.items() if k != "earlier_details"})
    await world.identify(email=JANE, full_name="Jane Doe")
    assert (await world.page())["job_title"] == "CEO"


# ── both guarantees, over anything that may happen ──

IDENTITIES = [
    (JANE, "Jane Doe"),
    (JANE, "Janet Doe"),
    ("info@acme.example", "Nguyễn Hoàng Anh"),
    ("info@acme.example", "Nguyễn Minh Anh"),
    ("info@acme.example", "王伟"),
    ("bob77@gmail.com", "Bob Ray"),
]


@pytest.mark.parametrize("seed", range(12))
async def test_any_sequence_keeps_both_guarantees(world, net, seed):
    """Every value names the identity it was recorded for, so a page that shows
    another identity's value is caught, and so is a value that is nowhere."""
    rng = random.Random(seed)
    mark = {identity: f"P{i}" for i, identity in enumerate(IDENTITIES)}
    now = rng.choice(IDENTITIES)
    recorded: dict[tuple, dict[str, str]] = {identity: {} for identity in IDENTITIES}
    await world.person(email=now[0], name=now[1])
    if rng.random() < 0.5:
        await world.profile_from_before_evidence(
            job_title=f"{mark[now]} typed long ago", linkedin_summary=f"{mark[now]} summary"
        )
        recorded[now].update(old=f"{mark[now]} typed long ago", s=f"{mark[now]} summary")

    for step in range(14):
        await get_redis().flushdb()
        act = rng.choice(("identify", "match", "type", "hit", "miss", "outage", "revert"))
        if act in ("identify", "match", "revert"):
            now = rng.choice(IDENTITIES)
            await become(world, "resolver" if act == "match" else "manual", now)
        elif act == "type":
            value = f"{mark[now]} typed {step}"
            await world.identify(email=now[0], full_name=now[1], job_title=value)
            recorded[now]["typed"] = value  # typing again is an edit, not a loss
        elif act == "hit":
            value = f"{mark[now]} company {step}"
            net.answers[PDL] = (
                200,
                {"data": {"full_name": "X", "job_company_name": value, "headline": value}},
            )
            await world.enrich()
            recorded[now]["pdl"] = value
        else:
            net.answers[PDL] = (404, {}) if act == "miss" else (503, {})
            await world.enrich()

        page = await world.page()
        assert (page["email"], page["full_name"]) == now
        page.pop("earlier_details")
        for other, name in mark.items():
            if other != now:
                assert name not in str(page), (seed, step, act)
        async with world.sessions() as db:
            summary = await db.scalar(select(EnrichmentProfile.linkedin_summary)) or ""
        # The page lists the best value per field; the export lists every source.
        export = await world.client.get(f"/api/v1/visitors/{SITE}/{VID}/data/export")
        history = export.json()["earlier_details"]
        shown = str(page) + summary
        assert all(value in shown for value in recorded[now].values()), (seed, step, act)
        for other, values in recorded.items():
            if other != now:
                assert all(value in str(history) for value in values.values()), (seed, step, act)
