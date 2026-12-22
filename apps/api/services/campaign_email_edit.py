"""Owner edits to a campaign's AI-written email: capture and reuse.

The edit is stored inside ``Campaign.plan`` under :data:`EDIT_KEY`, holding the
AI's original subject/body plus the owner's optional "why". The final copy stays
where the send path already reads it (the first email touchpoint), so sending
needs no knowledge of edits.

Only LAUNCHED campaigns are reused as examples: an edit the owner abandoned in
draft says nothing about the copy they were willing to send.
"""

import copy
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.agents.prompt_safety import clean_text, wrap_untrusted
from apps.api.models.campaign import Campaign
from apps.api.services.campaign_sender import _first_email_touchpoint

EDIT_KEY = "email_edit"

# Prompt budget: a few recent examples, each capped.
_MAX_EXAMPLES = 3
_SUBJECT_CAP = 300
_BODY_CAP = 1500
_NOTE_CAP = 500

_EDITS_NOTE = """
## How this owner rewrote past AI emails
Each example has the AI's draft, the version the owner actually launched, and
sometimes why they changed it. Learn the owner's preferences for tone, length,
structure and opening line, and write new emails that way from the start.
Never copy names, offers, numbers or claims from these examples: they belong to
other campaigns.
{examples}
"""


def apply_email_edit(plan: dict, *, subject: str, body: str, note: str | None) -> dict:
    """Return a new plan with the edited copy and the AI original preserved.

    Repeat edits keep the FIRST original. Restoring the original wording clears
    the record, because there is no longer a correction to learn from. Raises
    ValueError when the plan has no sendable email.
    """
    updated = copy.deepcopy(plan)
    touchpoint = _first_email_touchpoint(updated)
    if touchpoint is None:
        raise ValueError("Campaign has no email touchpoint to edit")

    previous = updated.get(EDIT_KEY) or {}
    ai_subject = previous.get("ai_subject", touchpoint["subject"])
    ai_body = previous.get("ai_body", touchpoint["body"])

    touchpoint["subject"] = subject
    touchpoint["body"] = body
    if subject == ai_subject and body == ai_body:
        updated.pop(EDIT_KEY, None)
    else:
        updated[EDIT_KEY] = {
            "ai_subject": ai_subject,
            "ai_body": ai_body,
            "note": note,
            "edited_at": datetime.now(timezone.utc).isoformat(),
        }
    return updated


def _cap(value: object, limit: int) -> str:
    # Not clean_text: it collapses newlines, and paragraphing is part of the style.
    return str(value or "")[:limit]


def format_edit_examples(plans: list[dict]) -> str:
    """Render launched, edited plans as a prompt section ("" when none)."""
    examples = []
    for plan in plans:
        edit = plan.get(EDIT_KEY)
        final = _first_email_touchpoint(plan)
        if not isinstance(edit, dict) or final is None:
            continue
        example = {
            "ai_draft": {
                "subject": _cap(edit.get("ai_subject"), _SUBJECT_CAP),
                "body": _cap(edit.get("ai_body"), _BODY_CAP),
            },
            "owner_version": {
                "subject": _cap(final["subject"], _SUBJECT_CAP),
                "body": _cap(final["body"], _BODY_CAP),
            },
        }
        if edit.get("note"):
            example["why"] = clean_text(edit["note"], _NOTE_CAP)
        examples.append(example)
    if not examples:
        return ""
    # Fenced: AI drafts can carry visitor-derived text (second-order injection).
    return _EDITS_NOTE.format(
        examples=wrap_untrusted(json.dumps(examples, indent=2, ensure_ascii=False))
    )


async def past_edits_note(db: AsyncSession, site_id: str) -> str:
    """Prompt section built from this site's most recently launched edits."""
    plans = (
        await db.execute(
            select(Campaign.plan)
            .where(
                Campaign.site_id == site_id,
                Campaign.started_at.is_not(None),
                Campaign.plan.has_key(EDIT_KEY),
            )
            .order_by(Campaign.started_at.desc())
            .limit(_MAX_EXAMPLES)
        )
    ).scalars().all()
    return format_edit_examples(list(plans))
