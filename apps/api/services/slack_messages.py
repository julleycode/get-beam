"""Pure Block Kit builders for Slack approval messages (no I/O).

SECURITY: every visitor-derived or AI-written string passes through
:func:`escape_mrkdwn` before it lands in a Block Kit text object. Slack only
treats ``<...>`` as a control sequence (links, ``<!channel>``, ``<@U123>``), so
escaping ``& < >`` makes injected links and mentions render as inert text.

Action button ``value`` carries ONLY ``{"t": object_type, "id": object_id,
"s": site_id}`` — never visitor data.
"""

import json
from dataclasses import dataclass
from typing import Optional

ACTION_APPROVE = "beam_approve"
ACTION_REJECT = "beam_reject"
ACTION_EDIT = "beam_edit"  # URL button; Slack still sends an interaction we ignore

OBJECT_DRAFT = "draft"
OBJECT_CAMPAIGN = "campaign"
OBJECT_TYPES = {OBJECT_DRAFT, OBJECT_CAMPAIGN}

CONTEXT_MAX = 500
DRAFT_TEXT_MAX = 2500  # Slack section text limit is 3000
EMAIL_PREVIEW_MAX = 1200
FIELD_MAX = 200

# Resolved-state outcomes -> status line shown once the buttons are removed.
OUTCOME_TEXT: dict[str, str] = {
    "approved": ":white_check_mark: Approved by the site owner — sending…",
    "sent": ":white_check_mark: Approved and sent",
    "failed": ":warning: Approved, but sending failed — open Beam to retry",
    "rejected": ":x: Rejected",
    "not_used": ":heavy_minus_sign: Not used — another draft for this post was approved",
    "already_handled": ":information_source: Already handled in Beam",
    "unavailable": ":information_source: No longer available in Beam",
    "campaign_approved": ":white_check_mark: Approved — start sending from Beam",
    "campaign_started": ":rocket: Started from Beam",
    "campaign_archived": ":file_folder: Archived in Beam",
}


def escape_mrkdwn(text: Optional[str]) -> str:
    """Escape Slack's three control characters. ``&`` first, always."""
    if not text:
        return ""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def truncate(text: Optional[str], limit: int) -> str:
    if not text:
        return ""
    text = str(text).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def safe(text: Optional[str], limit: int) -> str:
    """Truncate THEN escape (escaping first could cut an entity in half)."""
    return escape_mrkdwn(truncate(text, limit))


def action_value(object_type: str, object_id: str, site_id: str) -> str:
    return json.dumps({"t": object_type, "id": str(object_id), "s": site_id}, separators=(",", ":"))


def parse_action_value(value: Optional[str]) -> Optional[dict[str, str]]:
    """Return ``{"t", "id", "s"}`` or None when malformed."""
    if not value:
        return None
    try:
        data = json.loads(value)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    t, oid, site = data.get("t"), data.get("id"), data.get("s")
    if t not in OBJECT_TYPES or not isinstance(oid, str) or not isinstance(site, str):
        return None
    if not oid or not site or len(oid) > 64 or len(site) > 50:
        return None
    return {"t": t, "id": oid, "s": site}


@dataclass
class DraftCard:
    draft_id: str
    site_id: str
    platform: str
    draft_text: str
    edit_url: str
    visitor_name: Optional[str] = None
    company: Optional[str] = None
    email: Optional[str] = None
    context: Optional[str] = None


@dataclass
class CampaignCard:
    campaign_id: str
    site_id: str
    name: str
    channel: str
    edit_url: str
    audience_name: Optional[str] = None
    audience_size: Optional[int] = None
    email_subject: Optional[str] = None
    email_body: Optional[str] = None


def _field(label: str, value: Optional[str]) -> dict:
    return {"type": "mrkdwn", "text": f"*{label}*\n{safe(value, FIELD_MAX) or '—'}"}


def _actions(object_type: str, object_id: str, site_id: str, edit_url: str) -> dict:
    value = action_value(object_type, object_id, site_id)
    return {
        "type": "actions",
        "block_id": f"beam_{object_type}_actions",
        "elements": [
            {
                "type": "button",
                "action_id": ACTION_APPROVE,
                "style": "primary",
                "text": {"type": "plain_text", "text": "Approve"},
                "value": value,
            },
            {
                "type": "button",
                "action_id": ACTION_REJECT,
                "style": "danger",
                "text": {"type": "plain_text", "text": "Reject"},
                "value": value,
            },
            {
                "type": "button",
                "action_id": ACTION_EDIT,
                "text": {"type": "plain_text", "text": "Edit in Beam"},
                "url": edit_url,
            },
        ],
    }


def build_draft_blocks(card: DraftCard) -> tuple[list[dict], str]:
    """Pending social-reply draft with Approve / Reject / Edit in Beam."""
    platform = escape_mrkdwn(card.platform.capitalize())
    blocks: list[dict] = [
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*New {platform} reply draft waiting for approval*"},
        },
        {
            "type": "section",
            "fields": [
                _field("Visitor", card.visitor_name),
                _field("Company", card.company),
                _field("Email", card.email),
                _field("Platform", card.platform.capitalize()),
            ],
        },
    ]
    if card.context:
        blocks.append(
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Context*\n{safe(card.context, CONTEXT_MAX)}"},
            }
        )
    blocks.append(
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Draft*\n{safe(card.draft_text, DRAFT_TEXT_MAX)}"},
        }
    )
    blocks.append(_actions(OBJECT_DRAFT, card.draft_id, card.site_id, card.edit_url))
    fallback = f"New {card.platform} reply draft waiting for approval in Beam"
    return blocks, escape_mrkdwn(fallback)


def build_campaign_blocks(card: CampaignCard) -> tuple[list[dict], str]:
    """Draft email campaign with Approve / Reject / Edit in Beam.

    Approve only moves the campaign to approved; sending starts from Beam.
    """
    size = "—" if card.audience_size is None else str(card.audience_size)
    audience = f"{card.audience_name or 'Segment'} ({size})"
    blocks: list[dict] = [
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Campaign waiting for approval:* {safe(card.name, FIELD_MAX)}",
            },
        },
        {
            "type": "section",
            "fields": [
                _field("Audience", audience),
                _field("Channel", card.channel),
            ],
        },
    ]
    if card.email_subject or card.email_body:
        preview = (
            f"*Subject:* {safe(card.email_subject, FIELD_MAX) or '—'}\n"
            f"{safe(card.email_body, EMAIL_PREVIEW_MAX)}"
        )
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": preview}})
    blocks.append(
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": "Approving here does not send anything. Start sending from Beam.",
                }
            ],
        }
    )
    blocks.append(_actions(OBJECT_CAMPAIGN, card.campaign_id, card.site_id, card.edit_url))
    return blocks, escape_mrkdwn(f"Campaign waiting for approval: {truncate(card.name, FIELD_MAX)}")


def build_resolved_blocks(label: str, outcome: str, edit_url: str) -> tuple[list[dict], str]:
    """Final state with all action buttons removed. ``label`` is escaped here."""
    status = OUTCOME_TEXT.get(outcome, OUTCOME_TEXT["already_handled"])
    blocks = [
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*{safe(label, FIELD_MAX)}*\n{status}"}},
        {"type": "context", "elements": [{"type": "mrkdwn", "text": f"<{edit_url}|Open in Beam>"}]},
    ]
    return blocks, escape_mrkdwn(f"{truncate(label, FIELD_MAX)}: {outcome.replace('_', ' ')}")
