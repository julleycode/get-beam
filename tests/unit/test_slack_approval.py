"""Slack approval — pure/unit coverage (no DB, no network).

Signature verification + replay window, mrkdwn escaping (link / mention
injection), Block Kit shape, action-value parsing, mock client paths, config
validation, and notifier no-ops.
"""

import hashlib
import hmac
import json
import uuid
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet

from apps.api.config import Settings, settings
from apps.api.services import slack_client, slack_notifier
from apps.api.services.slack_messages import (
    ACTION_APPROVE,
    ACTION_EDIT,
    ACTION_REJECT,
    CampaignCard,
    DraftCard,
    action_value,
    build_campaign_blocks,
    build_draft_blocks,
    build_resolved_blocks,
    escape_mrkdwn,
    parse_action_value,
)

pytestmark = pytest.mark.unit

SECRET = "8f742231b10e8888abcd99yyyzzz85a5"
NOW = 1_700_000_000


def _sign(body: bytes, ts: str, secret: str = SECRET) -> str:
    base = b"v0:" + ts.encode() + b":" + body
    return "v0=" + hmac.new(secret.encode(), base, hashlib.sha256).hexdigest()


# ── Signature ───────────────────────────────────────────


class TestSignature:
    body = b"payload=%7B%22type%22%3A%22block_actions%22%7D"

    def test_valid(self):
        ts = str(NOW)
        assert slack_client.verify_signature(SECRET, ts, self.body, _sign(self.body, ts), now=NOW)

    def test_bad_signature(self):
        ts = str(NOW)
        assert not slack_client.verify_signature(SECRET, ts, self.body, "v0=" + "0" * 64, now=NOW)

    def test_wrong_secret(self):
        ts = str(NOW)
        sig = _sign(self.body, ts, secret="other")
        assert not slack_client.verify_signature(SECRET, ts, self.body, sig, now=NOW)

    def test_tampered_body(self):
        ts = str(NOW)
        sig = _sign(self.body, ts)
        assert not slack_client.verify_signature(SECRET, ts, self.body + b"x", sig, now=NOW)

    def test_stale_timestamp_rejected_even_if_signed(self):
        ts = str(NOW - 301)
        assert not slack_client.verify_signature(SECRET, ts, self.body, _sign(self.body, ts), now=NOW)

    def test_future_timestamp_rejected(self):
        ts = str(NOW + 301)
        assert not slack_client.verify_signature(SECRET, ts, self.body, _sign(self.body, ts), now=NOW)

    def test_within_window_ok(self):
        ts = str(NOW - 299)
        assert slack_client.verify_signature(SECRET, ts, self.body, _sign(self.body, ts), now=NOW)

    @pytest.mark.parametrize(
        "secret,ts,sig",
        [("", str(NOW), "v0=x"), (SECRET, None, "v0=x"), (SECRET, str(NOW), None), (SECRET, "abc", "v0=x")],
    )
    def test_missing_or_malformed(self, secret, ts, sig):
        assert not slack_client.verify_signature(secret, ts, self.body, sig, now=NOW)


# ── Escaping ────────────────────────────────────────────


class TestEscaping:
    def test_basic(self):
        assert escape_mrkdwn("a & b < c > d") == "a &amp; b &lt; c &gt; d"

    def test_none_and_empty(self):
        assert escape_mrkdwn(None) == ""
        assert escape_mrkdwn("") == ""

    @pytest.mark.parametrize(
        "attack",
        ["<!channel>", "<!here>", "<!everyone>", "<@U123ABC>", "<http://evil.example|click me>", "<#C123|general>"],
    )
    def test_control_sequences_neutralized(self, attack):
        out = escape_mrkdwn(attack)
        assert "<" not in out and ">" not in out

    def test_attack_in_every_visitor_field_of_draft(self):
        evil = "<!channel> <http://evil|x> <@U1>"
        card = DraftCard(
            draft_id=str(uuid.uuid4()),
            site_id="site-1",
            platform="twitter",
            draft_text=evil,
            edit_url="https://app.example/dashboard/drafts",
            visitor_name=evil,
            company=evil,
            email=evil,
            context=evil,
        )
        blocks, text = build_draft_blocks(card)
        rendered = json.dumps([b for b in blocks if b["type"] != "actions"]) + text
        assert "<!channel>" not in rendered
        assert "<http://evil" not in rendered
        assert "<@U1>" not in rendered
        assert "&lt;!channel&gt;" in rendered

    def test_attack_in_campaign_fields(self):
        evil = "<!here>"
        card = CampaignCard(
            campaign_id=str(uuid.uuid4()),
            site_id="s",
            name=evil,
            channel="email",
            edit_url="https://app.example/dashboard/campaigns/x",
            audience_name=evil,
            audience_size=3,
            email_subject=evil,
            email_body=evil,
        )
        blocks, text = build_campaign_blocks(card)
        rendered = json.dumps([b for b in blocks if b["type"] != "actions"]) + text
        assert "<!here>" not in rendered

    def test_resolved_label_escaped(self):
        blocks, text = build_resolved_blocks("<!channel>", "sent", "https://app.example/x")
        assert "<!channel>" not in json.dumps(blocks) + text


# ── Blocks + action values ──────────────────────────────


def _draft_card(**kw) -> DraftCard:
    base = dict(
        draft_id=str(uuid.uuid4()),
        site_id="site-1",
        platform="linkedin",
        draft_text="Great post!",
        edit_url="https://app.example/dashboard/drafts",
        visitor_name="Ada",
        company="Acme",
        email="ada@acme.test",
        context="Re: something",
    )
    base.update(kw)
    return DraftCard(**base)


class TestBlocks:
    def test_draft_has_buttons_and_edit_link(self):
        card = _draft_card()
        blocks, _ = build_draft_blocks(card)
        actions = [b for b in blocks if b["type"] == "actions"]
        assert len(actions) == 1
        els = {e["action_id"]: e for e in actions[0]["elements"]}
        assert set(els) == {ACTION_APPROVE, ACTION_REJECT, ACTION_EDIT}
        assert els[ACTION_EDIT]["url"] == card.edit_url
        value = json.loads(els[ACTION_APPROVE]["value"])
        assert value == {"t": "draft", "id": card.draft_id, "s": "site-1"}
        # value carries ids only — never visitor data
        assert "ada" not in els[ACTION_APPROVE]["value"].lower()

    def test_draft_full_context_present(self):
        blocks, _ = build_draft_blocks(_draft_card())
        rendered = json.dumps(blocks)
        for needle in ("Ada", "Acme", "ada@acme.test", "Re: something", "Great post!"):
            assert needle in rendered

    def test_context_truncated(self):
        blocks, _ = build_draft_blocks(_draft_card(context="x" * 2000))
        ctx = next(b for b in blocks if b["type"] == "section" and b.get("text", {}).get("text", "").startswith("*Context*"))
        assert len(ctx["text"]["text"]) < 520

    def test_campaign_blocks(self):
        card = CampaignCard(
            campaign_id=str(uuid.uuid4()),
            site_id="s",
            name="Spring push",
            channel="email",
            edit_url="https://app.example/dashboard/campaigns/abc",
            audience_name="Hot leads",
            audience_size=42,
            email_subject="Hi {{first_name}}",
            email_body="Body",
        )
        blocks, text = build_campaign_blocks(card)
        rendered = json.dumps(blocks)
        assert "Spring push" in rendered and "42" in rendered and "Hi {{first_name}}" in rendered
        assert "does not send anything" in rendered
        actions = next(b for b in blocks if b["type"] == "actions")
        assert json.loads(actions["elements"][0]["value"])["t"] == "campaign"

    def test_resolved_has_no_buttons(self):
        for outcome in ("sent", "failed", "rejected", "already_handled", "campaign_approved", "bogus"):
            blocks, _ = build_resolved_blocks("Reply draft", outcome, "https://app.example/x")
            assert all(b["type"] != "actions" for b in blocks)

    def test_parse_action_value(self):
        oid = str(uuid.uuid4())
        assert parse_action_value(action_value("draft", oid, "s1")) == {"t": "draft", "id": oid, "s": "s1"}
        for bad in (None, "", "not json", "[]", '{"t":"user","id":"x","s":"s"}', '{"t":"draft","id":1,"s":"s"}'):
            assert parse_action_value(bad) is None


# ── Mock client paths ───────────────────────────────────


class TestMockClient:
    async def test_oauth_access_mock(self, monkeypatch):
        monkeypatch.setattr(settings, "mock_external_apis", True)
        data = await slack_client.oauth_access("code")
        assert data["team"]["id"] == slack_client.MOCK_TEAM_ID
        assert data["authed_user"]["id"] == slack_client.MOCK_OWNER_USER_ID
        assert data["incoming_webhook"]["channel_id"] == slack_client.MOCK_CHANNEL_ID

    async def test_post_and_update_mock(self, monkeypatch):
        monkeypatch.setattr(settings, "mock_external_apis", True)
        posted = await slack_client.post_message("tok", "C1", [], "t")
        assert posted == {"ok": True, "channel": "C1", "ts": slack_client.MOCK_TS}
        updated = await slack_client.update_message("tok", "C1", "1.2", [], "t")
        assert updated["ts"] == "1.2"

    async def test_ephemeral_rejects_non_slack_host(self, monkeypatch):
        monkeypatch.setattr(settings, "mock_external_apis", True)
        assert await slack_client.post_ephemeral_via_response_url("https://evil.example/x", "hi") is False
        assert await slack_client.post_ephemeral_via_response_url("http://hooks.slack.com/x", "hi") is False
        assert await slack_client.post_ephemeral_via_response_url("https://hooks.slack.com/actions/T/1/x", "hi")

    async def test_api_error_raises(self, monkeypatch):
        monkeypatch.setattr(settings, "mock_external_apis", False)

        class _Resp:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {"ok": False, "error": "channel_not_found"}

        class _Client:
            def __init__(self, *a, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, *a, **k):
                return _Resp()

        monkeypatch.setattr(slack_client.httpx, "AsyncClient", _Client)
        with pytest.raises(slack_client.SlackApiError) as exc:
            await slack_client.post_message("tok", "C1", [], "t")
        assert exc.value.error == "channel_not_found"


# ── Config validation ───────────────────────────────────


class TestConfig:
    def _prod(self, **kw) -> Settings:
        base = dict(
            app_env="production",
            app_secret_key="x" * 32,
            token_encryption_key="k",
            encryption_key=Fernet.generate_key().decode(),
        )
        base.update(kw)
        return Settings(**base)

    def test_flag_off_needs_nothing(self):
        self._prod(slack_approval_enabled=False).validate_production()

    def test_flag_on_missing_secrets_blocks(self):
        with pytest.raises(RuntimeError, match="SLACK_SIGNING_SECRET"):
            self._prod(slack_approval_enabled=True, slack_client_id="a", slack_client_secret="b",
                       slack_redirect_uri="https://x/cb").validate_production()

    def test_flag_on_complete_ok(self):
        self._prod(
            slack_approval_enabled=True,
            slack_client_id="a",
            slack_client_secret="b",
            slack_signing_secret="c",
            slack_redirect_uri="https://x/cb",
        ).validate_production()


# ── Notifier no-ops ─────────────────────────────────────


class _BoomDB:
    """Any DB use fails the test: proves the flag-off path touches nothing."""

    def __getattr__(self, name):
        raise AssertionError(f"db.{name} used while flag is off")


class TestNotifierNoOps:
    async def test_flag_off_touches_nothing(self, monkeypatch):
        monkeypatch.setattr(settings, "slack_approval_enabled", False)
        draft = SimpleNamespace(id=uuid.uuid4(), site_id="s", status="pending")
        await slack_notifier.notify_draft_ready(_BoomDB(), draft)
        await slack_notifier.notify_campaign_ready(_BoomDB(), SimpleNamespace(id=uuid.uuid4()))
        await slack_notifier.refresh_message(_BoomDB(), "draft", uuid.uuid4(), "sent")
        await slack_notifier.notify_draft_ready_bg(uuid.uuid4())
        await slack_notifier.refresh_message_bg("draft", uuid.uuid4(), "sent")

    async def test_not_connected_does_not_post(self, monkeypatch):
        from apps.api.models.draft import DraftStatus

        monkeypatch.setattr(settings, "slack_approval_enabled", True)

        async def _none(db, site_id):
            return None

        async def _boom(*a, **k):
            raise AssertionError("posted while not connected")

        monkeypatch.setattr(slack_notifier, "get_connected", _none)
        monkeypatch.setattr(slack_client, "post_message", _boom)

        class _Nested:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

        db = SimpleNamespace(begin_nested=lambda: _Nested())
        draft = SimpleNamespace(id=uuid.uuid4(), site_id="s", status=DraftStatus.pending)
        await slack_notifier.notify_draft_ready(db, draft)

    async def test_never_raises_into_caller(self, monkeypatch):
        monkeypatch.setattr(settings, "slack_approval_enabled", True)

        class _ExplodingDB:
            def begin_nested(self):
                raise RuntimeError("db down")

        draft = SimpleNamespace(id=uuid.uuid4(), site_id="s", status="pending")
        await slack_notifier.notify_draft_ready(_ExplodingDB(), draft)
        await slack_notifier.notify_campaign_ready(_ExplodingDB(), SimpleNamespace(id=uuid.uuid4(), status="draft"))
        await slack_notifier.refresh_message(_ExplodingDB(), "draft", uuid.uuid4(), "sent")

    def test_outcome_mapping(self):
        assert slack_notifier.draft_outcome("sent") == "sent"
        assert slack_notifier.draft_outcome("pending") == "already_handled"
        assert slack_notifier.campaign_outcome("approved") == "campaign_approved"
        assert slack_notifier.campaign_outcome("archived") == "campaign_archived"

    def test_edit_urls_use_frontend_setting(self, monkeypatch):
        monkeypatch.setattr(settings, "frontend_url", "https://app.example/")
        assert slack_notifier.draft_edit_url("x") == "https://app.example/dashboard/drafts"
        assert slack_notifier.campaign_edit_url("abc") == "https://app.example/dashboard/campaigns/abc"
