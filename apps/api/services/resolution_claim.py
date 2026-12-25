"""One paid identity lookup per visitor at a time, across every lane.

The manual Identify button, the APScheduler sweep, the Celery task and the
automatic re-identify sweep can all pick the same visitor. Whoever holds the claim
runs; the rest leave without writing anything. The key is the visitor row's UUID
and expires on its own, so there is nothing for an erasure to clean up.
"""

import secrets
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.visitor import Visitor
from apps.api.services.aggregation_debounce import release, try_acquire

# Longer than any lookup plus enrichment. Losing it early is safe once the lookup
# has committed: a late claimant re-reads the status and stops.
CLAIM_TTL_SECONDS = 600


@asynccontextmanager
async def visitor_claim(visitor_pk: uuid.UUID) -> AsyncIterator[bool | None]:
    """Yield True when held, False when another lane holds it, None if Redis is down."""
    key = f"resolution:claim:{visitor_pk}"
    token = secrets.token_hex(16)
    held = await try_acquire(key, CLAIM_TTL_SECONDS, token)
    try:
        yield held
    finally:
        if held:
            await release(key, token)


@asynccontextmanager
async def resolution_claim(db: AsyncSession, visitor: Visitor) -> AsyncIterator[bool]:
    """Claim an already-loaded visitor; False means skip it and write nothing.

    Also False when the row changed status since it was loaded: another lane
    finished it while this one was working through its batch. Fails open when
    Redis is down, as these lanes ran unclaimed before.
    """
    if not settings.auto_reidentify_enabled:
        yield True
        return

    # Read around the ORM attributes: a rollback earlier in the batch expires every
    # loaded row, and touching an expired attribute here would raise.
    state = inspect(visitor)
    pk = state.identity[0]
    status = state.dict.get("identity_status", "anonymous")
    async with visitor_claim(pk) as held:
        if held is False:
            yield False
            return
        fresh = await db.scalar(
            select(Visitor)
            .where(Visitor.id == pk)
            .execution_options(populate_existing=True)
        )
        yield fresh is not None and fresh.identity_status == status
