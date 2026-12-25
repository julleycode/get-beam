"""Enrichment end to end: real routes and database, no network.

Import the ``net`` and ``world`` fixtures where they are needed.
"""

import asyncio
import time
import uuid
from datetime import datetime, timezone

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tenacity import wait_none

from apps.api.config import settings
from apps.api.dependencies import get_current_user
from apps.api.main import app
from apps.api.models.email_verification import EmailVerification
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.models.site import Site
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services import email_verifier, graph_erasure, tinyfish_client, tinyfish_reader
from apps.api.services.enricher import Enricher
from apps.api.services.redis_client import get_redis

SITE, VID = "site_world", "v1"
PDL, APOLLO, TWITTER = "api.peopledatalabs.com", "api.apollo.io", "api.twitterapi.io"
JANE, BOB = "jane@acme.example", "bob@globex.example"
JANE_AT_PDL = {
    "data": {
        "full_name": "Jane Doe",
        "job_title": "CEO",
        "job_company_name": "Acme",
        "job_company_website": "acme.example",
        "linkedin_url": "linkedin.com/in/jane",
        "twitter_url": "twitter.com/jane",
        "mobile_phone": "+12025550147",
        "headline": "Boss",
        "job_company_employee_count": 12,
    },
    "likelihood": 9,
}
JANE_AT_TWITTER = {"data": {"description": "bio of jane", "followers": 3}}


async def waiting_or_done(sessions, tasks):
    """Until every task is finished or waits for a row lock."""
    give_up = time.monotonic() + 20
    while time.monotonic() < give_up:
        async with sessions() as db:
            waiting = await db.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity"
                    " WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
            )
        if waiting + sum(t.done() for t in tasks) >= len(tasks):
            return
        await asyncio.sleep(0.01)
    raise AssertionError("tasks neither finished nor waiting")


class Net:
    """Answers per host, 404 unless told otherwise. ``during`` runs while a request
    to that host is still open."""

    def __init__(self):
        self.calls, self.answers, self.during = [], {}, {}

    async def __call__(self, _transport, request):
        host = request.url.host
        self.calls.append(host)
        if host in self.during:
            await self.during[host]()
        answer = self.answers.get(host, (404, {}))
        if callable(answer):
            answer = answer(request)
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        content = {"content": body} if isinstance(body, str) else {"json": body}
        return httpx.Response(status, request=request, **content)


@pytest.fixture
def net(monkeypatch):
    fake = Net()

    async def handle(transport, request):
        return await fake(transport, request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    for name, value in {
        "people_data_labs_api_key": "k",
        "apollo_api_key": "k",
        "apollo_enabled": True,
        "twitterapi_io_api_key": "",
        "twitter_bearer_token": "",
        "mock_external_apis": False,
        "tinyfish_enrichment_enabled": False,
        "provider_phone_enabled": True,
        "enrichment_extended_fields_enabled": True,
        "company_facts_lookup_enabled": False,
    }.items():
        monkeypatch.setattr(settings, name, value)
    for call in (Enricher._enrich_pdl, Enricher._enrich_apollo):
        monkeypatch.setattr(call.retry, "wait", wait_none())
    return fake


class World:
    def __init__(self, client, sessions):
        self.client, self.sessions = client, sessions

    async def person(self, vid=VID, email=JANE, name="Jane Doe", provider="form_capture", **kw):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        kw.setdefault("identity_status", "identified")
        async with self.sessions() as db:
            db.add(Visitor(site_id=SITE, visitor_id=vid, first_seen=now, last_seen=now, **kw))
            db.add(
                IdentifiedVisitor(
                    site_id=SITE,
                    visitor_id=vid,
                    email=email,
                    full_name=name,
                    resolution_provider=provider,
                )
            )
            await db.commit()

    async def profile_from_before_evidence(self, **values):
        async with self.sessions() as db:
            db.add(EnrichmentProfile(site_id=SITE, visitor_id=VID, **values))
            await db.commit()

    @staticmethod
    async def load(db, vid=VID):
        return [
            (
                await db.execute(
                    select(model).where(model.site_id == SITE, model.visitor_id == vid)
                )
            ).scalar_one()
            for model in (Visitor, IdentifiedVisitor)
        ]

    async def enrich(self, vid=VID):
        async with self.sessions() as db:
            return await Enricher(db).enrich_tier1(*await self.load(db, vid))

    async def identify(self, **body):
        resp = await self.client.post(f"/api/v1/visitors/{SITE}/{VID}/identify", json=body)
        assert resp.status_code == 200, resp.text

    async def page(self, vid=VID) -> dict:
        resp = await self.client.get(f"/api/v1/visitors/{SITE}/{vid}")
        assert resp.status_code == 200, resp.text
        return resp.json()

    async def erase(self, vid=VID):
        resp = await self.client.delete(f"/api/v1/visitors/{SITE}/{vid}/data")
        assert resp.status_code == 200, resp.text

    async def delete_site(self):
        resp = await self.client.delete(f"/api/v1/sites/{SITE}")
        assert resp.status_code == 204, resp.text

    async def left(self, vid=VID) -> list[str]:
        """Tables that still hold something about this visitor."""
        async with self.sessions() as db:
            return [
                model.__tablename__
                for model in (
                    Visitor,
                    IdentifiedVisitor,
                    EnrichmentProfile,
                    EnrichmentFieldValue,
                    EmailVerification,
                )
                if (await db.execute(select(model.id).where(model.visitor_id == vid))).first()
            ]

    @staticmethod
    async def cached() -> list[str]:
        """Cached records about people. Counters hold no personal data."""
        keys = [k.decode() if isinstance(k, bytes) else k for k in await get_redis().keys("*")]
        return sorted(k for k in keys if k.startswith(("enrich:", "tinyfish:")) and "cap" not in k)


@pytest_asyncio.fixture
async def world(test_client, test_engine, monkeypatch, net):
    sessions = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(graph_erasure, "async_session", sessions)
    monkeypatch.setattr(email_verifier, "async_session", sessions)
    await get_redis().flushdb()
    owner = uuid.uuid4()
    app.dependency_overrides[get_current_user] = lambda: User(id=owner, email="o@x.example")
    async with sessions() as db:
        db.add(User(id=owner, email="o@x.example"))
        await db.flush()
        db.add(Site(site_id=SITE, user_id=owner, name="S", url="https://s.example"))
        await db.commit()
    yield World(test_client, sessions)
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def web(monkeypatch):
    """TinyFish finds one page about Jane. Set ``web.during`` to act while it is read."""
    page = "https://acme.example/team"

    class Web:
        during = None

    async def search(*_a, **_kw):
        return [{"url": page, "title": "Jane Doe Acme"}]

    async def fetch(*_a, **_kw):
        return [{"url": page, "text": "Jane"}], []

    async def extract(*_a, **_kw):
        if Web.during:
            await Web.during()
        return {"job_title": "CTO", "personal_website": "https://jane.example", "summary": "Jane"}

    monkeypatch.setattr(settings, "tinyfish_enrichment_enabled", True)
    monkeypatch.setattr(settings, "tinyfish_api_key", "k")
    monkeypatch.setattr(tinyfish_client, "search", search)
    monkeypatch.setattr(tinyfish_client, "fetch", fetch)
    monkeypatch.setattr(tinyfish_reader, "gemini_generate_json", extract)
    monkeypatch.setattr(tinyfish_reader, "select_urls", lambda *_a, **_kw: [page])
    return Web
