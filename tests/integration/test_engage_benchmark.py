"""Cross-tenant engagement benchmark gates (engage-learning-agent Phase 2, AC-9/10).

Needs Postgres. Every "writes nothing" assertion is paired with a positive control,
because a wholly broken pipeline also writes nothing.
"""

import inspect
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from structlog.testing import capture_logs

from apps.api.config import settings
from apps.api.main import app  # noqa: F401 — mapper registry
from apps.api.models.draft import Draft, DraftStatus, DraftType
from apps.api.models.engage_benchmark import EngageBenchmark
from apps.api.models.engage_outcome import EngageOutcome
from apps.api.models.site import Site
from apps.api.models.social_account import Platform
from apps.api.models.user import User
from apps.api.services import engage_benchmark as bench

pytestmark = pytest.mark.integration

_START, _END = bench.last_completed_week(datetime.now(timezone.utc))
_IN_WEEK = _START + timedelta(days=2)


@pytest_asyncio.fixture
async def sessions(test_engine, monkeypatch):
    monkeypatch.setattr(settings, "engage_benchmark_enabled", True)
    return async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


async def _site(
    s: AsyncSession,
    *,
    category: str = "saas",
    strategy: str = "direct",
    when: datetime = _IN_WEEK,
    measured: bool = True,
    owner_id: uuid.UUID | None = None,
    **consent: bool,
) -> str:
    """One site with one send and one replying contact inside `when`'s week."""
    if owner_id is None:
        owner_id = uuid.uuid4()
        s.add(User(id=owner_id, email=f"{owner_id.hex[:10]}@test.com"))
        await s.flush()
    slug = f"b_{uuid.uuid4().hex[:10]}"
    s.add(
        Site(
            site_id=slug,
            user_id=owner_id,
            name=slug,
            url="https://b.example.com",
            category=category,
            **consent,
        )
    )
    await s.flush()
    draft = Draft(
        id=uuid.uuid4(),
        user_id=owner_id,
        type=DraftType.comment,
        platform=Platform.twitter,
        ai_content="reply",
        status=DraftStatus.sent,
        strategy=strategy,
        site_id=slug,
        sent_at=when,
    )
    s.add(draft)
    await s.flush()
    if measured:
        s.add(
            EngageOutcome(
                site_id=slug,
                draft_id=draft.id,
                outcome_type="reply_received",
                platform_ref=uuid.uuid4().hex,
                strategy=strategy,
                contact_bidx=uuid.uuid4().hex,
                created_at=when,
            )
        )
    await s.commit()
    return slug


async def _consenting(s: AsyncSession, n: int, **kw) -> list[str]:
    return [
        await _site(s, engage_learning_contribution_enabled=True, **kw)
        for _ in range(n)
    ]


async def _rows(s: AsyncSession) -> list[EngageBenchmark]:
    return list((await s.execute(select(EngageBenchmark))).scalars().all())


async def test_engage_sharing_requires_own_flag_not_coop_or_benchmark_flags(sessions):
    async with sessions() as s:
        for _ in range(6):
            await _site(
                s, contribution_enabled=True, benchmark_contribution_enabled=True
            )
        assert await bench.aggregate_engage_benchmarks(s) == 0
        assert await _rows(s) == []
        # Positive control: the same sites, with the right consent, do contribute.
        await s.execute(update(Site).values(engage_learning_contribution_enabled=True))
        await s.commit()
        assert await bench.aggregate_engage_benchmarks(s) == 1
        assert (await _rows(s))[0].contributing_site_count == 6


async def test_engage_benchmark_k_floor_writes_no_row_below_5(sessions):
    async with sessions() as s:
        await _consenting(s, 4)
        # Consenting but with nothing measured: must not lift the pool to five.
        await _consenting(s, 1, measured=False)
        assert await bench.aggregate_engage_benchmarks(s) == 0
        assert await _rows(s) == []

        await _consenting(s, 1)
        assert await bench.aggregate_engage_benchmarks(s) == 1
        [row] = await _rows(s)
        assert (row.contributing_site_count, row.sends) == (5, 5)
        assert (row.sample_contacts, row.positive_contacts) == (5, 5)
        assert (row.period_start, row.period_end) == (_START, _END)


async def test_floor_counts_owners_not_sites(sessions):
    """An owner of four sites could subtract them and read the fifth's numbers."""
    async with sessions() as s:
        [first] = await _consenting(s, 1)
        owner_id = (
            await s.execute(select(Site.user_id).where(Site.site_id == first))
        ).scalar_one()
        await _consenting(s, 3, owner_id=owner_id)
        await _consenting(s, 3)  # 7 sites, 4 owners
        assert await bench.aggregate_engage_benchmarks(s) == 0
        assert await _rows(s) == []

        await _consenting(s, 1)
        assert await bench.aggregate_engage_benchmarks(s) == 1
        [row] = await _rows(s)
        # The column still means what it says: sites, not owners.
        assert (row.contributing_site_count, row.sends) == (8, 8)


async def test_nonconsenting_site_leaves_no_trace(sessions):
    async with sessions() as s:
        await _consenting(s, 5)
        outsider = await _site(s, contribution_enabled=True)
        with capture_logs() as logs:
            assert await bench.aggregate_engage_benchmarks(s) == 1
        [row] = await _rows(s)
        assert (row.contributing_site_count, row.sends) == (5, 5)
        assert outsider not in str(logs) and "skip" not in str(logs).lower()
        dumped = (
            await s.execute(text("SELECT t::text FROM engage_benchmarks t"))
        ).scalar_one()
        assert outsider not in dumped


async def test_no_deltas_exposed(sessions):
    banned = ("delta", "change", "previous", "prior", "trend", "growth", "diff")
    names = [
        n
        for n, obj in vars(bench).items()
        if inspect.isfunction(obj) and obj.__module__ == bench.__name__
    ]
    assert names, "no functions inspected"
    for name in [*names, *EngageBenchmark.__table__.columns.keys()]:
        assert not any(word in name.lower() for word in banned), name


async def test_published_week_is_never_revised(sessions):
    """Two versions of a row could be subtracted to isolate the site that joined."""
    async with sessions() as s:
        await _consenting(s, 5)
        assert await bench.aggregate_engage_benchmarks(s) == 1
        await _consenting(s, 1)
        assert await bench.aggregate_engage_benchmarks(s) == 0
        [row] = await _rows(s)
        assert row.contributing_site_count == 5


async def test_only_the_completed_week_and_known_strategies_are_pooled(sessions):
    async with sessions() as s:
        await _consenting(s, 5, when=_END + timedelta(minutes=1))
        await _consenting(s, 5, when=_START - timedelta(minutes=1))
        await _consenting(s, 5, strategy="something-a-tenant-typed")
        assert await bench.aggregate_engage_benchmarks(s) == 0
        await _consenting(s, 5)
        assert await bench.aggregate_engage_benchmarks(s) == 1
        assert [(r.strategy, r.sends) for r in await _rows(s)] == [("direct", 5)]


async def test_flag_off_writes_nothing(sessions, monkeypatch):
    async with sessions() as s:
        await _consenting(s, 5)
        monkeypatch.setattr(settings, "engage_benchmark_enabled", False)
        assert await bench.aggregate_engage_benchmarks(s) == 0
        assert await _rows(s) == []


async def test_concurrent_run_is_locked_out(sessions):
    async with sessions() as holder, sessions() as s:
        await _consenting(s, 5)
        await holder.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": bench._LOCK_KEY}
        )
        assert await bench.aggregate_engage_benchmarks(s) == 0
        await holder.rollback()
        assert await bench.aggregate_engage_benchmarks(s) == 1
