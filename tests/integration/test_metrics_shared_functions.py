"""The shared metric functions against the query shapes they replaced."""

import pytest
from sqlalchemy import func, select

from apps.api.models.outcome import Conversion
from apps.api.models.visitor import IdentifiedVisitor
from apps.api.routers.outcomes import outcomes_report
from apps.api.services.campaign_benchmark import _site_period_stats
from apps.api.services.daily_digest import _site_day_stats
from apps.api.services.identity_classification import BROWSER_CAPTURE_PROVIDER
from apps.api.services.metrics import (
    ConversionSummary,
    conversion_summary_by_site,
    identified_since_by_site,
)
from apps.api.services.outcome_digest import _site_week_stats
from apps.api.services.usage_limits import budget_population, get_identify_usage
from tests.integration.test_metrics_value_snapshot import (
    S1,
    S2,
    S3,
    clock_guard,
    fixture_instants,
    identity,
    seed_metrics_fixture,
)

pytestmark = pytest.mark.integration


async def test_equal_window_and_population_give_equal_counts(test_db):
    """The digest and the meter differ only in the population they ask for."""
    at = await fixture_instants()
    site = "pop_site"
    test_db.add_all(
        [
            identity(site, "pop-a", at.now),
            identity(site, "pop-b", at.now, source_agent_visit_id="agent-1"),
            identity(site, "pop-c", at.now, None),
            identity(site, "pop-d", at.now, BROWSER_CAPTURE_PROVIDER),
            identity(site, "pop-e", at.now, BROWSER_CAPTURE_PROVIDER),
        ]
    )
    await test_db.commit()

    counts = {
        population: (
            await identified_since_by_site(test_db, [site], since=at.t0, population=population)
        )[site]
        for population in ("all_resolved", "exclude_agent_origin", "exclude_browser_claims")
    }
    digest = (await _site_day_stats(test_db, site, at.t0)).identified
    meter = await get_identify_usage(test_db, site)
    clock_guard(at)

    assert counts == {
        "all_resolved": 5,
        "exclude_agent_origin": 4,
        "exclude_browser_claims": 3,
    }
    assert digest == counts["exclude_agent_origin"]
    assert meter == counts[budget_population()] == 3


async def test_window_start_is_inclusive(test_db):
    at = await fixture_instants()
    test_db.add_all([identity("edge", "edge-a", at.t0), identity("edge", "edge-b", at.yest)])
    await test_db.commit()
    counts = await identified_since_by_site(
        test_db, ["edge"], since=at.t0, population="all_resolved"
    )
    assert counts == {"edge": 1}


async def test_per_site_counts_add_up_to_the_ungrouped_count(test_db):
    at = await fixture_instants()
    await seed_metrics_fixture(test_db, at)
    since = at.days_ago(20)
    by_site = await identified_since_by_site(
        test_db, [S1, S2], since=since, population="all_resolved"
    )
    ungrouped = await test_db.scalar(
        select(func.count())
        .select_from(IdentifiedVisitor)
        .where(IdentifiedVisitor.site_id.in_([S1, S2]), IdentifiedVisitor.resolved_at >= since)
    )
    assert sum(by_site.values()) == ungrouped > max(by_site.values())


async def test_conversion_count_equals_the_rows_it_replaced(test_db):
    at = await fixture_instants()
    await seed_metrics_fixture(test_db, at)
    since = at.days_ago(30)
    summary = await conversion_summary_by_site(test_db, [S1, S2, S3], since=since)
    rows = (
        await test_db.execute(
            select(Conversion.id).where(Conversion.site_id == S1, Conversion.occurred_at >= since)
        )
    ).all()
    assert summary[S1].conversions == len(rows) == 3
    # S2 has none and is absent, which keeps it out of the Overview's outcomes.
    assert summary == {
        S1: ConversionSummary(3, 1, 10000, 5000),
        S3: ConversionSummary(1, 1, 900, 900),
    }


async def test_a_site_without_conversions_reads_as_zero(test_db):
    at = await fixture_instants()
    t = await seed_metrics_fixture(test_db, at)
    since = at.days_ago(7)
    week = await _site_week_stats(test_db, S2, since)
    report = await outcomes_report(S2, days=7, user=t.user1, db=test_db)
    assert (week.conversions, week.attributed, week.attributed_revenue_cents) == (0, 0, 0)
    assert set(report.totals.model_dump().values()) == {0}
    assert (await _site_period_stats(test_db, S2, since)).conversions == 0


async def test_an_unknown_population_is_an_error(test_db):
    with pytest.raises(KeyError):
        await identified_since_by_site(test_db, [S1], since=None, population="everyone")
