"""Erasing somebody while they are being looked up leaves nothing, cached or stored."""

import asyncio

import pytest

from apps.api.config import settings
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.services import enrichment_evidence as ev
from tests.integration.enrichment_world import (  # noqa: F401  fixtures
    APOLLO,
    JANE,
    JANE_AT_PDL,
    JANE_AT_TWITTER,
    PDL,
    SITE,
    TWITTER,
    VID,
    net,
    waiting_or_done,
    web,
    world,
)

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _answers(net, monkeypatch):
    monkeypatch.setattr(settings, "twitterapi_io_api_key", "k")
    net.answers[PDL] = (200, JANE_AT_PDL)
    net.answers[TWITTER] = (200, JANE_AT_TWITTER)


@pytest.mark.parametrize("gone", ["erase", "delete_site"])
@pytest.mark.parametrize("host", [PDL, APOLLO, TWITTER])
async def test_deleted_during_a_lookup(world, net, host, gone):
    if host == APOLLO:
        net.answers[PDL] = (404, {})
        net.answers[APOLLO] = (200, {"person": {"title": "CEO", "name": "Jane Doe"}})
    await world.person()
    net.during[host] = getattr(world, gone)
    await world.enrich()
    assert host in net.calls
    assert (await world.left(), await world.cached()) == ([], [])


async def test_erased_while_the_web_is_read(world, web):
    await world.person()
    web.during = world.erase
    await world.enrich()
    assert (await world.left(), await world.cached()) == ([], [])


@pytest.mark.parametrize("gone", ["erase", "delete_site"])
async def test_deleted_afterwards(world, web, gone):
    await world.person()
    await world.enrich()
    kinds = {key.split(":")[0] + key.split(":")[1][:7] for key in await world.cached()}
    assert len(kinds) >= 3, "PDL, Twitter and the web were cached"
    await getattr(world, gone)()
    assert (await world.left(), await world.cached()) == ([], [])


async def test_site_delete_waits_for_an_enrichment_that_is_not_committed(world):
    await world.person()
    async with world.sessions() as db:
        stored = await ev.record(
            db,
            site_id=SITE,
            visitor_id=VID,
            source="pdl",
            values={"company_name": "Acme"},
            subject_email=JANE,
        )
        assert stored.status == "recorded"
        db.add(EnrichmentProfile(site_id=SITE, visitor_id=VID, company_name="Acme"))
        await db.flush()
        deleting = asyncio.create_task(world.delete_site())
        await waiting_or_done(world.sessions, [deleting])
        assert not deleting.done()
        await db.commit()
    await deleting
    assert await world.left() == []
