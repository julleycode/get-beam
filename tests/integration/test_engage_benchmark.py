"""Cross-tenant reply-strategy aggregate: consent, k-anonymity floor, no trace."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import apps.api.main  # noqa: F401 — registers every ORM model
from apps.api.config import settings
from apps.api.models.draft import Draft, DraftStatus, DraftType
from apps.api.models.engage_benchmark import EngageBenchmark
from apps.api.models.engage_outcome import record_outcome
from apps.api.models.site import Site
from apps.api.models.social_account import Platform
from apps.api.models.user import User
from apps.api.services import engage_benchmark as bench
from apps.api.services.campaign_benchmark import normalize_category

pytestmark = pytest.mark.integration

CONSENT = {"engage_learning_contribution_enabled": True}


@pytest_asyncio.fixture(autouse=True)
async def _benchmark_on(test_engine, monkeypatch):
    monkeypatch.setattr(settings, "engage_benchmark_enabled", True)
    monkeypatch.setattr(
        bench,
        "async_session",
        async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False),
    )


async def _user(db) -> uuid.UUID:
    user = User(id=uuid.uuid4(), email=f"u-{uuid.uuid4().hex}@test.com")
    db.add(user)
    await db.flush()
    return user.id


async def _site(db, *, owner=None, category="saas", sent_days_ago=1, **flags) -> str:
    """One site with one sent "direct" reply that got one reply back."""
    owner = owner or await _user(db)
    site_id = f"bench_{uuid.uuid4().hex[:10]}"
    db.add(
        Site(
            site_id=site_id,
            user_id=owner,
            name=site_id,
            url="https://b.example.com",
            category=category,
            **flags,
        )
    )
    await db.flush()
    draft = Draft(
        id=uuid.uuid4(),
        user_id=owner,
        type=DraftType.comment,
        platform=Platform.twitter,
        ai_content="hi",
        status=DraftStatus.sent,
        strategy="direct",
        site_id=site_id,
        sent_at=datetime.now(timezone.utc) - timedelta(days=sent_days_ago),
    )
    db.add(draft)
    await db.flush()
    await record_outcome(
        db,
        draft_id=draft.id,
        site_id=site_id,
        outcome_type="reply_received",
        contact_bidx=uuid.uuid4().hex,
    )
    await db.commit()
    return site_id


async def _rows(db) -> list[tuple]:
    await db.commit()
    return [
        tuple(r)
        for r in await db.execute(
            select(
                EngageBenchmark.category_normalized,
                EngageBenchmark.strategy,
                EngageBenchmark.contributing_site_count,
                EngageBenchmark.sends,
                EngageBenchmark.replies,
                EngageBenchmark.contacts,
                EngageBenchmark.positive_contacts,
            )
        )
    ]


def _pooled(n: int) -> list[tuple]:
    return [(normalize_category("saas"), "direct", n, n, n, n, n)]


async def test_engage_sharing_requires_own_flag_not_coop_or_benchmark_flags(test_db):
    others = [
        await _site(
            test_db, contribution_enabled=True, benchmark_contribution_enabled=True
        )
        for _ in range(6)
    ]
    assert await bench.aggregate_engage_benchmarks() == 0
    assert await _rows(test_db) == []

    await test_db.execute(update(Site).where(Site.site_id.in_(others)).values(**CONSENT))
    await test_db.commit()
    assert await bench.aggregate_engage_benchmarks() == 1
    assert await _rows(test_db) == _pooled(6)


async def test_engage_benchmark_k_floor_writes_no_row_below_5(test_db):
    for _ in range(4):
        await _site(test_db, **CONSENT)
    # None of these may lift the count to five.
    await _site(test_db, category="ecommerce", **CONSENT)
    await _site(test_db, sent_days_ago=30, **CONSENT)
    await _site(test_db)
    await bench.aggregate_engage_benchmarks()
    assert await _rows(test_db) == []

    await _site(test_db, **CONSENT)
    await bench.aggregate_engage_benchmarks()
    assert await _rows(test_db) == _pooled(5)


async def test_k_floor_counts_accounts_not_sites(test_db):
    owner = await _user(test_db)
    for _ in range(5):
        await _site(test_db, owner=owner, **CONSENT)
    await bench.aggregate_engage_benchmarks()
    assert await _rows(test_db) == []

    for _ in range(4):
        await _site(test_db, **CONSENT)
    await bench.aggregate_engage_benchmarks()
    assert await _rows(test_db) == _pooled(9)


async def test_opting_out_removes_the_current_row_on_the_next_run(test_db):
    sites = [await _site(test_db, **CONSENT) for _ in range(5)]
    await bench.aggregate_engage_benchmarks()
    await bench.aggregate_engage_benchmarks()
    assert await _rows(test_db) == _pooled(5)

    await test_db.execute(
        update(Site)
        .where(Site.site_id == sites[0])
        .values(engage_learning_contribution_enabled=False)
    )
    await test_db.commit()
    await bench.aggregate_engage_benchmarks()
    assert await _rows(test_db) == []


async def test_engage_benchmark_writes_nothing_when_flag_off(test_db, monkeypatch):
    for _ in range(5):
        await _site(test_db, **CONSENT)
    monkeypatch.setattr(settings, "engage_benchmark_enabled", False)
    assert await bench.aggregate_engage_benchmarks() == 0
    assert await _rows(test_db) == []


async def test_engage_benchmark_job_registered_only_when_the_flag_is_on(monkeypatch):
    from apscheduler.schedulers.asyncio import AsyncIOScheduler

    from apps.api.jobs import scheduler as sched_mod

    for enabled in (True, False):
        monkeypatch.setattr(settings, "engage_benchmark_enabled", enabled)
        sched = AsyncIOScheduler()
        monkeypatch.setattr(sched_mod, "scheduler", sched)
        sched_mod.start_scheduler()
        try:
            job = sched.get_job("engage_benchmark_aggregate")
            assert (job is not None) is enabled
        finally:
            sched.shutdown(wait=False)
