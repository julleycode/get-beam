"""Engage memory privacy gates (engage-learning-agent Phase 2, AC-5..AC-8).

Needs Postgres + Redis. Every erasure test seeds through the production write path
``record_engage_outcome()``: a hand-built row would pass even if the write side and
the erasure side derived different keys.

The flags are switched ON per test. ``TestFlagOff`` holds the paired controls.
"""

import asyncio
import importlib.util
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from structlog.testing import capture_logs

from apps.api.config import settings
from apps.api.dependencies import get_current_user
from apps.api.main import app
from apps.api.models.draft import Draft, DraftStatus, DraftType
from apps.api.models.engage_contact_memory import EngageContactMemory
from apps.api.models.engage_outcome import EngageOutcome
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.erasure_request import ErasureRequest
from apps.api.models.post import Post
from apps.api.models.site import Site
from apps.api.models.social_account import Platform, SocialAccount
from apps.api.models.suppression import SuppressionEntry
from apps.api.models.database import Base
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.models.visitor_email import VisitorEmail
from apps.api.services import engage_memory
from apps.api.services import graph_erasure as ge
from apps.api.services import pii_crypto, platforms, sync
from apps.api.services.ai_reply import OUTCOME_SAMPLE_FLOOR
from apps.api.services.engage_metrics_poll import run_engage_metrics_poll
from apps.api.services.engage_outcome_sweep import run_engage_outcome_sweep
from apps.api.services.engage_memory import derive_author_bidx, record_engage_outcome
from apps.api.services.engage_track_record import compute_track_record
from apps.api.services.pii_crypto import email_hash

pytestmark = pytest.mark.integration

_NOW = datetime.now(timezone.utc)


@pytest_asyncio.fixture
async def sessions(test_engine, monkeypatch):
    factory = async_sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    monkeypatch.setattr(ge, "async_session", factory)
    monkeypatch.setattr(settings, "graph_erasure_sweep_enabled", True)
    monkeypatch.setattr(settings, "engage_memory_enabled", True)
    return factory


async def _owner(s: AsyncSession, tag: str) -> tuple[User, Site, SocialAccount]:
    user = User(id=uuid.uuid4(), email=f"{tag}-{uuid.uuid4().hex[:6]}@test.com")
    s.add(user)
    await s.flush()
    site = Site(
        site_id=f"{tag}_{uuid.uuid4().hex[:8]}",
        user_id=user.id,
        name=tag,
        url=f"https://{tag}.example.com",
    )
    account = SocialAccount(
        id=uuid.uuid4(),
        user_id=user.id,
        platform=Platform.twitter,
        platform_user_id=uuid.uuid4().hex,
        username="owner",
        access_token="x",
        is_active=True,
    )
    s.add_all([site, account])
    await s.flush()
    return user, site, account


async def _draft(
    s: AsyncSession, owner, handle: str, *, strategy: str = "direct", body: str = "post"
) -> Draft:
    user, site, account = owner
    post = Post(
        id=uuid.uuid4(),
        social_account_id=account.id,
        platform=Platform.twitter,
        platform_post_id=uuid.uuid4().hex,
        author_name=handle,
        author_username=handle,
        content=body,
        posted_at=_NOW,
    )
    s.add(post)
    await s.flush()
    draft = Draft(
        id=uuid.uuid4(),
        user_id=user.id,
        type=DraftType.comment,
        post_id=post.id,
        platform=Platform.twitter,
        ai_content="reply",
        status=DraftStatus.sent,
        strategy=strategy,
        site_id=site.site_id,
        sent_at=_NOW,
    )
    s.add(draft)
    await s.flush()
    return draft


async def _visitor(
    s: AsyncSession,
    site_id: str,
    handle: str | None,
    *,
    email: str | None = None,
    do_not_resolve: bool = False,
) -> str:
    """An identified visitor whose enrichment names the social handle.

    ``handle=None`` is a visitor who was identified but never enriched.
    """
    vid = f"v-{uuid.uuid4().hex[:10]}"
    s.add(
        Visitor(
            site_id=site_id,
            visitor_id=vid,
            fingerprint=f"fp-{vid}",
            first_seen=_NOW.replace(tzinfo=None),
            last_seen=_NOW.replace(tzinfo=None),
            identity_status="identified",
            do_not_resolve=do_not_resolve,
        )
    )
    s.add(
        IdentifiedVisitor(
            site_id=site_id, visitor_id=vid, email=email or f"{handle}@example.com"
        )
    )
    if handle:
        s.add(EnrichmentProfile(site_id=site_id, visitor_id=vid, twitter_handle=handle))
    await s.flush()
    return vid


async def _reply(s: AsyncSession, draft: Draft, **kw) -> bool:
    return await record_engage_outcome(
        s,
        draft_id=draft.id,
        site_id=draft.site_id,
        outcome_type=kw.pop("outcome_type", "reply_received"),
        platform_ref=kw.pop("platform_ref", f"m-{uuid.uuid4().hex[:10]}"),
        observed_at=_NOW,
        **kw,
    )


async def _observe(s: AsyncSession, monkeypatch, drafts, *, body: str = "hi") -> None:
    """Run the real metrics poll and reply sweep with one new reply per draft.

    Only the X client is faked. Raises if either producer recorded nothing.
    """
    for draft in drafts:
        draft.platform_comment_id = f"c-{draft.id.hex}"
    await s.commit()
    ids = [d.platform_comment_id for d in drafts]

    class FakeX:
        async def fetch_reply_mentions(self, token, *, limit):
            return [
                {
                    "id": f"in-{uuid.uuid4().hex[:10]}",
                    "author_id": "third-party",
                    "text": body,
                    "referenced_tweets": [{"type": "replied_to", "id": i}],
                }
                for i in ids
            ]

        async def get_tweets_metrics(self, token, batch):
            return {i: {"like_count": 1} for i in batch}

    async def token(db, account):
        return "token"

    monkeypatch.setattr(settings, "engage_outcome_capture_enabled", True)
    monkeypatch.setattr(platforms, "get_platform_service", lambda platform: FakeX())
    monkeypatch.setattr(sync, "_get_fresh_token", token)
    assert await run_engage_metrics_poll(s) == len(ids)
    assert await run_engage_outcome_sweep(s) == len(ids)


async def _contact_keys(s: AsyncSession, draft: Draft) -> list[str | None]:
    return list(
        (
            await s.execute(
                select(EngageOutcome.contact_bidx).where(
                    EngageOutcome.draft_id == draft.id
                )
            )
        ).scalars()
    )


async def _memory_handles(s: AsyncSession, *handles: str) -> set[str]:
    """Which of `handles` still have memory rows."""
    keys = {derive_author_bidx(Platform.twitter, h): h for h in handles}
    rows = (await s.execute(select(EngageContactMemory.author_bidx))).scalars().all()
    return {keys[r] for r in rows if r in keys}


async def _two_contacts(s: AsyncSession, tag: str):
    """A target and a control contact, both remembered. Handles differ in form
    between the post and the enrichment, as they do in production."""
    owner = await _owner(s, tag)
    out = [owner]
    for handle in ("Target", "Control"):
        vid = await _visitor(s, owner[1].site_id, f"@{handle.lower()}",
                             email=f"{handle.lower()}@example.com")
        draft = await _draft(s, owner, handle)
        assert await _reply(s, draft)
        out += [vid, draft]
    await s.commit()
    assert await _memory_handles(s, "target", "control") == {"target", "control"}
    return out


# ─────────────────────────────── erasure (AC-5) ───────────────────────────────


async def test_erasure_sweep_deletes_engage_memory(sessions):
    async with sessions() as s:
        owner, vid, *_ = await _two_contacts(s, "f4")
        await ge.enqueue_erasure(s, site_id=owner[1].site_id, visitor_id=vid)
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        assert await _memory_handles(s, "target", "control") == {"control"}


async def test_erasure_sweep_never_logs_unknown_target(sessions):
    async with sessions() as s:
        owner, vid, *_ = await _two_contacts(s, "f4b")
        await ge.enqueue_erasure(s, site_id=owner[1].site_id, visitor_id=vid)
    with capture_logs() as logs:
        await ge.run_graph_erasure_sweep()
    assert "erasure_unknown_target" not in {e["event"] for e in logs}
    async with sessions() as s:
        assert (await s.execute(select(ErasureRequest.status))).scalars().all() == [
            "done"
        ]
        assert "target" not in await _memory_handles(s, "target")


async def test_erasure_matches_via_enqueue_collected_author_bidx(sessions):
    async with sessions() as s:
        owner, vid, *_ = await _two_contacts(s, "f4c")
        req = await ge.enqueue_erasure(s, site_id=owner[1].site_id, visitor_id=vid)
        assert req.author_bidx_list == [derive_author_bidx(Platform.twitter, "target")]
        # The join source is gone before the sweep, as in the real endpoint. Clear
        # the email key too, so only the handle key can produce the match.
        for table in ("enrichment_profiles", "identified_visitors", "visitors"):
            await s.execute(
                text(f"DELETE FROM {table} WHERE visitor_id = :v"), {"v": vid}
            )
        await s.execute(update(EngageContactMemory).values(email_bidx=None))
        await s.commit()
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        assert await _memory_handles(s, "target", "control") == {"control"}


def _migration():
    path = (
        Path(__file__).resolve().parents[2]
        / "apps/api/migrations/versions/a7d3f9c15e28_add_engage_memory.py"
    )
    spec = importlib.util.spec_from_file_location("engage_memory_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_pending_request_backfill_erases_memory_and_unlinks_outcomes(sessions):
    """A request that was in flight during the deploy: old targets, no handle key."""
    async with sessions() as s:
        _, _, draft, *_ = await _two_contacts(s, "f4d")
        s.add(
            ErasureRequest(
                requesting_site_id=draft.site_id,
                visitor_id="gone",
                email_bidx_list=[email_hash("target@example.com")],
                targets=["beam_identity_graph", "identity_signals"],
                status="pending",
            )
        )
        await s.flush()
        await s.execute(text(_migration().BACKFILL_TARGETS_SQL))
        await s.commit()
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        assert await _memory_handles(s, "target", "control") == {"control"}
        row = (
            await s.execute(
                select(EngageOutcome).where(EngageOutcome.draft_id == draft.id)
            )
        ).scalar_one()
        assert row.contact_bidx is None, "outcome was not unlinked"


async def test_erasure_deletes_memory_for_author_bidx_only_request(sessions):
    async with sessions() as s:
        _, _, draft, *_ = await _two_contacts(s, "f4e")
        s.add(
            ErasureRequest(
                requesting_site_id=draft.site_id,
                visitor_id="gone",
                author_bidx_list=[derive_author_bidx(Platform.twitter, "target")],
            )
        )
        await s.commit()
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        assert await _memory_handles(s, "target", "control") == {"control"}


async def test_erasure_unlinks_engage_outcomes_contact_bidx(sessions):
    def facts(row):
        return {
            c: getattr(row, c)
            for c in EngageOutcome.__table__.columns.keys()
            if c not in ("contact_bidx", "updated_at")
        }

    async def outcome(s, draft):
        return (
            await s.execute(
                select(EngageOutcome).where(EngageOutcome.draft_id == draft.id)
            )
        ).scalar_one()

    async with sessions() as s:
        owner, vid, target, _, control = await _two_contacts(s, "f4h")
        # The same person, engaged by an unrelated tenant: erasure is cross-tenant.
        other = await _draft(s, await _owner(s, "f4h_other"), "target")
        await _reply(s, other)
        await s.commit()
        before = facts(await outcome(s, target))
        control_key = (await outcome(s, control)).contact_bidx
        assert (await outcome(s, target)).contact_bidx and control_key
        assert (await outcome(s, other)).contact_bidx
        await ge.enqueue_erasure(s, site_id=owner[1].site_id, visitor_id=vid)
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        row = await outcome(s, target)  # 1. the row still exists
        assert row.contact_bidx is None  # 2. unlinked
        assert facts(row) == before  # 3. nothing else changed
        assert (await outcome(s, control)).contact_bidx == control_key  # 4. control
        assert (await outcome(s, other)).contact_bidx is None


async def test_erased_contact_is_never_keyed_again(sessions):
    """The next poll of an old reply must not re-mint what erasure removed."""
    async with sessions() as s:
        owner, vid, target, _, control = await _two_contacts(s, "again")
        await ge.enqueue_erasure(s, site_id=owner[1].site_id, visitor_id=vid)
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        for draft in (target, control):
            assert await _reply(s, draft, platform_ref="later"), "outcome still counts"
            await _reply(
                s, draft, outcome_type="metrics_snapshot", platform_ref="2026-08-17",
                platform_comment_id="c", counts={"like_count": 3},
            )
        await s.commit()
        keys = {
            d: (
                await s.execute(
                    select(EngageOutcome.contact_bidx)
                    .where(EngageOutcome.draft_id == d.id)
                    .where(EngageOutcome.created_at.isnot(None))
                )
            ).scalars().all()
            for d in (target, control)
        }
        assert keys[target] == [None, None, None]
        assert all(keys[control]) and len(keys[control]) == 3
        assert await _memory_handles(s, "target", "control") == {"control"}


async def _erase_by_email_only(s: AsyncSession, email: str) -> uuid.UUID:
    """Erase through a second site that knows the person's email but no handle."""
    _, site, _ = await _owner(s, "byemail")
    vid = await _visitor(s, site.site_id, None, email=email)
    await s.commit()
    req = await ge.enqueue_erasure(s, site_id=site.site_id, visitor_id=vid)
    assert req.author_bidx_list is None, "the request must start without a handle key"
    return req.id


@pytest.mark.parametrize("old_targets", [False, True])
async def test_contact_erased_by_email_is_never_keyed_again(
    sessions, monkeypatch, old_targets
):
    """The handle key is known only through memory, which the sweep deletes.

    ``old_targets``: enqueued by a process still running the previous release, so
    neither the engage targets nor the migration's backfill reached it.
    """
    async with sessions() as s:
        _, _, target, _, control = await _two_contacts(s, "mail")
        req_id = await _erase_by_email_only(s, "target@example.com")
        if old_targets:
            await s.execute(
                update(ErasureRequest).values(
                    targets=["beam_identity_graph", "identity_signals"]
                )
            )
            await s.commit()
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        req = await s.get(ErasureRequest, req_id)
        assert req.status == "done"
        drafts = [await s.get(Draft, d.id) for d in (target, control)]
        await _observe(s, monkeypatch, drafts)
        assert await _contact_keys(s, target) == [None] * 3
        control_keys = await _contact_keys(s, control)
        assert len(control_keys) == 3 and all(control_keys)
        assert req.author_bidx_list == [derive_author_bidx(Platform.twitter, "target")]
        assert await _memory_handles(s, "target", "control") == {"control"}


async def test_erasure_keys_survive_a_rolled_back_attempt(sessions, monkeypatch):
    """Keys and deletes commit together: a failed attempt saves neither, and the
    retry saves each key once even when the request already carried one."""
    known = derive_author_bidx(Platform.twitter, "old_handle")
    key = derive_author_bidx(Platform.twitter, "target")
    async with sessions() as s:
        await _two_contacts(s, "retry")
        req_id = await _erase_by_email_only(s, "target@example.com")
        await s.execute(update(ErasureRequest).values(author_bidx_list=[known, key]))
        await s.execute(
            update(EngageContactMemory)
            .where(EngageContactMemory.author_bidx == key)
            .values(author_bidx="renamed")
        )
        await s.commit()

    real = ge._engage_outcomes_unlink_stmt
    monkeypatch.setattr(
        ge, "_engage_outcomes_unlink_stmt", lambda keys: text("SELECT 1/0")
    )
    async with sessions() as s:
        assert await ge._process_claimed(s, await ge._claim_next(s)) is False
    async with sessions() as s:
        req = await s.get(ErasureRequest, req_id)
        assert (req.status, req.author_bidx_list) == ("pending", [known, key])
        rows = (await s.execute(select(EngageContactMemory.author_bidx))).scalars()
        assert "renamed" in set(rows), "the delete was not rolled back"

    monkeypatch.setattr(ge, "_engage_outcomes_unlink_stmt", real)
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        req = await s.get(ErasureRequest, req_id)
        assert (req.status, req.author_bidx_list) == ("done", [known, key, "renamed"])


async def test_erased_contact_lookup_can_use_its_index(sessions):
    """This lookup runs on every outcome write."""
    async with sessions() as s:
        await s.execute(text("SET LOCAL enable_seqscan = off"))
        captured = []
        real = s.execute

        async def spy(stmt, *a, **k):
            captured.append(stmt)
            return await real(stmt, *a, **k)

        s.execute = spy
        await engage_memory._erasure_requested(s, "k")
        s.execute = real
        sql = captured[0].compile(dialect=s.bind.dialect)
        params = tuple(sql.params[name] for name in sql.positiontup)
        conn = await s.connection()
        result = await conn.exec_driver_sql(f"EXPLAIN {sql}", params)
        plan = "\n".join(result.scalars())
        assert "ix_erasure_requests_author_bidx_list" in plan, plan


# ───────────────────── erasure racing a producer (AC-5) ─────────────────────


async def _request_erasure(s: AsyncSession, owner, vid: str, mode: str) -> None:
    """``handle``: the asking site knows the handle. ``email``: it does not."""
    if mode == "email":
        await _erase_by_email_only(s, "target@example.com")
    else:
        await ge.enqueue_erasure(s, site_id=owner[1].site_id, visitor_id=vid)


async def _until_blocked_or_done(s: AsyncSession, task: asyncio.Task) -> bool:
    """True once `task` is waiting for a contact lock, False if it finished first."""
    async with asyncio.timeout(20):
        while not task.done():
            waiting = await s.execute(
                text(
                    "SELECT count(*) FROM pg_locks l JOIN pg_database d "
                    "ON d.oid = l.database WHERE d.datname = current_database() "
                    "AND l.locktype = 'advisory' AND NOT l.granted"
                )
            )
            if waiting.scalar_one():
                return True
            await asyncio.sleep(0)
    return False


@pytest.mark.parametrize("mode", ["email", "handle"])
@pytest.mark.parametrize("requested", ["after_the_key_check", "after_the_write"])
async def test_sweep_waits_for_an_uncommitted_producer(
    sessions, monkeypatch, mode, requested
):
    """Without the wait, the sweep misses the rows and they outlive the erasure."""
    monkeypatch.setattr(ge, "_LOCK_TIMEOUT_MS", 20_000)
    async with sessions() as s, sessions() as producer, sessions() as watcher:
        owner = await _owner(s, "race")
        vid = await _visitor(s, owner[1].site_id, "target")
        await _visitor(s, owner[1].site_id, "control")
        target = await _draft(s, owner, "target")
        control = await _draft(s, owner, "control")
        await s.commit()

        if requested == "after_the_key_check":
            mint = engage_memory._mintable_author_bidx

            async def mint_then_request(*args):
                key = await mint(*args)
                monkeypatch.setattr(engage_memory, "_mintable_author_bidx", mint)
                await _request_erasure(s, owner, vid, mode)
                return key

            monkeypatch.setattr(
                engage_memory, "_mintable_author_bidx", mint_then_request
            )
        assert await _reply(producer, target)
        assert await _reply(producer, control)
        if requested == "after_the_write":
            await _request_erasure(s, owner, vid, mode)
        assert all(await _contact_keys(producer, target)), "no key to race for"

        sweep = asyncio.create_task(ge.run_graph_erasure_sweep())
        blocked = await _until_blocked_or_done(watcher, sweep)
        await producer.commit()
        await sweep

        assert await _contact_keys(watcher, target) == [None]
        assert all(await _contact_keys(watcher, control))
        assert await _memory_handles(watcher, "target", "control") == {"control"}
        assert blocked, "the sweep did not wait for the producer"


async def test_sweep_puts_a_busy_request_back_and_carries_on(sessions, monkeypatch):
    """A stuck producer costs neither the attempt nor other people's erasures."""
    monkeypatch.setattr(ge, "_LOCK_TIMEOUT_MS", 50)
    async with sessions() as s, sessions() as producer:
        owner, vid, target, other_vid, other = await _two_contacts(s, "busy")
        assert await _reply(
            producer, target, outcome_type="metrics_snapshot",
            platform_ref="2026-08-17", counts={"like_count": 1},
        )
        for v in (vid, other_vid):
            await ge.enqueue_erasure(s, site_id=owner[1].site_id, visitor_id=v)

        assert await ge.run_graph_erasure_sweep() == 2
        state = select(
            ErasureRequest.status, ErasureRequest.attempts
        ).order_by(ErasureRequest.created_at)
        assert (await s.execute(state)).all() == [("pending", 0), ("done", 1)]
        assert await _contact_keys(s, other) == [None]

        await producer.commit()
        assert await ge.run_graph_erasure_sweep() == 1
        assert (await s.execute(state)).all() == [("done", 1), ("done", 1)]
        assert await _contact_keys(s, target) == [None, None]


@pytest.mark.parametrize("held", ["handle", "email"])
async def test_producer_never_waits_for_a_sweep(sessions, held):
    """Public ingest is a producer. While its contact is being erased it writes the
    outcome at once and simply leaves the personal part out."""
    async with sessions() as s, sessions() as eraser:
        *_, target, _, control = await _two_contacts(s, "nowait")
        key = (
            derive_author_bidx(Platform.twitter, "target")
            if held == "handle"
            else email_hash("target@example.com")
        )
        await engage_memory.lock_contacts_for_erasure(eraser, [key])
        await s.execute(text("SET lock_timeout = 1000"))  # a wait would raise
        for draft in (target, control):
            assert await _reply(s, draft), "the outcome itself is still recorded"
        counts = dict(
            (
                await s.execute(
                    select(
                        EngageContactMemory.author_bidx,
                        EngageContactMemory.observation_count,
                    )
                )
            ).all()
        )
        assert counts[derive_author_bidx(Platform.twitter, "target")] == 1
        assert counts[derive_author_bidx(Platform.twitter, "control")] == 2
        if held == "handle":
            assert None in await _contact_keys(s, target)
        assert all(await _contact_keys(s, control))


async def test_contact_locks_are_taken_in_one_order(sessions):
    """Two sweeps sharing contacts must queue up, not deadlock."""
    async with sessions() as s:
        seen = []
        real = s.execute

        async def spy(stmt, *a, **k):
            seen.extend(
                v for v in stmt.compile().params.values() if isinstance(v, str)
            )
            return await real(stmt, *a, **k)

        s.execute = spy
        await engage_memory.lock_contacts_for_erasure(s, ["c", "a", "b", "a"])
        assert seen == ["a", "b", "c"]


async def test_sweep_commits_a_missing_tombstone_before_looking_up_handles(
    sessions, monkeypatch
):
    """Enqueue's tombstone write is best-effort. If it failed, a producer that
    learns the handle after the sweep's lookup must still be refused."""
    async with sessions() as s, sessions() as producer:
        owner = await _owner(s, "late")
        draft = await _draft(s, owner, "target")
        s.add(
            ErasureRequest(
                requesting_site_id=owner[1].site_id,
                visitor_id="gone",
                email_bidx_list=[email_hash("target@example.com")],
            )
        )
        await s.commit()
        real = ge._author_bidxs_for_emails

        async def lookup_then_enrich(db, bidx):
            found = await real(db, bidx)
            assert found == []
            await _visitor(producer, owner[1].site_id, "target")
            await producer.commit()
            assert await _reply(producer, draft)
            await producer.commit()
            return found

        monkeypatch.setattr(ge, "_author_bidxs_for_emails", lookup_then_enrich)
        await ge.run_graph_erasure_sweep()
        assert (await s.execute(select(ErasureRequest.status))).scalar_one() == "done"
        assert await _contact_keys(s, draft) == [None]


# ─────────────── email-only erasure of a contact without memory ───────────────


@pytest.mark.parametrize("address_in", ["identified_visitors", "visitor_emails"])
async def test_email_erasure_finds_the_handle_through_another_sites_enrichment(
    sessions, monkeypatch, address_in
):
    """Only likes were seen, so there are outcome keys but no memory to look in."""
    async with sessions() as s:
        owner = await _owner(s, "nomem")
        drafts = []
        for handle in ("target", "control"):
            email = f"{handle}@example.com"
            if address_in == "visitor_emails":
                vid = await _visitor(
                    s, owner[1].site_id, f"@{handle}", email=f"work-{email}"
                )
                s.add(
                    VisitorEmail(
                        site_id=owner[1].site_id, visitor_id=vid, email=email
                    )
                )
            else:
                await _visitor(s, owner[1].site_id, f"@{handle}", email=email)
            drafts.append(await _draft(s, owner, handle.title()))
            await _reply(
                s, drafts[-1], outcome_type="metrics_snapshot",
                platform_ref="2026-01-01", counts={"like_count": 1},
            )
        await s.commit()
        assert not (await s.execute(select(EngageContactMemory))).scalars().all()
        for draft in drafts:
            assert all(await _contact_keys(s, draft))
        req_id = await _erase_by_email_only(s, "target@example.com")
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        req = await s.get(ErasureRequest, req_id)
        assert req.author_bidx_list == [derive_author_bidx(Platform.twitter, "target")]
        target, control = [await s.get(Draft, d.id) for d in drafts]
        await _observe(s, monkeypatch, [target, control])
        assert await _contact_keys(s, target) == [None] * 3
        assert all(await _contact_keys(s, control))
        assert await _memory_handles(s, "target", "control") == {"control"}


@pytest.mark.parametrize("when", ["before_the_sweep", "enriched_after_the_sweep"])
async def test_contact_linked_to_an_erased_email_gets_no_first_key(sessions, when):
    """No request names the handle yet, so only the email tombstone can refuse."""
    async with sessions() as s:
        owner = await _owner(s, "first")
        if when == "before_the_sweep":
            await _visitor(s, owner[1].site_id, "target")
        await _erase_by_email_only(s, "target@example.com")
        if when == "enriched_after_the_sweep":
            await ge.run_graph_erasure_sweep()
            # A site other than the engaging one, to prove the check is not scoped.
            _, elsewhere, _ = await _owner(s, "elsewhere")
            await _visitor(s, elsewhere.site_id, "@Target", email="target@example.com")
        await _visitor(s, owner[1].site_id, "control")
        target = await _draft(s, owner, "target")
        control = await _draft(s, owner, "control")
        for draft in (target, control):
            assert await _reply(s, draft)
        assert await _contact_keys(s, target) == [None]
        assert all(await _contact_keys(s, control))
        assert await _memory_handles(s, "target", "control") == {"control"}


async def test_a_shared_handle_is_erased_for_everyone_behind_it(sessions):
    async with sessions() as s:
        owner = await _owner(s, "shared")
        for email in ("target@example.com", "colleague@example.com"):
            await _visitor(s, owner[1].site_id, "company", email=email)
        draft = await _draft(s, owner, "company")
        assert await _reply(s, draft)
        assert all(await _contact_keys(s, draft))
        await _erase_by_email_only(s, "target@example.com")
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        assert await _reply(s, draft)
        assert await _contact_keys(s, draft) == [None, None]


async def test_repoll_does_not_backfill_a_historical_row(sessions, monkeypatch):
    async with sessions() as s:
        draft = await _draft(s, await _owner(s, "nobf"), "someone")
        snap = dict(outcome_type="metrics_snapshot", platform_ref="2026-08-17",
                    platform_comment_id="c")
        monkeypatch.setattr(settings, "engage_memory_enabled", False)
        await _reply(s, draft, counts={"like_count": 1}, **snap)
        monkeypatch.setattr(settings, "engage_memory_enabled", True)
        await _reply(s, draft, counts={"like_count": 9}, **snap)
        row = (await s.execute(select(EngageOutcome))).scalar_one()
        assert (row.like_count, row.contact_bidx) == (9, None)


# ─────────────────────────── write gates (AC-6 / AC-7) ───────────────────────────


async def test_inbound_reply_body_not_persisted(sessions, monkeypatch, caplog):
    """The real reply sweep is handed a body; it must reach no table and no log."""
    sentinel = "PRIVATE-BODY-SENTINEL"
    async with sessions() as s:
        owner = await _owner(s, "f5")
        await _visitor(s, owner[1].site_id, "someone")
        draft = await _draft(s, owner, "someone")
        with capture_logs() as logs:
            await _observe(s, monkeypatch, [draft], body=sentinel)
        assert "engage_outcome_sweep_done" in {e["event"] for e in logs}
        assert sentinel not in str(logs) and sentinel not in caplog.text
        for table in Base.metadata.tables:
            rows = (await s.execute(text(f'SELECT t::text FROM "{table}" t'))).scalars()
            dumped = list(rows)
            assert not any(sentinel in r for r in dumped), table
            if table in ("engage_contact_memory", "engage_outcomes"):
                assert dumped, f"{table} is empty — the check would be vacuous"
                # Nor the handle or address in the clear.
                assert not any("someone" in r for r in dumped)


@pytest.mark.parametrize("key", ["", "not-a-fernet-key"])
async def test_no_memory_is_written_when_the_handle_cannot_be_encrypted(
    sessions, monkeypatch, key
):
    """encrypt_pii hands the plaintext back when its key is missing or malformed."""
    async with sessions() as s:
        owner = await _owner(s, "nokey")
        await _visitor(s, owner[1].site_id, "someone")
        draft = await _draft(s, owner, "someone")
        monkeypatch.setattr(settings, "pii_hmac_key", "still-set")
        monkeypatch.setattr(settings, "pii_encryption_key", key)
        monkeypatch.setattr(settings, "encryption_key", key)
        monkeypatch.setattr(pii_crypto, "_fernet", None)
        assert await _reply(s, draft) is True, "the outcome itself is still recorded"
        rows = (await s.execute(select(EngageContactMemory.handle_ciphertext))).scalars()
        assert list(rows) == []


async def _accrues(s, tag: str, prepare) -> set[str]:
    """Run `prepare(site_id, email)` for the blocked contact next to an identical
    control; return whose memory was written."""
    owner = await _owner(s, tag)
    site_id = owner[1].site_id
    await _visitor(s, site_id, "control")
    await prepare(site_id)
    await s.commit()
    for handle in ("blocked", "control"):
        assert await _reply(s, await _draft(s, owner, handle)), "outcome is ungated"
    await s.commit()
    return await _memory_handles(s, "blocked", "control")


async def test_memory_write_gates_do_not_resolve_and_suppression(sessions):
    async with sessions() as s:

        async def held(site_id):
            await _visitor(s, site_id, "blocked", do_not_resolve=True)

        assert await _accrues(s, "f6a", held) == {"control"}

    async with sessions() as s:

        async def suppressed(site_id):
            await _visitor(s, site_id, "blocked", email="other@example.com")
            s.add(
                SuppressionEntry(
                    email_hash=email_hash("other@example.com"), scope="do_not_email"
                )
            )

        assert await _accrues(s, "f6b", suppressed) == {"control"}


async def test_erased_scope_blocks_memory_accrual(sessions):
    async with sessions() as s:

        async def erased(site_id):
            await _visitor(s, site_id, "blocked")
            s.add(
                SuppressionEntry(
                    email_hash=email_hash("blocked@example.com"), scope="erased"
                )
            )

        assert await _accrues(s, "f6c", erased) == {"control"}


async def test_unlinkable_contact_fails_closed(sessions):
    async with sessions() as s:

        async def nothing(site_id):
            return None

        assert await _accrues(s, "f6d", nothing) == {"control"}


async def test_ambiguous_handle_fails_closed(sessions):
    async with sessions() as s:

        async def two_visitors(site_id):
            await _visitor(s, site_id, "blocked", email="one@example.com")
            await _visitor(s, site_id, "blocked", email="two@example.com")

        assert await _accrues(s, "f6e", two_visitors) == {"control"}


async def test_memory_failure_never_costs_the_outcome_row(sessions, monkeypatch):
    async def boom(*a, **k):
        await a[0].execute(text("SELECT 1/0"))  # genuinely aborts the transaction

    monkeypatch.setattr(engage_memory, "is_email_suppressed_any", boom)
    async with sessions() as s:
        owner = await _owner(s, "fail")
        await _visitor(s, owner[1].site_id, "someone")
        assert await _reply(s, await _draft(s, owner, "someone")) is True
        await s.commit()
        assert len((await s.execute(select(EngageOutcome))).scalars().all()) == 1
        assert not await _memory_handles(s, "someone")


async def test_replayed_event_does_not_inflate_the_count(sessions):
    async with sessions() as s:
        owner = await _owner(s, "count")
        await _visitor(s, owner[1].site_id, "someone")
        draft = await _draft(s, owner, "someone")
        for ref in ("a", "a", "b"):
            await _reply(s, draft, platform_ref=ref)
        row = (await s.execute(select(EngageContactMemory))).scalar_one()
        await s.refresh(row)
        assert row.observation_count == 2


async def test_site_delete_leaves_no_contact_key(sessions, test_client):
    async with sessions() as s:
        owner, *_ = await _two_contacts(s, "sitedel")
    app.dependency_overrides[get_current_user] = lambda: owner[0]
    resp = await test_client.delete(f"/api/v1/sites/{owner[1].site_id}")
    assert resp.status_code == 204, resp.text
    async with sessions() as s:
        assert not (await s.execute(select(EngageContactMemory))).scalars().all()
        rows = (await s.execute(select(EngageOutcome))).scalars().all()
        assert len(rows) == 2 and all(r.contact_bidx is None for r in rows)


# ───────────────────────────── track record (AC-8) ─────────────────────────────


async def _seed_track_record(s: AsyncSession):
    owner = await _owner(s, "f7")
    for i in range(3):
        draft = await _draft(s, owner, f"contact{i}")
        if i < 2:
            await _reply(s, draft)
        else:  # measured, but likes alone are never positive
            await _reply(
                s, draft, outcome_type="metrics_snapshot", platform_ref="2026-08-17",
                platform_comment_id="c", counts={"like_count": 50},
            )
    visit = await _draft(s, owner, "contact0", strategy="conversational")
    await _reply(s, visit, outcome_type="attributed_visit")
    await _draft(s, owner, "silent", strategy="thought_provoking")
    # Noise that must not count: another site, and a row with no site at all.
    await _reply(s, await _draft(s, await _owner(s, "f7x"), "contact9"))
    orphan = await _draft(s, owner, "contact8")
    orphan.site_id = None
    await _reply(s, orphan)
    await s.commit()
    return owner


async def test_site_playbook_track_record_matches_seeded_outcomes(sessions):
    async with sessions() as s:
        owner = await _seed_track_record(s)
        stats = {
            p.strategy: p for p in await compute_track_record(s, owner[1].site_id)
        }
    direct = stats["direct"]
    assert (direct.sends, direct.replies_back, direct.positive_outcomes) == (3, 2, 2)
    assert (direct.sample_size, direct.positive_contacts) == (3, 2)
    assert direct.positive_rate == pytest.approx(2 / 3)
    # Strategy is recovered from the draft: the ingest producer does not pass one.
    assert stats["conversational"].positive_outcomes == 1
    # Sent, nothing measured: visible, but no rate is claimed.
    silent = stats["thought_provoking"]
    assert (silent.sends, silent.sample_size, silent.positive_rate) == (1, 0, None)


async def test_distinct_contact_positive_rate(sessions):
    async with sessions() as s:
        owner = await _owner(s, "f7c")
        chatty = await _draft(s, owner, "chatty")
        for _ in range(5):
            await _reply(s, chatty)
        [stats] = await compute_track_record(s, owner[1].site_id)
        assert stats.positive_outcomes == 5
        assert (stats.sample_size, stats.positive_contacts) == (1, 1)
        # Any number of unknown contacts adds one to the denominator, no more.
        settings.engage_memory_enabled = False  # restored by the fixture's monkeypatch
        for _ in range(4):
            await _reply(s, chatty)
        [stats] = await compute_track_record(s, owner[1].site_id)
        assert (stats.sample_size, stats.positive_rate) == (2, 0.5)


async def test_track_record_endpoint_is_mounted_and_tenant_scoped(
    sessions, test_client, monkeypatch
):
    monkeypatch.setattr(settings, "engage_outcome_capture_enabled", True)
    async with sessions() as s:
        owner = await _seed_track_record(s)
        foreign = await _owner(s, "f7b_foreign")
        await s.commit()
    app.dependency_overrides[get_current_user] = lambda: owner[0]
    resp = await test_client.get(f"/api/v1/engagement/{owner[1].site_id}/track-record")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["capture_enabled"] is True
    assert body["min_sample_size"] == OUTCOME_SAMPLE_FLOOR
    direct = next(p for p in body["playbooks"] if p["strategy"] == "direct")
    assert (direct["label"], direct["sample_size"]) == ("Direct & Concise", 3)
    # No contact key or anonymity parameter reaches the browser.
    assert "bidx" not in resp.text and "contributing" not in resp.text

    for site_id in (foreign[1].site_id, "does-not-exist"):
        resp = await test_client.get(f"/api/v1/engagement/{site_id}/track-record")
        assert resp.status_code == 404


# ───────────────────────────── flag-OFF controls ─────────────────────────────


class TestFlagOff:
    async def test_memory_writes_are_no_ops(self, sessions, monkeypatch):
        monkeypatch.setattr(settings, "engage_memory_enabled", False)
        async with sessions() as s:
            owner = await _owner(s, "f11")
            await _visitor(s, owner[1].site_id, "someone")
            assert await _reply(s, await _draft(s, owner, "someone")) is True
            await s.commit()
            assert not (await s.execute(select(EngageContactMemory))).scalars().all()
            row = (await s.execute(select(EngageOutcome))).scalar_one()
            assert row.contact_bidx is None

    def test_flags_default_off(self):
        fields = type(settings).model_fields
        assert fields["engage_memory_enabled"].default is False
        assert fields["engage_benchmark_enabled"].default is False
