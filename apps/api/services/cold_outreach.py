"""Cold outbound: email to contacts the owner uploaded, who never visited the site.

Two rules set cold email apart from every other campaign:
* it goes out through the owner's own Gmail or not at all, never Beam's shared domain;
* its footer carries the sender's postal address.

The send loop enforces both per recipient. ``blocker_for_segment`` reports the same
problems before launch, while the owner can still fix them.
"""

import uuid
from html import escape

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.campaign import Campaign, CampaignTouchpoint
from apps.api.models.segment import Segment, SegmentMember
from apps.api.models.site import Site
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services.contact_importer import IMPORT_PROVIDER
from apps.api.services.email_providers.gmail_sender import resolve_sender_for_site
from apps.api.services.email_verifier import is_undeliverable, undeliverable_addresses

COLD_AUDIENCE = "cold_import"

NEEDS_GMAIL = "Connect your Gmail first. Cold email is only sent from your own address."
NEEDS_ADDRESS = "Add your postal address first. Cold email must include one."


def is_cold_segment(segment: Segment | None) -> bool:
    return bool(segment and (segment.characteristics or {}).get("audience") == COLD_AUDIENCE)


def is_cold_recipient(identified: IdentifiedVisitor) -> bool:
    return identified.resolution_provider == IMPORT_PROVIDER


def postal_footer(address: str) -> str:
    return f'\n<p style="font-size:12px;color:#999;">{escape(address)}</p>'


async def get_postal_address(db: AsyncSession, site_id: str) -> str:
    value = (
        await db.execute(select(Site.postal_address).where(Site.site_id == site_id))
    ).scalar_one_or_none()
    return (value or "").strip()


async def blocker_for_segment(
    db: AsyncSession, site_id: str, segment_id: uuid.UUID | None
) -> str | None:
    """Why this campaign's cold audience can't be emailed yet, or None."""
    if segment_id is None:
        return None
    segment = await db.get(Segment, segment_id)
    if not is_cold_segment(segment):
        return None
    if await resolve_sender_for_site(db, site_id) is None:
        return NEEDS_GMAIL
    if not await get_postal_address(db, site_id):
        return NEEDS_ADDRESS
    return None


async def eligible_contact_ids(db: AsyncSession, site_id: str) -> list[str]:
    """Uploaded contacts who can still get a first email: not opted out, never
    emailed, address not known to be dead."""
    already_emailed = (
        select(CampaignTouchpoint.visitor_id)
        .join(Campaign, Campaign.id == CampaignTouchpoint.campaign_id)
        .where(
            Campaign.site_id == site_id,
            CampaignTouchpoint.channel == "email",
            CampaignTouchpoint.status == "sent",
        )
    )
    rows = await db.execute(
        select(Visitor.visitor_id, IdentifiedVisitor.email)
        .join(
            IdentifiedVisitor,
            (IdentifiedVisitor.site_id == Visitor.site_id)
            & (IdentifiedVisitor.visitor_id == Visitor.visitor_id),
        )
        .where(
            Visitor.site_id == site_id,
            Visitor.is_imported_contact.is_(True),
            IdentifiedVisitor.resolution_provider == IMPORT_PROVIDER,
            IdentifiedVisitor.email.isnot(None),
            IdentifiedVisitor.do_not_email.is_(False),
            Visitor.visitor_id.not_in(already_emailed),
        )
    )
    undeliverable = await undeliverable_addresses(db, site_id)
    return [vid for vid, email in rows if not is_undeliverable(undeliverable, vid, email)]


async def create_cold_segment(
    db: AsyncSession, site: Site, *, source: str, postal_address: str
) -> Segment | None:
    """Audience of every eligible contact, or None when there are none."""
    visitor_ids = await eligible_contact_ids(db, site.site_id)
    if not visitor_ids:
        return None
    site.postal_address = postal_address
    segment = Segment(
        site_id=site.site_id,
        name="Outbound: uploaded contacts",
        description="People you uploaded who have not been emailed yet.",
        # `source` is the owner's record of where the list came from.
        characteristics={"audience": COLD_AUDIENCE, "source": source},
        recommended_channels=["email"],
        visitor_count=len(visitor_ids),
    )
    db.add(segment)
    await db.flush()
    db.add_all(
        SegmentMember(segment_id=segment.id, visitor_id=vid, site_id=site.site_id)
        for vid in visitor_ids
    )
    await db.commit()
    return segment
