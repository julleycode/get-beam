"""The visitor page's data: proof for each value, on real Postgres and HTTP.

Flags are set per test, so the suite means the same whatever the environment says.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import event, select, text

from apps.api.config import settings
from apps.api.models.api_usage import ApiUsageLog
from apps.api.models.email_verification import EmailVerification
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.routers import visitors as route
from apps.api.services import enrichment_evidence as ev
from apps.api.services.pii_crypto import email_hash
from tests.integration.test_team_site_access import (  # noqa: F401  fixtures
    _auth,
    _team_seats_on,
    shared,
)

pytestmark = pytest.mark.integration

VID = "v-proof"
PERSON = "jane@acme.example"
PHONE = "+12025550147"
WEEK_AGO = datetime.now(timezone.utc) - timedelta(days=7)
NEW_KEYS = ("enrichment_evidence", "company_facts", "email_verification", "reach_out_reasons")
FLAGS = (
    "enrichment_extended_fields_enabled",
    "provider_phone_enabled",
    "email_verification_enabled",
    "reach_out_reasons_enabled",
)


@pytest.fixture
def flags(monkeypatch):
    def set_all(value: bool) -> None:
        for name in FLAGS:
            monkeypatch.setattr(settings, name, value)

    set_all(True)
    return set_all


async def _add_visitor(db, site_id, vid=VID, email=PERSON, **profile):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add_all(
        [
            Visitor(
                site_id=site_id,
                visitor_id=vid,
                first_seen=now,
                last_seen=now,
                total_pageviews=3,
                identity_status="identified",
                pages_visited=["https://s.example/pricing"],
            ),
            IdentifiedVisitor(
                site_id=site_id,
                visitor_id=vid,
                email=email,
                resolution_provider="form_capture",
            ),
            EnrichmentProfile(site_id=site_id, visitor_id=vid, **profile),
        ]
    )
    await db.commit()


async def _say(db, site_id, source, values, vid=VID, email=PERSON):
    out = await ev.record(
        db,
        site_id=site_id,
        visitor_id=vid,
        source=source,
        values=values,
        subject_email=email,
        fetched_at=WEEK_AGO,
    )
    assert out.status == "recorded"
    profile = await db.scalar(
        select(EnrichmentProfile).where(
            EnrichmentProfile.site_id == site_id, EnrichmentProfile.visitor_id == vid
        )
    )
    for field, value in out.updates.items():
        setattr(profile, field, value)
    await db.commit()


@pytest_asyncio.fixture
async def site(shared, test_db, flags):  # noqa: F811
    """Two providers that disagree on the title, one old value nobody recorded."""
    site_id = shared["site_id"]
    await _add_visitor(test_db, site_id, industry="Software")
    await _say(test_db, site_id, "apollo", {"job_title": "Advisor", "company_headcount": 45})
    await _say(
        test_db,
        site_id,
        "pdl",
        {
            "job_title": "CEO",
            "company_name": "Acme",
            "linkedin_headline": "Building things",
            "company_headcount": 40,
            "company_technologies": ["Postgres"],
            "phone": PHONE,
        },
    )
    return site_id


async def _get(client, shared, path=VID, who="owner_token"):  # noqa: F811
    return await client.get(
        f"/api/v1/visitors/{shared['site_id']}/{path}", headers=_auth(shared[who])
    )


async def _body(client, shared, **kw):  # noqa: F811
    resp = await _get(client, shared, **kw)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_detail_shows_both_values_of_a_conflict(test_client, shared, site):  # noqa: F811
    body = await _body(test_client, shared)
    title = body["enrichment_evidence"]["job_title"]
    assert body["job_title"] == "CEO"
    assert title["status"] == "recorded" and title["conflict"] is True
    assert [(s["source"], s["value"], s["displayed"]) for s in title["sources"]] == [
        ("pdl", "CEO", True),
        ("apollo", "Advisor", False),
    ]
    assert datetime.fromisoformat(title["sources"][0]["fetched_at"]) == WEEK_AGO
    assert title["sources"][0]["confidence"] is None
    assert body["enrichment_evidence"]["company_name"]["conflict"] is False


async def test_detail_marks_legacy_value_not_recorded(test_client, shared, site):  # noqa: F811
    body = await _body(test_client, shared)
    assert body["industry"] == "Software"
    assert body["enrichment_evidence"]["industry"] == {
        "status": "not_recorded",
        "conflict": False,
        "sources": [],
    }
    # Nobody supplied it, so it is not mentioned at all.
    assert "github_url" not in body["enrichment_evidence"]


async def test_company_facts_and_phone(test_client, shared, site):  # noqa: F811
    body = await _body(test_client, shared)
    assert body["company_facts"] == {
        "headcount": 40,
        "revenue_range": None,
        "funding_total_usd": None,
        "funding_stage": None,
        "last_funding_date": None,
        "technologies": ["Postgres"],
    }
    assert body["enrichment_evidence"]["company_headcount"]["conflict"] is True
    assert body["enrichment_evidence"]["phone"]["sources"][0]["value"] == PHONE
    # The older field means "a number this person gave", never a provider's.
    assert body["phone"] is None


async def test_reasons_carry_their_evidence(test_client, shared, site):  # noqa: F811
    [pages, fact] = (await _body(test_client, shared))["reach_out_reasons"]
    assert (pages["code"], fact["code"]) == ("commercial_pages", "company_fact")
    assert pages["evidence"][0] == {
        "kind": "page",
        "value": "https://s.example/pricing",
        "source": "site_visits",
        "observed_at": None,
    }


async def test_email_status_belongs_to_the_current_address(
    test_client, test_db, shared, site  # noqa: F811
):
    unchecked = {"status": "unchecked", "reason": None, "provider": None, "checked_at": None}
    assert (await _body(test_client, shared))["email_verification"] == unchecked

    row = EmailVerification(
        site_id=site,
        visitor_id=VID,
        email_bidx=email_hash(PERSON),
        status="invalid",
        reason="no_mx_record",
        provider="basic",
        checked_at=WEEK_AGO,
    )
    test_db.add(row)
    await test_db.commit()
    got = (await _body(test_client, shared))["email_verification"]
    assert (got["status"], got["reason"], got["provider"]) == ("invalid", "no_mx_record", "basic")
    assert datetime.fromisoformat(got["checked_at"]) == WEEK_AGO

    row.email_bidx = email_hash("earlier@acme.example")
    await test_db.commit()
    assert (await _body(test_client, shared))["email_verification"] == unchecked


async def test_flags_off_hides_everything_that_has_a_flag(
    test_client, shared, site, flags  # noqa: F811
):
    flags(False)
    body = await _body(test_client, shared)
    assert body["email_verification"] is None
    assert body["reach_out_reasons"] is None
    assert body["company_facts"] is None
    # Rows exist for all of these; only the flags keep them back.
    assert set(body["enrichment_evidence"]) == {"job_title", "company_name", "industry"}
    assert PHONE not in str(body)


async def test_an_anonymous_visitor_has_nothing_to_prove(
    test_client, test_db, shared, flags  # noqa: F811
):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    test_db.add(
        Visitor(
            site_id=shared["site_id"],
            visitor_id=VID,
            first_seen=now,
            last_seen=now,
            total_pageviews=1,
        )
    )
    await test_db.commit()
    body = await _body(test_client, shared)
    assert [body[k] for k in NEW_KEYS] == [{}, None, None, []]


@pytest.mark.parametrize(
    "broken,lost",
    [
        ("load_evidence", {"enrichment_evidence", "company_facts"}),
        ("get_statuses", {"email_verification"}),
    ],
)
async def test_a_failed_read_does_not_break_the_page(
    test_client, monkeypatch, shared, site, broken, lost  # noqa: F811
):
    async def fail(db, *args, **kwargs):
        # A real database error, which aborts the transaction it happens in.
        await db.execute(text("select * from no_such_table"))

    monkeypatch.setattr(route, broken, fail)
    body = await _body(test_client, shared)
    assert body["job_title"] == "CEO"
    assert {k for k in NEW_KEYS if body[k] is None} == lost


async def test_team_viewers_see_it_and_strangers_do_not(test_client, shared, site):  # noqa: F811
    body = await _body(test_client, shared, who="viewer_token")
    assert body["enrichment_evidence"]["phone"]["sources"][0]["value"] == PHONE
    assert (await _get(test_client, shared, who="stranger_token")).status_code == 404


async def test_a_viewer_cannot_spend_and_opening_the_page_costs_nothing(
    test_client, test_db, monkeypatch, shared, site  # noqa: F811
):
    monkeypatch.setattr(settings, "enable_osint_scan", True)

    async def spent() -> int:
        await test_db.rollback()
        return len((await test_db.scalars(select(ApiUsageLog.id))).all())

    before = await spent()
    await _body(test_client, shared, who="viewer_token")
    spends = ("enrich", "web-research", "resolve", "resolve-social", "osint-scan")
    for action in (*spends, "confirm-candidate"):
        resp = await test_client.post(
            f"/api/v1/visitors/{site}/{VID}/{action}", headers=_auth(shared["viewer_token"])
        )
        assert resp.status_code == 404, action
    assert await spent() == before


async def test_the_list_carries_none_of_it_at_any_length(
    test_client, test_db, test_engine, shared, site  # noqa: F811
):
    queries: list[str] = []

    def count(conn, cursor, statement, *args):
        queries.append(statement)

    async def listed() -> tuple[int, int]:
        queries.clear()
        resp = await _get(test_client, shared, path="")
        if resp.status_code == 307:
            resp = await test_client.get(
                f"/api/v1/visitors/{site}", headers=_auth(shared["owner_token"])
            )
        assert resp.status_code == 200, resp.text
        rows = resp.json()["visitors"]
        assert not any(key in row for key in NEW_KEYS for row in rows)
        return len(rows), len(queries)

    event.listen(test_engine.sync_engine, "before_cursor_execute", count)
    try:
        assert (await listed())[0] == 1
        one = (await listed())[1]
        for i in range(5):
            email = f"p{i}@acme.example"
            await _add_visitor(test_db, site, f"v-{i}", email)
            await _say(test_db, site, "pdl", {"job_title": "CEO"}, vid=f"v-{i}", email=email)
        rows, many = await listed()
    finally:
        event.remove(test_engine.sync_engine, "before_cursor_execute", count)
    assert rows == 6
    assert one > 0 and many == one
    assert not any("enrichment_field_values" in q or "email_verifications" in q for q in queries)
