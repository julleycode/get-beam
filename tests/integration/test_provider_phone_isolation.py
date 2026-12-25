"""A provider phone number can be read on the visitor page's data and nowhere else.

Each test first proves the number is stored and readable. Without that, every "not
found" below would also pass on an empty database.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from structlog.testing import capture_logs

from apps.api.agents import campaign_planner
from apps.api.agents.segmenter import build_visitor_profiles
from apps.api.config import settings
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.segment import Segment, SegmentMember
from apps.api.models.site import Site
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services import enricher as enricher_mod
from apps.api.services import enrichment_evidence as ev
from apps.api.services.ads_push import build_hashed_contacts
from apps.api.services.crm.contact_mapper import rows_to_contacts
from apps.api.services.csv_exporter import (
    _get_segment_visitors,
    _sha256,
    export_google_csv,
    export_linkedin_csv,
    export_meta_csv,
)
from apps.api.services.daily_digest import DailyStats, _visitor_details, build_daily_email
from apps.api.services.enricher import Enricher
from apps.api.services.log_redaction import redact
from apps.api.services.redis_client import get_redis

pytestmark = pytest.mark.integration

SITE, VID = "site_phone", "v-phone"
PHONE = "+12025550147"
DIGITS = PHONE.lstrip("+")


def _hidden(where: str, content) -> None:
    content = str(content)
    assert content, f"{where} was empty, which proves nothing"
    for form in (DIGITS, _sha256(PHONE), _sha256(DIGITS)):
        assert form not in content, f"the phone number reached {where}"


@pytest.fixture
def requests(monkeypatch):
    """PDL answers with a phone number. Returns every request that was sent."""
    sent: list[httpx.Request] = []

    def handler(request):
        sent.append(request)
        if request.url.host == "api.peopledatalabs.com":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "full_name": "Jane Doe",
                        "job_title": "CEO",
                        "job_company_name": "Acme",
                        "mobile_phone": PHONE,
                        "phone_numbers": [PHONE],
                    },
                    "likelihood": 9,
                },
            )
        return httpx.Response(404, json={})

    client = httpx.AsyncClient

    monkeypatch.setattr(
        enricher_mod.httpx,
        "AsyncClient",
        lambda **kw: (
            client(**kw)
            if "transport" in kw
            else client(transport=httpx.MockTransport(handler), **kw)
        ),
    )
    for name, value in {
        "people_data_labs_api_key": "k",
        "apollo_api_key": "k",
        "apollo_enabled": True,
        "mock_external_apis": False,
        "tinyfish_enrichment_enabled": False,
        "provider_phone_enabled": True,
        "enrichment_extended_fields_enabled": True,
    }.items():
        monkeypatch.setattr(settings, name, value)
    return sent


@pytest_asyncio.fixture
async def db(test_engine):
    factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        s.add(Site(site_id=SITE, user_id=uuid.uuid4(), name="S", url="https://s.example"))
        await s.flush()
        s.add(
            Visitor(
                site_id=SITE,
                visitor_id=VID,
                first_seen=now,
                last_seen=now,
                total_pageviews=3,
                identity_status="identified",
            )
        )
        s.add(
            IdentifiedVisitor(
                site_id=SITE,
                visitor_id=VID,
                # A new address each time: Redis keeps answers between tests.
                email=f"{uuid.uuid4().hex}@acme.example",
                full_name="Jane Doe",
                resolution_provider="manual",
                resolved_at=now,
            )
        )
        segment = Segment(site_id=SITE, name="Seg")
        s.add(segment)
        await s.flush()
        s.add(SegmentMember(segment_id=segment.id, site_id=SITE, visitor_id=VID))
        await s.commit()
        s.info["segment"] = segment
        yield s
        await s.rollback()


async def _enrich(db) -> EnrichmentProfile:
    visitor = (await db.execute(select(Visitor))).scalar_one()
    identified = (await db.execute(select(IdentifiedVisitor))).scalar_one()
    return await Enricher(db).enrich_tier1(visitor, identified)


async def _stored_phone(db) -> str | None:
    entry = (await ev.load_evidence(db, SITE, VID)).get("phone")
    return entry["sources"][0]["value"] if entry else None


async def test_stored_phone_reaches_no_outlet(db, requests, monkeypatch):
    with capture_logs() as logs:
        await _enrich(db)
        assert await _stored_phone(db) == PHONE

        # At rest: only as ciphertext, and never in the column every outlet reads.
        rows = (
            await db.execute(text("SELECT row_to_json(e)::text FROM enrichment_field_values e"))
        ).scalars().all()
        assert any('"field":"phone"' in row for row in rows)
        _hidden("the evidence table", rows)
        for table in ("identified_visitors", "enrichment_profiles", "beam_identity_graph"):
            found = await db.execute(text(f"SELECT row_to_json(t)::text FROM {table} t"))
            content = found.scalars().all()
            if table != "beam_identity_graph":
                assert content
            assert DIGITS not in str(content), table
        assert (await db.execute(select(IdentifiedVisitor.phone))).scalar_one() is None

        segment = db.info["segment"]
        for export in (export_meta_csv, export_google_csv, export_linkedin_csv):
            content = await export(db, str(segment.id))
            assert len(content.splitlines()) == 2, export.__name__
            _hidden(export.__name__, content)

        outgoing = await _get_segment_visitors(db, str(segment.id))
        contacts = rows_to_contacts(outgoing)
        assert contacts[0].email and contacts[0].phone == ""
        _hidden("CRM contacts", contacts)
        ads = build_hashed_contacts(outgoing)
        assert ads[0].phone_sha256 == ""
        _hidden("ads contacts", ads)

        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)
        details, total = await _visitor_details(db, SITE, cutoff, 10)
        assert total == 1
        _, digest = build_daily_email("S", DailyStats(1, 1, 1, 1), visitors=details, total_visitor_rows=1)
        assert "Jane Doe" in digest
        _hidden("the daily digest", digest)

        visitors = [(await db.execute(select(Visitor))).scalar_one()]
        profiles = await build_visitor_profiles(db, SITE, visitors)
        assert profiles[0]["company_name"] == "Acme"
        _hidden("the segment prompt input", profiles)

        prompts = []

        async def planner(prompt, **kw):
            prompts.append(prompt)
            raise RuntimeError("only the prompt matters here")

        monkeypatch.setattr(settings, "gemini_api_key", "k")
        monkeypatch.setattr(campaign_planner, "gemini_generate_json", planner)
        with pytest.raises(RuntimeError, match="only the prompt"):
            await campaign_planner.plan_campaign(db, segment, profiles)
        assert "Acme" in prompts[0]
        _hidden("the draft prompt", prompts)

        # What the visitor page will carry, as the request log would keep it.
        page = {"enrichment_evidence": await ev.load_evidence(db, SITE, VID)}
        assert PHONE in str(page)
        _hidden("the request log", redact(json.loads(json.dumps(page, default=str))))

        keys = [k async for k in get_redis().scan_iter(match="*")]
        cached = [await get_redis().get(k) for k in keys if "enrich:" in str(k)]
        assert "_phones_enc" in str(cached)
        _hidden("Redis", (keys, cached))
    assert logs
    _hidden("the logs", logs)


async def test_demo_answer_and_cache_have_no_phone(test_client, requests, monkeypatch):
    email = f"{uuid.uuid4().hex}@acme.example"
    resp = await test_client.post("/demo/identify-by-email", json={"email": email})
    if resp.status_code == 404:
        resp = await test_client.post("/api/v1/demo/identify-by-email", json={"email": email})
    assert resp.status_code == 200 and resp.json()["matched"] is True, resp.text
    _hidden("the public demo", resp.text)
    cached = [
        await get_redis().get(k) async for k in get_redis().scan_iter(match="enrich:pdl:demo:*")
    ]
    assert cached and "_phones_enc" not in str(cached)
    _hidden("the demo cache", cached)


async def test_no_request_asks_for_a_phone_reveal(db, requests, monkeypatch):
    await _enrich(db)
    await Enricher(db)._enrich_apollo(
        "x@acme.example", visitor=(await db.execute(select(Visitor))).scalar_one()
    )
    assert {r.url.host for r in requests} == {"api.peopledatalabs.com", "api.apollo.io"}
    for request in requests:
        assert "reveal" not in f"{request.url} {request.content!r}"


async def test_flag_off_stores_nothing_and_ignores_a_cached_number(db, requests, monkeypatch):
    # Cached while the flag was on.
    visitor = (await db.execute(select(Visitor))).scalar_one()
    known = (await db.execute(select(IdentifiedVisitor))).scalar_one()
    cached = await Enricher(db)._enrich_pdl(
        known.email, visitor=visitor, full_name=known.full_name
    )
    assert "_phones_enc" in cached and DIGITS not in str(cached)

    monkeypatch.setattr(settings, "provider_phone_enabled", False)
    monkeypatch.setattr(settings, "enrichment_extended_fields_enabled", False)
    decoded = []
    monkeypatch.setattr(enricher_mod, "decrypt_pii", lambda v: decoded.append(v))
    profile = await _enrich(db)
    assert len(requests) == 1, "the cached record was used"
    assert profile.company_name == "Acme"
    assert await _stored_phone(db) is None
    assert decoded == []


async def test_without_a_key_the_number_is_dropped(db, requests, monkeypatch):
    monkeypatch.setattr(enricher_mod, "encryption_ready", lambda: False)
    visitor = (await db.execute(select(Visitor))).scalar_one()
    data = await Enricher(db)._enrich_pdl(f"{uuid.uuid4().hex}@acme.example", visitor=visitor)
    assert data["job_title"] == "CEO"
    assert "_phones_enc" not in data and DIGITS not in str(data)
