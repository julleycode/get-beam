"""When a visitor turns out to be somebody else, nothing about the first person stays."""

import pytest
from sqlalchemy import select, text

from apps.api.config import settings
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services.identity_resolver import IdentityResolver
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
    web,
    world,
)

pytestmark = pytest.mark.integration

BEFORE_EVIDENCE = {
    "job_title": "CEO of Acme",
    "company_name": "Acme",
    "linkedin_url": "https://linkedin.com/in/jane-doe-7",
    "linkedin_summary": "Jane has run Acme for years",
    "twitter_handle": "jane",
    "twitter_bio": "bio of jane",
    "avatar_url": "https://img.example/jane.png",
    "social_context": {"osint_scan": {"accounts": ["jane"]}},
}


def _assert_no_jane(page: dict) -> None:
    about = {k: v for k, v in page.items() if k not in ("pages_visited", "company_domain")}
    assert "jane" not in str(about).lower()
    assert "Acme" not in str(about)


@pytest.fixture(autouse=True)
def _valid_addresses(monkeypatch):
    async def valid(_email):
        return True, ""

    monkeypatch.setattr("apps.api.services.email_validator.validate_email", valid)


async def test_manual_identify_with_an_address_alone(world, net):
    net.answers[PDL] = (200, JANE_AT_PDL)
    await world.person()
    await world.enrich()
    assert (await world.page())["enrichment_evidence"]["phone"]["sources"]

    await world.identify(email=BOB)
    page = await world.page()
    assert page["email"] == BOB and not page["full_name"]
    assert not page["enrichment_evidence"]
    _assert_no_jane(page)


async def test_manual_identify_on_a_profile_from_before_evidence(world, net):
    await world.person()
    await world.profile_from_before_evidence(**BEFORE_EVIDENCE)
    await world.identify(email=BOB, full_name="Bob Ray")
    _assert_no_jane(await world.page())

    net.answers[PDL] = (200, {"data": {"full_name": "Bob Ray", "job_title": "Engineer"}})
    await world.enrich()
    page = await world.page()
    assert page["job_title"] == "Engineer"
    assert [s["source"] for s in page["enrichment_evidence"]["job_title"]["sources"]] == ["pdl"]
    _assert_no_jane(page)


async def test_a_new_match_after_a_rejected_one(world, net):
    net.answers[PDL] = (200, JANE_AT_PDL)
    await world.person(provider="leadpipe", identity_status="candidate")
    await world.enrich()
    resp = await world.client.post(f"/api/v1/visitors/{SITE}/{VID}/reject-candidate")
    assert resp.status_code == 200
    async with world.sessions() as db:
        visitor, _ = await world.load(db)
        saved = await IdentityResolver(db)._save_identified(
            visitor, {"email": "bob@gmail.com", "full_name": "Bob Ray"}, "form_capture"
        )
        assert saved.email == "bob@gmail.com"
        assert visitor.identity_status == "identified"

    net.answers[PDL] = (404, {})
    await world.enrich()
    _assert_no_jane(await world.page())


async def test_joining_another_visitor(world, net):
    net.answers[PDL] = (200, JANE_AT_PDL)
    await world.person()
    await world.enrich()
    await world.person("v-bob", BOB, "Bob Ray")
    async with world.sessions() as db:
        visitor, _ = await world.load(db)
        await IdentityResolver(db)._save_identified(
            visitor, {"email": BOB, "full_name": "Bob Ray"}, "form_capture"
        )
        assert visitor.canonical_visitor_id == "v-bob"
    page = await world.page()
    assert not page["enrichment_evidence"] and not page["job_title"]
    assert not page["linkedin_url"]


@pytest.mark.parametrize("answer", [(404, {}), (503, {})])
async def test_an_identity_that_changed_before_this_rule(world, net, answer):
    """Evidence says whose it is, so an unknown new person is enough, and so is an
    outage."""
    net.answers[PDL] = (200, JANE_AT_PDL)
    await world.person()
    await world.enrich()
    async with world.sessions() as db:
        _, identified = await world.load(db)
        identified.email, identified.full_name = "bob@gmail.com", "Bob Ray"
        await db.commit()
    net.answers[PDL] = answer
    await world.enrich()
    _assert_no_jane(await world.page())


async def test_a_profile_from_before_evidence_that_fits_nobody_is_cleared(world, net):
    await world.person(email="bob@gmail.com", name="Bob Ray")
    await world.profile_from_before_evidence(**BEFORE_EVIDENCE)
    net.answers[PDL] = (503, {})
    await world.enrich()
    assert (await world.page())["job_title"] == "CEO of Acme", "nobody has answered yet"

    net.answers[PDL] = (404, {})
    await world.enrich()
    _assert_no_jane(await world.page())


@pytest.mark.parametrize(
    ("email", "name"),
    [(JANE, None), ("jdoe77@gmail.com", "Jane Doe"), ("jane.doe@gmail.com", None)],
    ids=["employer", "name", "address"],
)
async def test_a_profile_from_before_evidence_that_fits_is_kept(world, net, email, name):
    await world.person(email=email, name=name)
    await world.profile_from_before_evidence(**BEFORE_EVIDENCE)
    await world.enrich()
    page = await world.page()
    assert page["job_title"] == "CEO of Acme"
    assert page["twitter_bio"] == "bio of jane"


async def test_another_person_with_the_same_first_name_is_somebody_else(world, net):
    await world.person(email="jane.roe@gmail.com", name="Jane Roe")
    await world.profile_from_before_evidence(**BEFORE_EVIDENCE)
    await world.enrich()
    assert not (await world.page())["job_title"]


@pytest.mark.parametrize(
    "change", [{"email": "jane.doe@gmail.com"}, {"email": "j@gmail.com", "full_name": "Jane Doe"}]
)
async def test_a_new_address_of_the_same_person_loses_nothing(world, net, change):
    net.answers[PDL] = (200, JANE_AT_PDL)
    await world.person()
    await world.enrich()
    before = await world.page()
    await world.identify(**change)
    net.answers[PDL] = (404, {})
    await world.enrich()
    after = await world.page()
    assert after["email"] == change["email"]
    for field in ("full_name", "job_title", "company_name", "linkedin_url", "enrichment_evidence"):
        assert after[field] == before[field], field


async def test_an_answer_that_arrives_after_the_change(world, net, monkeypatch):
    monkeypatch.setattr(settings, "twitterapi_io_api_key", "k")
    net.answers[PDL] = (200, JANE_AT_PDL)
    net.answers[TWITTER] = (200, JANE_AT_TWITTER)
    await world.person()

    async def becomes_bob():
        await world.identify(email=BOB, full_name="Bob Ray")

    net.during[TWITTER] = becomes_bob
    assert await world.enrich() is None
    page = await world.page()
    assert page["full_name"] == "Bob Ray"
    _assert_no_jane(page)


async def test_web_research_that_ends_after_the_change(world, net, web):
    await world.person()
    await world.profile_from_before_evidence(**BEFORE_EVIDENCE)

    async def becomes_bob():
        await world.identify(email=BOB, full_name="Bob Ray")

    web.during = becomes_bob
    resp = await world.client.post(f"/api/v1/visitors/{SITE}/{VID}/web-research")
    assert resp.json() == {"status": "no_results"}
    _assert_no_jane(await world.page())


async def test_nothing_is_left_encrypted_either(world, net):
    net.answers[PDL] = (200, JANE_AT_PDL)
    await world.person()
    await world.enrich()
    await world.identify(email=BOB)
    async with world.sessions() as db:
        row = (
            await db.execute(
                text("SELECT * FROM enrichment_profiles WHERE visitor_id = :v"), {"v": VID}
            )
        ).mappings().one()
        assert {k: v for k, v in row.items() if k.endswith("_ciphertext") and v} == {}
        visitor = (await db.execute(select(Visitor))).scalar_one()
        assert visitor.enrichment_status == "pending"
        identified = (await db.execute(select(IdentifiedVisitor))).scalar_one()
        assert identified.email == BOB
