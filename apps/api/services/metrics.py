"""Headline numbers that more than one surface shows, one calculation each.

Every function names whose data it wants; there is no "all sites" form. Callers
decide who may see a site or a user before they get here.
"""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Literal, NamedTuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.draft import Draft, DraftStatus
from apps.api.models.outcome import Conversion
from apps.api.models.visitor import IdentifiedVisitor
from apps.api.services.identity_classification import BROWSER_CAPTURE_PROVIDER

IdentifiedPopulation = Literal[
    "all_resolved", "exclude_agent_origin", "exclude_browser_claims"
]

_POPULATION_FILTERS = {
    "all_resolved": (),
    "exclude_agent_origin": (IdentifiedVisitor.source_agent_visit_id.is_(None),),
    # NULL-safe: a row without a provider still counts.
    "exclude_browser_claims": (
        IdentifiedVisitor.resolution_provider.is_distinct_from(BROWSER_CAPTURE_PROVIDER),
    ),
}


class ConversionSummary(NamedTuple):
    conversions: int = 0
    attributed: int = 0
    revenue_cents: int = 0
    attributed_revenue_cents: int = 0


async def identified_since_by_site(
    db: AsyncSession,
    site_ids: Sequence[str],
    *,
    since: datetime,
    population: IdentifiedPopulation,
) -> dict[str, int]:
    """Identifications per site since ``since`` (naive UTC). Sites with none are absent."""
    filters = _POPULATION_FILTERS[population]
    if not site_ids:
        return {}
    rows = (
        await db.execute(
            select(IdentifiedVisitor.site_id, func.count())
            .where(
                IdentifiedVisitor.site_id.in_(site_ids),
                IdentifiedVisitor.resolved_at >= since,
                *filters,
            )
            .group_by(IdentifiedVisitor.site_id)
        )
    ).all()
    return {site_id: int(n) for site_id, n in rows}


async def conversion_summary_by_site(
    db: AsyncSession, site_ids: Sequence[str], *, since: datetime
) -> dict[str, ConversionSummary]:
    """Conversion totals per site since ``since`` (naive UTC). Sites with none are absent.

    "Attributed" means credited to a Beam campaign.
    """
    if not site_ids:
        return {}
    attributed = Conversion.attribution == "campaign"
    rows = (
        await db.execute(
            select(
                Conversion.site_id,
                func.count(),
                func.count().filter(attributed),
                func.coalesce(func.sum(Conversion.value_cents), 0),
                func.coalesce(func.sum(Conversion.value_cents).filter(attributed), 0),
            )
            .where(Conversion.site_id.in_(site_ids), Conversion.occurred_at >= since)
            .group_by(Conversion.site_id)
        )
    ).all()
    return {site_id: ConversionSummary(*map(int, totals)) for site_id, *totals in rows}


async def pending_drafts_count(db: AsyncSession, user_id: uuid.UUID) -> int:
    """Reply drafts one user still has to approve. Drafts belong to users, not sites."""
    result = await db.execute(
        select(func.count())
        .select_from(Draft)
        .where(Draft.user_id == user_id, Draft.status == DraftStatus.pending)
    )
    return int(result.scalar() or 0)
