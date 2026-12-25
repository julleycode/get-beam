"""Contact memory against real Postgres: who gets remembered, and that erasure works.

Every test runs with the flag ON unless it says otherwise, and seeds memory through
the production write path, so a key mismatch between writing and erasing fails here.
"""

import asyncio
import importlib
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
import structlog
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import apps.api.main  # noqa: F401 — registers every ORM model
from apps.api.config import settings
from apps.api.models.draft import Draft, DraftStatus, DraftType
from apps.api.models.engage_contact_memory import EngageContactMemory
from apps.api.models.engage_outcome import EngageOutcome, record_outcome
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.erasure_request import ErasureRequest
from apps.api.models.post import Post
from apps.api.models.site import Site
from apps.api.models.social_account import Platform, SocialAccount
from apps.api.models.suppression import SuppressionEntry
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.models.visitor_email import VisitorEmail
from apps.api.services import engage_memory, pii_crypto
from apps.api.services import graph_erasure as ge
from apps.api.services.engage_memory import (
    contact_for_draft,
    contact_key,
    record_engage_outcome,
)
from apps.api.services.engage_track_record import compute_track_record
from apps.api.services.pii_crypto import decrypt_pii, email_hash

pytestmark = pytest.mark.integration

MIGRATION = importlib.import_module(
    "apps.api.migrations.versions.b3d9e6a2f174_add_engage_memory"
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


@pytest_asyncio.fixture(autouse=True)
async def _memory_on(test_engine, monkeypatch):
    monkeypatch.setattr(settings, "engage_memory_enabled", True)
    monkeypatch.setattr(settings, "engage_outcome_capture_enabled", True)
    monkeypatch.setattr(ge.settings, "graph_erasure_sweep_enabled", True)
    monkeypatch.setattr(
        ge,
        "async_session",
        async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False),
    )


async def _site(db, user_id: uuid.UUID | None = None) -> Site:
    if user_id is None:
        user = User(id=uuid.uuid4(), email=f"u-{uuid.uuid4().hex}@test.com")
        db.add(user)
        await db.flush()
        user_id = user.id
    site = Site(
        site_id=f"mem_{uuid.uuid4().hex[:10]}",
        user_id=user_id,
        name="Memory",
        url="https://memory.example.com",
    )
    db.add(site)
    await db.commit()
    return site


async def _contact(db, site_id: str, handle: str, *, email: str | None = "", held=False):
    """A visitor whose enrichment profile carries the handle. email=None: no email."""
    vid = f"v_{uuid.uuid4().hex[:12]}"
    email = f"{handle.strip('@').lower()}@example.com" if email == "" else email
    now = _now().replace(tzinfo=None)
    db.add_all(
        [
            Visitor(
                site_id=site_id,
                visitor_id=vid,
                first_seen=now,
                last_seen=now,
                do_not_resolve=held,
            ),
            IdentifiedVisitor(site_id=site_id, visitor_id=vid, email=email),
            EnrichmentProfile(site_id=site_id, visitor_id=vid, twitter_handle=handle),
        ]
    )
    await db.commit()
    return vid


def _suppressed(email: str, scope: str) -> SuppressionEntry:
    return SuppressionEntry(email_hash=email_hash(email), scope=scope, reason="test")


async def _remember(db, site_id: str, handle: str, **kw) -> bool:
    wrote = await record_engage_outcome(
        db,
        site_id=site_id,
        platform=kw.pop("platform", Platform.twitter),
        author_identifier=handle,
        fact_kind=kw.pop("fact_kind", "reply_received"),
        **kw,
    )
    await db.commit()
    return wrote


async def _memory(db, site_id: str) -> list[EngageContactMemory]:
    await db.commit()
    return list(
        (
            await db.execute(
                select(EngageContactMemory)
                .where(EngageContactMemory.site_id == site_id)
                .execution_options(populate_existing=True)
            )
        ).scalars()
    )


async def _account(db, site: Site) -> SocialAccount:
    account = SocialAccount(
        id=uuid.uuid4(),
        user_id=site.user_id,
        platform=Platform.twitter,
        platform_user_id=uuid.uuid4().hex,
        username="owner",
        access_token="x",
    )
    db.add(account)
    await db.flush()
    return account


async def _sent_draft(db, site: Site, account, author: str, strategy: str) -> Draft:
    post = Post(
        id=uuid.uuid4(),
        social_account_id=account.id,
        platform=Platform.twitter,
        platform_post_id=uuid.uuid4().hex,
        author_name=author,
        author_username=author,
        content="original",
        posted_at=_now(),
    )
    db.add(post)
    await db.flush()
    draft = Draft(
        id=uuid.uuid4(),
        user_id=site.user_id,
        type=DraftType.comment,
        post_id=post.id,
        platform=Platform.twitter,
        ai_content="hi",
        status=DraftStatus.sent,
        strategy=strategy,
        site_id=site.site_id,
        sent_at=_now(),
    )
    db.add(draft)
    await db.commit()
    return draft


async def _outcome(db, draft: Draft, outcome_type: str, ref: str, **kw) -> None:
    contact = await contact_for_draft(db, draft.id)
    assert await record_outcome(
        db,
        draft_id=draft.id,
        site_id=draft.site_id,
        outcome_type=outcome_type,
        platform_ref=ref,
        contact_bidx=contact.bidx if contact else None,
        observed_at=_now(),
        **kw,
    )
    await db.commit()


# ── Writing ──


async def test_memory_counts_outcomes_and_stores_the_handle_encrypted(test_db):
    site = await _site(test_db)
    await _contact(test_db, site.site_id, "@JaneDoe")
    assert await _remember(test_db, site.site_id, "janedoe")
    assert await _remember(test_db, site.site_id, "JaneDoe")
    assert await _remember(test_db, site.site_id, "janedoe", fact_kind="attributed_visit")

    rows = {r.fact_kind: r for r in await _memory(test_db, site.site_id)}
    assert rows["reply_received"].fact_count == 2
    assert rows["attributed_visit"].fact_count == 1
    row = rows["reply_received"]
    assert "janedoe" not in row.handle_ciphertext.lower()
    assert decrypt_pii(row.handle_ciphertext) == "janedoe"
    assert row.email_bidx == email_hash("janedoe@example.com")


async def test_memory_write_gates_do_not_resolve_and_suppression(test_db):
    site = await _site(test_db)
    await _contact(test_db, site.site_id, "allowed")
    await _contact(test_db, site.site_id, "held", held=True)
    await _contact(test_db, site.site_id, "optedout")
    test_db.add(_suppressed("optedout@example.com", "do_not_email"))
    await test_db.commit()

    with structlog.testing.capture_logs() as logs:
        assert await _remember(test_db, site.site_id, "allowed") is True
        assert await _remember(test_db, site.site_id, "held") is False
        assert await _remember(test_db, site.site_id, "optedout") is False
    assert [r.author_bidx for r in await _memory(test_db, site.site_id)] == [
        contact_key(Platform.twitter, "allowed")
    ]
    assert logs == []


async def test_erased_scope_blocks_memory_accrual(test_db):
    site = await _site(test_db)
    await _contact(test_db, site.site_id, "gone")
    assert await _remember(test_db, site.site_id, "gone") is True
    test_db.add(_suppressed("gone@example.com", "erased"))
    await test_db.commit()
    assert await _remember(test_db, site.site_id, "gone") is False
    assert (await _memory(test_db, site.site_id))[0].fact_count == 1


async def test_unlinkable_contact_fails_closed(test_db):
    site, other = await _site(test_db), await _site(test_db)
    await _contact(test_db, site.site_id, "noemail", email=None)
    await _contact(test_db, site.site_id, "shared", email="a@example.com")
    await _contact(test_db, site.site_id, "@Shared", email="b@example.com")
    await _contact(test_db, other.site_id, "elsewhere")
    for handle in ("unknown", "noemail", "shared", "elsewhere"):
        assert await _remember(test_db, site.site_id, handle) is False, handle
    assert (
        await _remember(test_db, site.site_id, "noemail", platform=Platform.linkedin)
        is False
    )
    assert await _memory(test_db, site.site_id) == []


async def test_memory_writes_are_noop_when_flag_off(test_db, monkeypatch):
    site = await _site(test_db)
    await _contact(test_db, site.site_id, "someone")
    draft = await _sent_draft(
        test_db, site, await _account(test_db, site), "someone", "direct"
    )
    monkeypatch.setattr(settings, "engage_memory_enabled", False)
    assert await _remember(test_db, site.site_id, "someone") is False
    assert await contact_for_draft(test_db, draft.id) is None
    monkeypatch.setattr(settings, "engage_memory_enabled", True)
    assert await _remember(test_db, site.site_id, "someone") is True
    assert await contact_for_draft(test_db, draft.id) is not None


async def test_a_failed_memory_write_keeps_the_outcome_row(test_db, monkeypatch):
    site = await _site(test_db)
    await _contact(test_db, site.site_id, "breaks")
    draft = await _sent_draft(
        test_db, site, await _account(test_db, site), "breaks", "direct"
    )

    async def _boom(db, email):
        await db.execute(text("SELECT 1 / 0"))

    monkeypatch.setattr(engage_memory, "_visitor_do_not_resolve", _boom)
    assert await record_outcome(
        test_db, draft_id=draft.id, site_id=site.site_id, outcome_type="reply_received"
    )
    assert await _remember(test_db, site.site_id, "breaks") is False
    await test_db.commit()
    kept = await test_db.execute(
        select(EngageOutcome.id).where(EngageOutcome.draft_id == draft.id)
    )
    assert len(kept.all()) == 1


# ── Production callers ──


async def test_inbound_reply_body_not_persisted(test_db, monkeypatch):
    """Runs the real reply sweep, then looks for the reply's text in every column."""
    from apps.api.services import platforms, sync
    from apps.api.services.engage_outcome_sweep import run_engage_outcome_sweep

    sentinel = "PRIVATE-REPLY-BODY-7f3a"
    site = await _site(test_db)
    await _contact(test_db, site.site_id, "replier")
    draft = await _sent_draft(
        test_db, site, await _account(test_db, site), "replier", "direct"
    )
    draft.platform_comment_id = "ours-1"
    await test_db.commit()

    class _Service:
        async def fetch_reply_mentions(self, token, *, limit=50):
            return [
                {
                    "id": "theirs-1",
                    "author_id": "555",
                    "text": sentinel,
                    "referenced_tweets": [{"type": "replied_to", "id": "ours-1"}],
                }
            ]

    async def _token(db, account):
        return "token"

    monkeypatch.setattr(platforms, "get_platform_service", lambda platform: _Service())
    monkeypatch.setattr(sync, "_get_fresh_token", _token)
    await run_engage_outcome_sweep(test_db)
    await run_engage_outcome_sweep(test_db)

    # The second sweep saw the same reply and must not count it again.
    (row,) = await _memory(test_db, site.site_id)
    assert (row.fact_kind, row.fact_count) == ("reply_received", 1)
    outcome = (
        await test_db.execute(
            select(EngageOutcome).where(EngageOutcome.draft_id == draft.id)
        )
    ).scalar_one()
    assert outcome.contact_bidx == row.author_bidx

    tables = (
        await test_db.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
            )
        )
    ).scalars().all()
    for table in tables:
        hits = await test_db.execute(
            text(f'SELECT count(*) FROM "{table}" t WHERE t::text LIKE :needle'),
            {"needle": f"%{sentinel}%"},
        )
        assert hits.scalar_one() == 0, table


async def test_tagged_visit_is_remembered_through_ingest(
    test_client, test_db, monkeypatch
):
    from apps.api.models.engagement_attribution import EngagementAttribution

    # The shared Redis client may be bound to an earlier test's closed event loop.
    monkeypatch.setattr("apps.api.services.redis_client._client", None)
    site = await _site(test_db)
    await _contact(test_db, site.site_id, "clicker")
    draft = await _sent_draft(
        test_db, site, await _account(test_db, site), "clicker", "direct"
    )
    tag = f"beam_{uuid.uuid4().hex[:10]}"
    test_db.add(
        EngagementAttribution(
            site_id=site.site_id,
            user_id=site.user_id,
            draft_id=draft.id,
            platform="twitter",
            engagement_type="comment",
            utm_tag=tag,
            engaged_at=_now().replace(tzinfo=None),
        )
    )
    await test_db.commit()
    resp = await test_client.post(
        "/api/v1/events/ingest",
        json={
            "site_id": site.site_id,
            "visitor_id": "v_tagged",
            "events": [
                {
                    "type": "pageview",
                    "url": f"https://memory.example.com/?utm_source={tag}",
                    "utm": {"source": tag},
                    "ts": _now().isoformat(),
                }
            ],
        },
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "Chrome/120.0.0.0 Safari/537.36"
        },
    )
    assert resp.status_code == 204, resp.text
    (row,) = await _memory(test_db, site.site_id)
    assert row.fact_kind == "attributed_visit"


# ── Erasure ──


@pytest_asyncio.fixture
async def erasable(test_db):
    """Two tenants remember "target" and "bystander"; each contact has an outcome."""
    sites = [await _site(test_db), await _site(test_db)]
    visitor = None
    for site in sites:
        account = await _account(test_db, site)
        for handle in ("target", "bystander"):
            vid = await _contact(test_db, site.site_id, handle)
            if visitor is None:
                visitor = vid
            assert await _remember(test_db, site.site_id, handle)
            draft = await _sent_draft(test_db, site, account, handle, "direct")
            await _outcome(test_db, draft, "reply_received", handle, strategy="direct")
    return sites, visitor


async def _handles_left(db, sites) -> list[list[str]]:
    return [
        sorted(decrypt_pii(r.handle_ciphertext) for r in await _memory(db, s.site_id))
        for s in sites
    ]


async def _outcomes(db, sites) -> list[tuple]:
    await db.commit()
    return sorted(
        (
            await db.execute(
                select(
                    EngageOutcome.platform_ref,
                    EngageOutcome.contact_bidx,
                    EngageOutcome.strategy,
                    EngageOutcome.outcome_type,
                ).where(EngageOutcome.site_id.in_([s.site_id for s in sites]))
            )
        ).all(),
        key=str,
    )


async def test_erasure_sweep_deletes_engage_memory(test_db, erasable):
    sites, visitor = erasable
    assert await _handles_left(test_db, sites) == [["bystander", "target"]] * 2
    await ge.enqueue_erasure(test_db, site_id=sites[0].site_id, visitor_id=visitor)
    await test_db.commit()
    await ge.run_graph_erasure_sweep()
    assert await _handles_left(test_db, sites) == [["bystander"]] * 2


async def test_erasure_unlinks_engage_outcomes_contact_bidx(test_db, erasable):
    sites, visitor = erasable
    await ge.enqueue_erasure(test_db, site_id=sites[0].site_id, visitor_id=visitor)
    await test_db.commit()
    await ge.run_graph_erasure_sweep()
    kept = contact_key(Platform.twitter, "bystander")
    assert await _outcomes(test_db, sites) == sorted(
        [
            ("bystander", kept, "direct", "reply_received"),
            ("target", None, "direct", "reply_received"),
        ]
        * 2,
        key=str,
    )


async def test_erasure_sweep_never_logs_unknown_target(test_db, erasable):
    sites, visitor = erasable
    req = await ge.enqueue_erasure(
        test_db, site_id=sites[0].site_id, visitor_id=visitor
    )
    req_id = req.id
    await test_db.commit()
    with structlog.testing.capture_logs() as logs:
        await ge.run_graph_erasure_sweep()
    assert "erasure_unknown_target" not in [entry["event"] for entry in logs]
    assert "target" not in {str(v) for entry in logs for v in entry.values()}
    assert (
        await test_db.execute(
            select(ErasureRequest.status).where(ErasureRequest.id == req_id)
        )
    ).scalar_one() == "done"
    assert await _handles_left(test_db, sites) == [["bystander"]] * 2


async def test_erasure_matches_via_enqueue_collected_author_bidx(
    test_db, test_client, erasable
):
    """Through the real endpoint, which deletes the enrichment row before the sweep."""
    from apps.api.dependencies import get_current_user
    from apps.api.main import app

    sites, visitor = erasable
    owner = await test_db.get(User, sites[0].user_id)
    app.dependency_overrides[get_current_user] = lambda: owner
    try:
        resp = await test_client.delete(
            f"/api/v1/visitors/{sites[0].site_id}/{visitor}/data"
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert resp.status_code == 200, resp.text
    await test_db.commit()
    request = (
        await test_db.execute(
            select(ErasureRequest).where(ErasureRequest.visitor_id == visitor)
        )
    ).scalar_one()
    assert request.author_bidx_list == [contact_key(Platform.twitter, "target")]
    await ge.run_graph_erasure_sweep()
    assert await _handles_left(test_db, sites) == [["bystander"]] * 2


async def test_erasure_deletes_memory_for_author_bidx_only_request(test_db, erasable):
    sites, _ = erasable
    test_db.add(
        ErasureRequest(
            requesting_site_id=sites[0].site_id,
            visitor_id="v_social_only",
            author_bidx_list=[contact_key(Platform.twitter, "target")],
            targets=list(ge.ERASURE_TARGETS),
            status="pending",
            attempts=0,
        )
    )
    await test_db.commit()
    await ge.run_graph_erasure_sweep()
    assert await _handles_left(test_db, sites) == [["bystander"]] * 2


async def test_pending_request_backfill_erases_memory_and_unlinks_outcomes(
    test_db, erasable
):
    """A request queued before the deploy names only the two old targets."""
    sites, visitor = erasable
    req = await ge.enqueue_erasure(
        test_db, site_id=sites[0].site_id, visitor_id=visitor
    )
    req.targets = ["beam_identity_graph", "identity_signals"]
    finished = ErasureRequest(
        requesting_site_id=sites[0].site_id,
        visitor_id="v_done",
        targets=["beam_identity_graph"],
        status="done",
        attempts=1,
    )
    test_db.add(finished)
    await test_db.commit()
    for _ in range(2):
        await test_db.execute(text(MIGRATION.BACKFILL_OPEN_REQUESTS))
    await test_db.commit()
    await test_db.refresh(req)
    await test_db.refresh(finished)
    assert req.targets == list(ge.ERASURE_TARGETS)
    assert finished.targets == ["beam_identity_graph"]

    await ge.run_graph_erasure_sweep()
    assert await _handles_left(test_db, sites) == [["bystander"]] * 2
    assert [o[1] for o in await _outcomes(test_db, sites) if o[0] == "target"] == [None] * 2


async def test_erased_contact_is_never_keyed_again(test_db, erasable):
    sites, visitor = erasable
    await ge.enqueue_erasure(test_db, site_id=sites[0].site_id, visitor_id=visitor)
    await test_db.commit()
    await ge.run_graph_erasure_sweep()

    account = await _account(test_db, sites[1])
    draft = await _sent_draft(test_db, sites[1], account, "Target", "direct")
    assert await contact_for_draft(test_db, draft.id) is None
    assert await _remember(test_db, sites[1].site_id, "target") is False
    assert await _handles_left(test_db, sites) == [["bystander"]] * 2


async def test_site_delete_clears_memory_and_outcome_keys(test_db, test_client, erasable):
    from apps.api.dependencies import get_current_user
    from apps.api.main import app

    sites, _ = erasable
    owner = await test_db.get(User, sites[0].user_id)
    app.dependency_overrides[get_current_user] = lambda: owner
    try:
        resp = await test_client.delete(f"/api/v1/sites/{sites[0].site_id}")
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert resp.status_code == 204, resp.text
    assert await _handles_left(test_db, sites) == [[], ["bystander", "target"]]
    keyed = await test_db.execute(
        select(EngageOutcome.site_id).where(EngageOutcome.contact_bidx.isnot(None))
    )
    assert set(keyed.scalars()) == {sites[1].site_id}


# ── Erasure that starts from an email alone ──


async def _produce(db, draft: Draft, outcome_type: str = "reply_received", ref="p") -> None:
    """What the outcome producers do, without their commit."""
    contact = await contact_for_draft(db, draft.id)
    wrote = await record_outcome(
        db,
        draft_id=draft.id,
        site_id=draft.site_id,
        outcome_type=outcome_type,
        platform_ref=ref,
        contact_bidx=contact.bidx if contact else None,
        observed_at=_now(),
        counts={"like_count": 1} if outcome_type == "metrics_snapshot" else None,
    )
    if wrote and contact and outcome_type != "metrics_snapshot":
        await record_engage_outcome(
            db,
            site_id=draft.site_id,
            platform=contact.platform,
            author_identifier=contact.handle,
            fact_kind=outcome_type,
        )


async def _keys(db, draft: Draft) -> list[str | None]:
    return list(
        (
            await db.execute(
                select(EngageOutcome.contact_bidx)
                .where(EngageOutcome.draft_id == draft.id)
                .order_by(EngageOutcome.created_at)
            )
        ).scalars()
    )


async def _erase_by_email(db, email: str) -> uuid.UUID:
    """Erase through another site, which knows the person's email but no handle."""
    site = await _site(db)
    vid = f"v_{uuid.uuid4().hex[:12]}"
    db.add(IdentifiedVisitor(site_id=site.site_id, visitor_id=vid, email=email))
    await db.commit()
    return (await ge.enqueue_erasure(db, site_id=site.site_id, visitor_id=vid)).id


async def _request(db, req_id: uuid.UUID) -> ErasureRequest:
    await db.commit()
    return await db.get(ErasureRequest, req_id, populate_existing=True)


async def _target_and_control(db) -> tuple[Site, Draft, Draft, str]:
    """Two enriched visitors, a sent draft to each, and the target's visitor id."""
    site = await _site(db)
    visitor = await _contact(db, site.site_id, "@Target")
    await _contact(db, site.site_id, "control")
    account = await _account(db, site)
    target = await _sent_draft(db, site, account, "target", "direct")
    control = await _sent_draft(db, site, account, "control", "direct")
    return site, target, control, visitor


@pytest.mark.parametrize("old_targets", [False, True])
async def test_keys_found_by_the_sweep_are_saved_on_the_request(
    test_db, erasable, old_targets
):
    """Queued without the handle key, by the previous release during a deploy. The
    sweep learns the key from memory, then deletes that memory."""
    sites, _ = erasable
    req = ErasureRequest(
        requesting_site_id=sites[0].site_id,
        visitor_id="v_gone",
        email_bidx_list=[email_hash("target@example.com")],
        targets=(
            ["beam_identity_graph", "identity_signals"]
            if old_targets
            else list(ge.ERASURE_TARGETS)
        ),
    )
    test_db.add(req)
    await test_db.commit()
    # The enrichment is erased with the visitor, so afterwards only the request can
    # say who the handle belonged to.
    await test_db.execute(
        text("DELETE FROM enrichment_profiles WHERE lower(twitter_handle) = 'target'")
    )
    await test_db.commit()
    await ge.run_graph_erasure_sweep()

    row = await _request(test_db, req.id)
    assert row.status == "done"
    assert await _handles_left(test_db, sites) == [["bystander"]] * 2
    assert [o[1] for o in await _outcomes(test_db, sites) if o[0] == "target"] == [None] * 2
    assert row.author_bidx_list == [contact_key(Platform.twitter, "target")]
    account = await _account(test_db, sites[1])
    later = await _sent_draft(test_db, sites[1], account, "target", "direct")
    assert await contact_for_draft(test_db, later.id) is None


async def test_a_failed_erasure_attempt_saves_no_keys(
    test_db, sessions, erasable, monkeypatch
):
    """Keys and deletes commit together, so a retry still finds everything."""
    sites, _ = erasable
    key = contact_key(Platform.twitter, "target")
    req_id = await _erase_by_email(test_db, "target@example.com")
    await test_db.execute(
        text("UPDATE erasure_requests SET author_bidx_list = NULL WHERE id = :i"),
        {"i": req_id},
    )
    await test_db.commit()
    real = ge._engage_outcomes_unlink_stmt
    monkeypatch.setattr(ge, "_engage_outcomes_unlink_stmt", lambda k: text("SELECT 1/0"))
    async with sessions() as db:
        assert await ge._process_claimed(db, await ge._claim_next(db)) is False
    row = await _request(test_db, req_id)
    assert (row.status, row.author_bidx_list) == ("pending", None)
    assert await _handles_left(test_db, sites) == [["bystander", "target"]] * 2

    monkeypatch.setattr(ge, "_engage_outcomes_unlink_stmt", real)
    await ge.run_graph_erasure_sweep()
    row = await _request(test_db, req_id)
    assert (row.status, row.author_bidx_list) == ("done", [key])


@pytest.mark.parametrize("address_in", ["identified_visitors", "visitor_emails"])
async def test_email_erasure_finds_the_handle_through_another_sites_enrichment(
    test_db, address_in
):
    """Only likes were seen, so there are outcome keys but no memory to look in."""
    site, target, control, visitor = await _target_and_control(test_db)
    email = "target@example.com"
    if address_in == "visitor_emails":
        email = "private@example.com"
        test_db.add(VisitorEmail(site_id=site.site_id, visitor_id=visitor, email=email))
    for draft in (target, control):
        await _produce(test_db, draft, "metrics_snapshot")
    await test_db.commit()
    assert await _memory(test_db, site.site_id) == []
    assert all(await _keys(test_db, target))

    req_id = await _erase_by_email(test_db, email)
    await ge.run_graph_erasure_sweep()
    await test_db.commit()
    assert await _keys(test_db, target) == [None]
    assert all(await _keys(test_db, control))
    row = await _request(test_db, req_id)
    assert row.author_bidx_list == [contact_key(Platform.twitter, "target")]


@pytest.mark.parametrize("when", ["before_the_sweep", "enriched_after_the_sweep"])
async def test_contact_linked_to_an_erased_email_gets_no_first_key(test_db, when):
    """No request names the handle yet, so only the email tombstone can refuse."""
    site = await _site(test_db)
    account = await _account(test_db, site)
    if when == "before_the_sweep":
        await _contact(test_db, site.site_id, "@Target")
    await _erase_by_email(test_db, "target@example.com")
    if when == "enriched_after_the_sweep":
        await ge.run_graph_erasure_sweep()
        # A site other than the one that replied: the check is not site-scoped.
        await _contact(test_db, (await _site(test_db)).site_id, "@Target")
    await _contact(test_db, site.site_id, "control")
    for handle, keyed in (("target", False), ("control", True)):
        draft = await _sent_draft(test_db, site, account, handle, "direct")
        await _produce(test_db, draft)
        await test_db.commit()
        assert [bool(k) for k in await _keys(test_db, draft)] == [keyed], handle


# ── Erasure at the same time as a producer ──


@pytest.fixture
def sessions(test_engine):
    return async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


async def _until_blocked_or_done(db, task: asyncio.Task) -> bool:
    """True once ``task`` waits for a contact lock, False if it finished first."""
    async with asyncio.timeout(20):
        while not task.done():
            waiting = await db.execute(
                text(
                    "SELECT count(*) FROM pg_locks l JOIN pg_database d "
                    "ON d.oid = l.database WHERE d.datname = current_database() "
                    "AND l.locktype = 'advisory' AND NOT l.granted"
                )
            )
            if waiting.scalar_one():
                return True
            await asyncio.sleep(0.01)
    return False


@pytest.mark.parametrize("by_email", [True, False])
async def test_sweep_waits_for_an_uncommitted_producer(
    test_db, sessions, monkeypatch, by_email
):
    """Without the wait, the sweep misses the rows and they outlive the erasure."""
    monkeypatch.setattr(ge, "_LOCK_TIMEOUT_MS", 20_000, raising=False)
    site, target, control, visitor = await _target_and_control(test_db)
    async with sessions() as producer, sessions() as watcher:
        for draft in (target, control):
            await _produce(producer, draft)
        assert all(await _keys(producer, target)), "no key to race for"
        if by_email:
            await _erase_by_email(test_db, "target@example.com")
        else:
            await ge.enqueue_erasure(
                test_db, site_id=site.site_id, visitor_id=visitor
            )
        sweep = asyncio.create_task(ge.run_graph_erasure_sweep())
        blocked = await _until_blocked_or_done(watcher, sweep)
        await producer.commit()
        await sweep

    assert await _keys(test_db, target) == [None]
    assert all(await _keys(test_db, control))
    assert await _handles_left(test_db, [site]) == [["control"]]
    assert blocked, "the sweep did not wait for the producer"


async def test_sweep_puts_a_busy_request_back_and_carries_on(
    test_db, sessions, monkeypatch
):
    """A stuck producer costs neither the attempt nor other people's erasures."""
    monkeypatch.setattr(ge, "_LOCK_TIMEOUT_MS", 50, raising=False)
    site, target, control, visitor = await _target_and_control(test_db)
    for draft in (target, control):
        await _produce(test_db, draft, ref="first")
    await test_db.commit()
    busy = await ge.enqueue_erasure(test_db, site_id=site.site_id, visitor_id=visitor)
    # Requested, but its key is not on record yet: the producer may still write.
    await test_db.execute(
        text("UPDATE erasure_requests SET author_bidx_list = NULL WHERE id = :i"),
        {"i": busy.id},
    )
    await test_db.commit()
    other = await _erase_by_email(test_db, "control@example.com")
    async with sessions() as producer:
        await engage_memory._try_hold_contact(
            producer, contact_key(Platform.twitter, "target")
        )
        assert await ge.run_graph_erasure_sweep() == 2
        row = await _request(test_db, busy.id)
        assert (row.status, row.attempts) == ("pending", 0)
        assert (await _request(test_db, other)).status == "done"
        assert await _keys(test_db, control) == [None]
        await producer.commit()
    assert await ge.run_graph_erasure_sweep() == 1
    row = await _request(test_db, busy.id)
    assert (row.status, row.attempts) == ("done", 1)
    assert await _keys(test_db, target) == [None]


@pytest.mark.parametrize("held", ["handle", "email"])
async def test_producer_never_waits_for_a_sweep(test_db, sessions, held):
    """Public ingest is a producer. While its contact is being erased it records the
    outcome at once and leaves the personal part out."""
    site, target, control, _ = await _target_and_control(test_db)
    key = (
        contact_key(Platform.twitter, "target")
        if held == "handle"
        else email_hash("target@example.com")
    )
    async with sessions() as eraser, sessions() as producer:
        await engage_memory.lock_contacts_for_erasure(eraser, [key])
        await producer.execute(text("SET lock_timeout = 1000"))  # a wait would raise
        for draft in (target, control):
            await _produce(producer, draft)
        await producer.commit()
    assert len(await _keys(test_db, target)) == 1, "the outcome itself is recorded"
    if held == "handle":
        assert await _keys(test_db, target) == [None]
    assert await _handles_left(test_db, [site]) == [["control"]]


async def test_contact_locks_are_taken_in_one_order(test_db, monkeypatch):
    """Two sweeps sharing contacts must queue up, not deadlock."""
    seen = []
    real = test_db.execute

    async def spy(stmt, *a, **k):
        seen.extend(v for v in stmt.compile().params.values() if isinstance(v, str))
        return await real(stmt, *a, **k)

    monkeypatch.setattr(test_db, "execute", spy)
    await engage_memory.lock_contacts_for_erasure(test_db, ["c", "a", "b", "a"])
    assert seen == ["a", "b", "c"]


async def test_sweep_commits_a_missing_tombstone_before_looking_up_handles(
    test_db, sessions, monkeypatch
):
    """Enqueue's tombstone is best-effort. If it failed, a producer that learns the
    handle after the sweep's lookup must still be refused."""
    site = await _site(test_db)
    draft = await _sent_draft(
        test_db, site, await _account(test_db, site), "target", "direct"
    )
    test_db.add(
        ErasureRequest(
            requesting_site_id=site.site_id,
            visitor_id="v_gone",
            email_bidx_list=[email_hash("target@example.com")],
        )
    )
    await test_db.commit()
    real = ge._author_bidxs_for_emails

    async def lookup_then_enrich(db, bidx):
        found = await real(db, bidx)
        assert found == []
        async with sessions() as producer:
            await _contact(producer, site.site_id, "target")
            await _produce(producer, draft)
            await producer.commit()
        return found

    monkeypatch.setattr(ge, "_author_bidxs_for_emails", lookup_then_enrich)
    assert await ge.run_graph_erasure_sweep() == 1
    assert await _keys(test_db, draft) == [None]


# ── Encryption ──


@pytest.mark.parametrize("key", ["", "not-a-fernet-key"])
async def test_no_memory_is_written_when_the_handle_cannot_be_encrypted(
    test_db, monkeypatch, key
):
    """encrypt_pii returns its input when the key is missing or malformed."""
    site = await _site(test_db)
    await _contact(test_db, site.site_id, "someone")
    monkeypatch.setattr(settings, "pii_hmac_key", "still-set")
    monkeypatch.setattr(settings, "pii_encryption_key", key)
    monkeypatch.setattr(settings, "encryption_key", key)
    monkeypatch.setattr(pii_crypto, "_fernet", None)
    assert await _remember(test_db, site.site_id, "someone") is False
    assert await _memory(test_db, site.site_id) == []

# ── Track record ──


async def test_site_playbook_track_record_matches_seeded_outcomes(test_db):
    site, other = await _site(test_db), await _site(test_db)
    account = await _account(test_db, site)
    direct = [
        await _sent_draft(test_db, site, account, f"c{i}", "direct") for i in range(4)
    ]
    await _outcome(test_db, direct[0], "reply_received", "r0", strategy="direct")
    await _outcome(test_db, direct[0], "attributed_visit", "a0")  # carries no strategy
    await _outcome(test_db, direct[1], "metrics_snapshot", "m1", strategy="direct")
    await _outcome(test_db, direct[2], "attributed_visit", "a2")
    await _sent_draft(test_db, site, account, "c9", "conversational")
    foreign = await _sent_draft(
        test_db, other, await _account(test_db, other), "c0", "direct"
    )
    await _outcome(test_db, foreign, "reply_received", "x", strategy="direct")

    conversational, direct_stats = await compute_track_record(test_db, site.site_id)
    assert (conversational.strategy, conversational.sends) == ("conversational", 1)
    assert (conversational.sample_n, conversational.positive_rate) == (0, 0.0)
    assert (direct_stats.sends, direct_stats.replies) == (4, 1)
    assert direct_stats.positive_outcomes == 3
    assert (direct_stats.sample_n, direct_stats.positive_contacts) == (3, 2)
    assert direct_stats.positive_rate == pytest.approx(2 / 3)
    assert await compute_track_record(
        test_db, site.site_id, since=_now() + timedelta(hours=1)
    ) == []


async def test_distinct_contact_positive_rate(test_db):
    """Five replies from one friendly account are one contact, keyed or not."""
    site = await _site(test_db)
    account = await _account(test_db, site)
    for i in range(5):
        draft = await _sent_draft(test_db, site, account, "friend", "direct")
        await _outcome(test_db, draft, "reply_received", f"r{i}", strategy="direct")
        draft = await _sent_draft(test_db, site, account, "friend", "conversational")
        await record_outcome(
            test_db, draft_id=draft.id, site_id=site.site_id, outcome_type="reply_received"
        )
    await test_db.commit()
    for stats in await compute_track_record(test_db, site.site_id):
        assert (stats.sends, stats.replies) == (5, 5)
        assert (stats.sample_n, stats.positive_contacts) == (1, 1)


async def test_track_record_endpoint_is_mounted_and_tenant_scoped(
    test_client, test_db, monkeypatch
):
    from apps.api.dependencies import get_current_user
    from apps.api.main import app

    site, other = await _site(test_db), await _site(test_db)
    draft = await _sent_draft(
        test_db, site, await _account(test_db, site), "c", "direct"
    )
    await _outcome(test_db, draft, "reply_received", "r", strategy="direct")
    url = f"/api/v1/engagement/{site.site_id}/track-record"
    owner = await test_db.get(User, site.user_id)
    stranger = await test_db.get(User, other.user_id)
    app.dependency_overrides[get_current_user] = lambda: owner
    try:
        resp = await test_client.get(url)
        assert resp.status_code == 200, resp.text
        assert resp.json() == {
            "site_id": site.site_id,
            "strategies": [
                {
                    "strategy": "direct",
                    "sends": 1,
                    "replies": 1,
                    "positive_outcomes": 1,
                    "sample_n": 1,
                    "positive_contacts": 1,
                    # One person is too few for a rate, even though they reacted.
                    "positive_rate": None,
                }
            ],
        }
        app.dependency_overrides[get_current_user] = lambda: stranger
        assert (await test_client.get(url)).status_code == 404
        app.dependency_overrides[get_current_user] = lambda: owner
        monkeypatch.setattr(settings, "engage_memory_enabled", False)
        assert (await test_client.get(url)).status_code == 404
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.mark.parametrize("learning", [True, False])
async def test_draft_generation_reads_the_track_record_only_when_learning(
    test_client, test_db, monkeypatch, learning
):
    from apps.api.dependencies import get_current_user
    from apps.api.main import app
    from apps.api.routers import drafts

    seen: list = []

    async def _spy(**kw):
        seen.append(kw["outcome_stats"])
        return "confident", ["direct"], "direct"

    async def _one_draft(**kw):
        return "a reply"

    monkeypatch.setattr(settings, "engage_outcome_learning_enabled", learning)
    monkeypatch.setattr(drafts, "determine_draft_mode", _spy)
    monkeypatch.setattr(drafts, "generate_draft", _one_draft)
    site = await _site(test_db)
    draft = await _sent_draft(
        test_db, site, await _account(test_db, site), "c", "direct"
    )
    await _outcome(test_db, draft, "reply_received", "r", strategy="direct")
    owner = await test_db.get(User, site.user_id)
    app.dependency_overrides[get_current_user] = lambda: owner
    try:
        await test_client.post(
            "/api/v1/drafts/generate", json={"post_id": str(draft.post_id)}
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    if learning:
        ((stats,),) = seen
        assert (stats.strategy, stats.sample_n, stats.positive_rate) == ("direct", 1, 1.0)
    else:
        assert seen == [None]
