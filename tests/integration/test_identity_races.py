"""Somebody else's identity change lands at the worst moment."""

import asyncio

import pytest
from sqlalchemy import select, text

from apps.api.config import settings
from apps.api.models.draft import Draft, DraftStatus
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.routers import visitors as visitors_router
from apps.api.services.auto_drafter import AutoDrafter
from apps.api.services.identity_resolver import IdentityResolver
from apps.api.services.person_change import lock_people
from tests.integration.enrichment_world import (  # noqa: F401  fixtures
    BOB,
    JANE,
    JANE_AT_PDL,
    PDL,
    SITE,
    VID,
    net,
    world,
)

pytestmark = pytest.mark.integration

CAT = ("info@c.example", "Cat Three")


@pytest.fixture(autouse=True)
def _valid_addresses(monkeypatch, net):  # noqa: F811
    async def valid(_email):
        return True, ""

    monkeypatch.setattr("apps.api.services.email_validator.validate_email", valid)


async def match(world, vid, email, name):  # noqa: F811
    async with world.sessions() as db:
        visitor = await db.scalar(select(Visitor).where(Visitor.visitor_id == vid))
        await IdentityResolver(db)._save_identified(
            visitor, {"email": email, "full_name": name}, "form_capture"
        )


async def waiting_or_done(world, tasks):  # noqa: F811
    """Until every task is finished or waits for a row lock."""
    for _ in range(300):
        async with world.sessions() as db:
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


async def all_at_once(world, held, *writes):  # noqa: F811
    """Start the writes in this order while ``held`` is locked, then let go."""
    tasks = []
    async with world.sessions() as db:
        await db.execute(select(Visitor.id).where(Visitor.visitor_id.in_(held)).with_for_update())
        for write in writes:
            tasks.append(asyncio.create_task(write))
            await waiting_or_done(world, tasks)
    await asyncio.wait_for(asyncio.gather(*tasks), 20)


async def points_at(world, vid):  # noqa: F811
    async with world.sessions() as db:
        return await db.scalar(select(Visitor.canonical_visitor_id).filter_by(visitor_id=vid))


# ── drafts ──


@pytest.mark.parametrize("trigger", [None, "job_change:Acme->Globex"])
@pytest.mark.parametrize("becomes", [None, (BOB, "Bob Ray"), (JANE, "Bob Ray"), "erased"])
@pytest.mark.parametrize("merged", [False, True])
async def test_a_draft_is_for_the_identity_it_was_written_for(
    world,  # noqa: F811
    monkeypatch,
    trigger,
    becomes,
    merged,
):
    await world.person()
    vid = VID
    if merged:
        vid = "v-merged"
        await world.person(vid, "x@x.example", "X")
        await match(world, vid, JANE, "Jane Doe")

    async def write(self, **_kw):
        if becomes == "erased":
            await world.erase(vid)
        elif becomes:
            await world.identify(email=becomes[0], full_name=becomes[1])
        return "Hi Jane"

    monkeypatch.setattr(AutoDrafter, "_generate_draft_text", write)
    async with world.sessions() as db:
        visitor = await db.scalar(select(Visitor).where(Visitor.visitor_id == vid))
        user = await db.scalar(select(User))
        draft = await AutoDrafter(db).generate_for_visitor(
            visitor=visitor,
            enrichment_data={"full_name": "Jane Doe"},
            social_context={}
            if trigger
            else {"recent_posts": [{"content": "p", "platform": "linkedin"}]},
            user=user,
            trigger_reason=trigger,
        )
        assert draft or not db.in_transaction()  # the lock is let go
        saved = (await db.scalars(select(Draft).filter_by(status=DraftStatus.pending))).all()
    assert bool(draft) == (becomes is None) and len(saved) == (becomes is None)


async def test_no_draft_when_the_identity_changed_before_writing_began(world, monkeypatch):  # noqa: F811
    await world.person()
    await world.identify(email=BOB, full_name="Bob Ray")

    async def write(self, **_kw):
        return "Hi Jane"

    monkeypatch.setattr(AutoDrafter, "_generate_draft_text", write)
    async with world.sessions() as db:
        visitor, _ = await world.load(db)
        draft = await AutoDrafter(db).generate_for_visitor(
            visitor=visitor,
            enrichment_data={"full_name": "Jane Doe"},
            social_context={},
            user=await db.scalar(select(User)),
            trigger_reason="job_change:Acme->Globex",
            identity=(JANE, "Jane Doe"),
        )
    assert draft is None


# ── joining ──


async def test_nobody_joins_a_visitor_who_is_becoming_somebody_else(world):  # noqa: F811
    await world.person("v2", *CAT)
    await world.person("v3", "dan@d.example", "Dan")
    async with world.sessions() as db:
        await db.execute(select(Visitor.id).filter_by(visitor_id="v2").with_for_update())
        cat = await db.scalar(select(IdentifiedVisitor).filter_by(visitor_id="v2"))
        cat.email, cat.full_name = "ben@a.example", "Ben Two"
        await db.flush()
        joining = asyncio.create_task(match(world, "v3", *CAT))
        await waiting_or_done(world, [joining])
        await db.commit()
    await asyncio.wait_for(joining, 20)
    assert await points_at(world, "v3") is None
    page = await world.page("v3")
    assert (page["email"], page["full_name"]) == CAT


@pytest.mark.parametrize("first", ["v1", "v2"])
async def test_two_visitors_who_swap_identities_do_not_deadlock(world, first):  # noqa: F811
    await world.person("v1", JANE, "Jane Doe")
    await world.person("v2", BOB, "Bob Ray")
    writes = {"v1": (BOB, "Bob Ray"), "v2": (JANE, "Jane Doe")}
    order = [first, *(v for v in writes if v != first)]
    await all_at_once(world, ["v1", "v2"], *(match(world, v, *writes[v]) for v in order))
    # One joined the other; the later one then is somebody of their own.
    joined = [v for v in writes if await points_at(world, v)]
    assert len(joined) <= 1


@pytest.mark.parametrize("merged", ["v0", "v9"])
@pytest.mark.parametrize("first", ["leaves", "changes"])
async def test_leaving_a_visitor_who_changes_does_not_deadlock(world, merged, first):  # noqa: F811
    await world.person("v1", JANE, "Jane Doe")
    await world.person("v5", BOB, "Bob Ray")
    await world.person(merged, "x@x.example", "X")
    await match(world, merged, JANE, "Jane Doe")
    writes = {
        "leaves": match(world, merged, BOB, "Bob Ray"),
        "changes": match(world, "v1", "amy@else.example", "Amy"),
    }
    order = [writes.pop(first), *writes.values()]
    await all_at_once(world, ["v1", merged], *order)
    assert await points_at(world, merged) == "v5"
    assert (await world.page("v1"))["full_name"] == "Amy"


@pytest.mark.parametrize("joining", ["v0", "v9"])
async def test_whoever_joined_while_we_waited_changes_too(world, joining):  # noqa: F811
    await world.person(joining, "x@x.example", "X")
    await world.person()
    await all_at_once(
        world,
        [VID],
        match(world, joining, JANE, "Jane Doe"),
        world.identify(email="amy@else.example", full_name="Amy Poe"),
    )
    assert await points_at(world, joining) == VID
    entries = (await world.page(joining))["earlier_details"]
    assert [e["email"] for e in entries] == [JANE, "x@x.example"]


async def test_whoever_joined_while_we_waited_is_locked_too(world):  # noqa: F811
    await world.person("v0", "x@x.example", "X")
    await world.person()
    free = []

    async def lock_and_look():
        async with world.sessions() as db, world.sessions() as other:
            await lock_people(db, await db.scalar(select(Visitor).filter_by(visitor_id=VID)))
            unlocked = select(Visitor.visitor_id).with_for_update(skip_locked=True)
            free.extend(await other.scalars(unlocked))

    await all_at_once(world, [VID], match(world, "v0", JANE, "Jane Doe"), lock_and_look())
    assert await points_at(world, "v0") == VID and free == []


# ── scans ──


@pytest.mark.parametrize("scan", ["osint-scan", "resolve-social"])
@pytest.mark.parametrize("back", ["kept", "returned"])
async def test_an_interrupted_scan_does_not_come_back(world, monkeypatch, scan, back):  # noqa: F811
    monkeypatch.setattr(settings, "enable_osint_scan", True)
    monkeypatch.setattr(settings, "osint_scan_daily_budget", 50)

    async def interrupted(_site_id, _visitor_id):
        await world.identify(email=BOB, full_name="Bob Ray")

    async def nothing(*_a):
        return None

    jobs = ("_run_osint_scan_job", "_run_social_resolution_job")
    for job in jobs:
        monkeypatch.setattr(visitors_router, job, interrupted)
    await world.person()
    async with world.sessions() as db:
        done = {"deep_research": {"status": "complete"}}
        db.add(EnrichmentProfile(site_id=SITE, visitor_id=VID, social_context=done))
        await db.commit()
    url = f"/api/v1/visitors/{SITE}/{VID}"
    assert (await world.client.post(f"{url}/{scan}")).json()["status"] == "started"

    if back == "kept":
        (entry,) = (await world.page())["earlier_details"]
        kept = await world.client.post(f"{url}/earlier-details/{entry['id']}/keep")
        assert kept.status_code == 200
    else:
        await world.identify(email=JANE, full_name="Jane Doe")
    assert (await world.page())["social_context"] == done
    for job in jobs:
        monkeypatch.setattr(visitors_router, job, nothing)
    assert (await world.client.post(f"{url}/{scan}?force=true")).json()["status"] == "started"


# ── stale objects ──


@pytest.mark.parametrize("known_loaded", [False, True])
async def test_the_new_person_starts_clean_whatever_the_caller_had_loaded(
    world,  # noqa: F811
    net,  # noqa: F811
    known_loaded,
):
    net.answers[PDL] = (200, JANE_AT_PDL)
    await world.person(name=None)
    async with world.sessions() as db:
        visitor = await db.scalar(select(Visitor))
        known = await db.scalar(select(IdentifiedVisitor)) if known_loaded else None
        await db.commit()
        await world.enrich()
        async with world.sessions() as other:
            await other.execute(text("UPDATE visitors SET icp_fit = 90"))
            await other.execute(text("UPDATE identified_visitors SET phone = '1', city = 'Oslo'"))
            await other.commit()
        await IdentityResolver(db)._save_identified(
            visitor, {"email": BOB, "full_name": None}, "form_capture"
        )
        del known
    async with world.sessions() as db:
        visitor, bob = await world.load(db)
        assert (visitor.enrichment_status, visitor.icp_fit) == ("pending", None)
        assert (bob.email, bob.phone, bob.city) == (BOB, None, None)
    await match(world, VID, JANE, None)
    async with world.sessions() as db:
        visitor, jane = await world.load(db)
        assert (visitor.enrichment_status, visitor.icp_fit) == ("enriched", 90)
        assert (jane.phone, jane.city) == ("1", "Oslo")


async def test_finding_merged_visitors_can_use_an_index(world):  # noqa: F811
    async with world.sessions() as db:
        await db.execute(text("SET LOCAL enable_seqscan = off"))
        plan = await db.scalars(
            text(
                "EXPLAIN SELECT visitor_id FROM visitors"
                " WHERE site_id = 's' AND canonical_visitor_id = 'v'"
            )
        )
        assert "idx_visitors_canonical" in "\n".join(plan)
