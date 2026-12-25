"""When the identity of a visitor changes.

An identity is an address and a name. No attempt is made to tell whether two of them
are the same human being: names and addresses cannot show that ("Bob" and "Robert"
may be one person, two colleagues behind info@ are not), and every such guess either
shows somebody else's details or destroys the right ones.

So two rules hold, whatever providers answer:

- While the identity stays the same, nothing is cleared.
- When it changes, everything known about the previous identity is set aside
  (``identity_history``): not shown, not used and not destroyed. It is current again
  when that identity returns, or when a member says it is the same person.

Every place that writes an identity calls ``lock_people`` and then
``settle_identity_change`` first.
"""

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services import identity_history
from apps.api.services.enrichment_evidence import current_identity, lock_visitor
from apps.api.services.identity_rule import same_address, same_identity


async def lock_people(
    db: AsyncSession, visitor: Visitor, *, email: str | None = None
) -> IdentifiedVisitor | None:
    """Lock everybody a change of this visitor's identity touches, until commit: the
    visitor, those merged into them, and the other visitor that already has ``email``,
    whose identity row is returned. ``visitor`` is up to date afterwards.

    Everybody is locked in one order, so two changes cannot wait for each other. If
    somebody joined, or the address moved, while we waited, all locks are let go and
    taken again: adding one more would break the order.
    """
    site_id, visitor_id = visitor.site_id, visitor.visitor_id

    async def has_address() -> IdentifiedVisitor | None:
        if not email:
            return None
        found = await db.execute(
            select(IdentifiedVisitor)
            .where(
                IdentifiedVisitor.site_id == site_id,
                # lower() on the column too: rows saved before email
                # normalization may be mixed case.
                func.lower(IdentifiedVisitor.email) == email,
                IdentifiedVisitor.visitor_id != visitor_id,
            )
            .execution_options(populate_existing=True)
        )
        return found.scalar_one_or_none()

    # No autoflush: a half-written visitor would be locked out of order.
    with db.no_autoflush:
        while True:
            other = await has_address()
            other_id = other.visitor_id if other else None
            people = select(Visitor.visitor_id).where(
                Visitor.site_id == site_id,
                or_(
                    Visitor.visitor_id.in_([i for i in (visitor_id, other_id) if i]),
                    Visitor.canonical_visitor_id == visitor_id,
                ),
            )
            await db.execute(text("SAVEPOINT lock_people"))
            locked = await db.execute(
                people.order_by(Visitor.visitor_id).with_for_update(key_share=True)
            )
            held = set(locked.scalars())
            other = await has_address()
            now = set((await db.execute(people)).scalars())
            complete = now <= held and (other.visitor_id if other else None) == other_id
            if not complete:
                await db.execute(text("ROLLBACK TO SAVEPOINT lock_people"))
            await db.execute(text("RELEASE SAVEPOINT lock_people"))
            if complete:
                break
    # Autoflush keeps what the caller has already set on the visitor.
    await db.execute(
        select(Visitor)
        .filter_by(site_id=site_id, visitor_id=visitor_id)
        .execution_options(populate_existing=True)
    )
    return other


async def settle_identity_change(
    db: AsyncSession,
    visitor: Visitor,
    *,
    known: IdentifiedVisitor | None,
    becomes: IdentifiedVisitor | None,
    email: str | None,
    full_name: str | None,
) -> bool:
    """Call before an identity is written, after ``lock_people`` and in the
    transaction that writes it. True when the identity changes.

    ``known`` is the visitor's own identity row, if there is one. ``becomes`` is the
    row the caller will fill with the new identity (often the same one), or None when
    this visitor joins another one. Afterwards the row holds what is still true about
    the new identity, so write only what you know: a missing value is no news.
    """
    old_email, old_name = await current_identity(db, visitor.site_id, visitor.visitor_id)
    changed = not same_identity((old_email, old_name), (email, full_name))
    learned = bool((full_name and not old_name) or (email and not old_email))

    # Visitors that were merged into this one are whoever this one is.
    people = [(visitor, known, becomes)]
    if changed or learned:
        people += [(merged, None, None) for merged in await _merged_into(db, visitor)]

    if changed:
        for person, its_row, _ in people:
            await identity_history.set_aside(
                db,
                person,
                its_row,
                email=old_email,
                full_name=old_name,
                address_changes=not same_address(old_email, email),
            )
        if becomes is not None:
            visitor.canonical_visitor_id = None
    if changed or learned:
        for person, _, its_row in people:
            if email and not old_email:
                await identity_history.name_the_address(db, person, email)
            for entry in await identity_history.returning(
                db, person, email=email, full_name=full_name
            ):
                if await identity_history.bring_back(
                    db, person, its_row, entry, email=email, same_identity=True
                ):
                    await db.delete(entry)
        await db.flush()
    return changed


async def _merged_into(db: AsyncSession, visitor: Visitor) -> list[Visitor]:
    own_row = (
        select(IdentifiedVisitor.id)
        .where(
            IdentifiedVisitor.site_id == Visitor.site_id,
            IdentifiedVisitor.visitor_id == Visitor.visitor_id,
        )
        .exists()
    )
    merged = await db.scalars(
        select(Visitor)
        .where(
            Visitor.site_id == visitor.site_id,
            Visitor.canonical_visitor_id == visitor.visitor_id,
            Visitor.visitor_id != visitor.visitor_id,
            ~own_row,
        )
        .order_by(Visitor.visitor_id)
        .execution_options(populate_existing=True)
    )
    return list(merged)


async def join_visitor(
    db: AsyncSession, visitor: Visitor, canonical: IdentifiedVisitor
) -> None:
    """Take on the identity of another visitor, which ``lock_people`` returned. The previous
    identity, if there was one, is set aside; its row would otherwise stay a second
    address that can still be written to."""
    known = await db.scalar(
        select(IdentifiedVisitor)
        .filter_by(site_id=visitor.site_id, visitor_id=visitor.visitor_id)
        .execution_options(populate_existing=True)
    )
    changed = await settle_identity_change(
        db,
        visitor,
        known=known,
        becomes=None,
        email=canonical.email,
        full_name=canonical.full_name,
    )
    if changed and known is not None:
        await db.delete(known)
    visitor.canonical_visitor_id = canonical.visitor_id
    await db.execute(
        update(Visitor)
        .where(
            Visitor.site_id == visitor.site_id,
            Visitor.canonical_visitor_id == visitor.visitor_id,
        )
        .values(canonical_visitor_id=canonical.visitor_id)
    )


async def still_current(
    db: AsyncSession, site_id: str, visitor_id: str, email: str | None, full_name: str | None
) -> bool:
    """Lock the visitor and say whether they still have the identity a slow lookup was
    started for. Call it before saving what the lookup found. The lock lasts until
    commit."""
    if not await lock_visitor(db, site_id, visitor_id):
        return False
    with db.no_autoflush:
        now = await current_identity(db, site_id, visitor_id)
    return same_identity((email, full_name), now)
