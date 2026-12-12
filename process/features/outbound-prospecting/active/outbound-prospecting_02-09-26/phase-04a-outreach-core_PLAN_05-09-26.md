---
name: plan:outbound-prospecting-phase-04a-outreach-core
description: "Outbound Prospecting — Phase 4a: outbound campaign/sequence/touchpoint tables, three-part approval with hashes, template planner + token whitelist, compliance headers/footer, Gmail-only capped sender with manual halts"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: plan
  feature: outbound-prospecting
  phase: 4a
---

# Phase 4a — Outreach Core

**Program:** outbound-prospecting
**Umbrella plan:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting-umbrella_PLAN_05-09-26.md`
**Date**: 05-09-26
**Status**: ⏳ PLANNED
**Complexity**: COMPLEX (phase of a phase program)
**Phase status:** ⏳ PLANNED
**Report destination:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-04a-outreach-core_REPORT_05-09-26.md`
**Execute anchor:** this file is the primary execute anchor for this phase; supporting phase files (context only, never execute targets) are the umbrella plan and `phase-blast-radius-registry.md`.

**depends-on:** Phase 2 (verified prospects with provenance + `is_sendable_prospect`). **parallel-safe with:** Phase 3.

---

## Session Goal

Ship the outbound send loop and the compliance wall: a campaign object graph with **three-part
approval bound by content hashes**, an AI template planner whose output can only contain
approved-template tokens, a fully compliant rendered message (RFC 8058 one-click, visible link,
postal address, honest From/Reply-To, provenance source line), and a sender that talks **only** to
the customer's own Gmail mailbox under a fail-closed per-mailbox daily cap with **no fallback of any
kind**.

**Observable outcome:** with the flag ON, mock mode ON and a connected mailbox, an operator can
create a campaign, approve filter + list + every step, activate it, and watch step 1 be delivered to
the mock mailbox carrying every required header and the source line — while every one of these is
provably impossible: sending before all three approvals are current, sending an edited step without
re-approval, sending the same (campaign, prospect, step) twice, exceeding the daily cap, sending to a
post-approval suppression, sending to a DE/VN contact, and handing an outbound message to
`EmailSender`/SendGrid.

**TL;DR:** 4a is the phase where Beam becomes able to send outbound mail, and simultaneously becomes
structurally incapable of sending it wrongly.

---

## Overview

Phase 4a creates the outbound campaign object graph (campaign / sequence steps / campaign contacts /
touchpoints / approval audit), the **three-part approval** (ICP filter, reviewed list, every step
template — each with a stored hash so an edit re-requires approval for that piece), the AI template
planner with an **approved-template token whitelist**, the full message-hygiene package, and a
**new** sender that talks to the customer's Gmail mailbox directly.

Two structural bans are enforced by tripwires, not by convention: outbound code never imports
`email_sender` / `campaign_sender` / `engage_*`, and `EmailSender.send` raises when handed
`purpose="outbound"`. Beam's transactional service must be structurally incapable of carrying an
outbound campaign message (AC-12).

Automatic reply/bounce halts are **not** in this phase — they need the mailbox read scope (operator
gate G-7) and ship in 4b. 4a ships manual halt + verified-only, which is a complete, usable product
on its own.

**Non-relation to `engage-learning-agent` Phase 3b (stated, not shared):** that phase
(`process/features/campaigns-outreach/active/engage-learning-agent_17-08-26/phase-3b-autonomy_PLAN_17-08-26.md`)
owns `Draft`, `DraftStatus` and the only autonomy/auto-send gate in the repo. Phase 4a imports none
of it, extends none of its enums, and adds no autonomy path: outbound sends **only** human-approved
templates, so Business Guardrail #1 ("never auto-send") is satisfied by the approval wall, not by
3b's gate. The two features share zero modules and zero database tables. This is a statement of
non-relation only — nothing in 3b is read at EXECUTE time.

Context: `process/context/all-context.md` (Business Guardrails: never auto-send, suppression,
prompt-injection defense mandatory), `process/context/tests/all-tests.md` and the docs it routes to
(`TESTING.md`, `tests/conftest.py`, `apps/web/e2e/`).

---

## Entry Gate

- Phase 2 exit gate green (verified prospects with provenance exist; `is_sendable_prospect` and the pure jurisdiction gate exist and are AST-purity-tested).
- Phase 0's `mock_external_apis` branch on `EmailSender.send` and `gmail.send_message` exists (4a's Fully-Automated send gates depend on that mock — `process/features/campaigns-outreach/backlog/emailsender-no-mock-branch_NOTE_16-08-26.md` is closed by Phase 0).
- Phase 1's `workspaces.postal_address` column and `verify_workspace_access(db, ws_id, user, min_role)` exist.
- A connected Gmail/Workspace mailbox row (`email_senders`, `provider="google"`, `is_active=True`) exists for the workspace owner.

---

## SPEC Acceptance Criteria This Phase Proves

| AC | Contribution |
|---|---|
| AC-7 (send leg) | The first rendered message of every sequence contains the source line built from the provenance record. |
| AC-11 (send leg) | Jurisdiction gate re-runs per send; approval list hash covers allowed rows only. |
| AC-12 | Campaign cannot activate without a connected mailbox; sends go through it; daily cap enforced and visible; the transactional service refuses outbound. |
| AC-13 | Three approvals before any send; editing a piece re-requires approval for that piece; audit records who/what/when. |
| AC-14 (manual leg) | Unsubscribe click, new suppression entry, erasure request, and manual halt stop all remaining steps for that contact. Reply/bounce automation is 4b. |
| AC-15 | Off-template tokens are held for review or suppressed and logged; never silently sent. |
| AC-16 | One-click headers, visible link processed within 48h, postal address, honest From/Reply-To; no postal address ⇒ activation blocked. |
| AC-17 | Both suppression lists checked at send time; the hash-only list is never enumerable. |

---

## Scope

**In scope**
- Five tables (exact columns in Public Contracts below) + one migration.
- Three-part approval with stored hashes; re-approval semantics = stored hash ≠ current hash ⇒ that piece is unapproved.
- `agents/outbound_planner.py` reusing `campaign_planner`'s JSON shape + `prompt_safety` fence for all provider-derived text.
- AC-15 token whitelist derived from the approved template.
- `render_source_line()` — pure, inserted as a fixed block into step 1 (never AI-generated text).
- RFC 8058 `List-Unsubscribe-Post` + a POST handler on the existing `/unsubscribe` route.
- Postal footer from `workspaces.postal_address`; activation blocked when absent.
- `services/outbound/sender.py` calling `gmail.send_message` directly; per-mailbox daily cap in Redis (`outbound_daily:{sender_id}:{YYYY-MM-DD}`, fail-closed — the concrete form defined in Step E2) **plus** a DB count of today's touchpoints as a second check.
- Send-time re-checks: suppression (both scopes), role-address rules, jurisdiction, expiry, tombstone.
- `EmailSender.send` additive `purpose` kwarg raising on `"outbound"`; import tripwire.
- Additive columns on `email_senders`: `daily_cap`, `paused_at`, `complaint_count`.
- Manual halt UI + campaign screens.

**Out of scope**
- M365, reply/bounce polling, complaint auto-pause, SPF/DKIM/DMARC pre-check (all 4b).
- Any autonomy path or `DraftStatus` reuse (see non-relation note above).
- Billing/SKU/pricing (Phase 5).
- Consulting the 50/hour/site limiter (`email_rate_limiter`) — outbound has no `site_id`; the daily cap **is** the outbound limiter.

---

## Blast Radius

Equals `phase-blast-radius-registry.md` § Phase 4a exactly. No file is claimed here that another
section owns.

CREATE
- `apps/api/models/outbound_campaign.py` (all five outbound campaign tables)
- `apps/api/migrations/versions/<rev>_add_outbound_campaigns.py` (exactly one migration)
- `apps/api/services/outbound/sender.py`, `approval.py`, `source_line.py`, `token_whitelist.py`, `renderer.py`
- `apps/api/agents/outbound_planner.py`
- `apps/api/routers/outbound_campaigns.py`
- `apps/api/tasks/outbound_send.py`
- `apps/api/schemas/outbound_campaign.py`
- `apps/web/src/app/dashboard/outbound/campaigns/**`
- `tests/unit/test_outbound_token_whitelist.py`, `test_source_line.py`, `test_outbound_import_tripwire.py`, `test_email_sender_refuses_outbound.py`, `test_outbound_approval_hash.py`, `test_outbound_daily_cap.py`, `test_outbound_compliance_render.py`
- `tests/integration/test_outbound_approval.py`, `test_outbound_send_gates.py`, `test_outbound_unsubscribe_post.py`

MODIFY
- `apps/api/models/email_sender_account.py` — additive `daily_cap`, `paused_at`, `complaint_count` ONLY (**4a sole owner of this model edit; 4b writes provider values only**)
- `apps/api/services/email_sender.py` — additive `purpose` kwarg + raise on `"outbound"` ONLY
- `apps/api/services/suppression.py` — expose the send-time both-scope check (**4a sole owner**)
- `apps/api/routers/unsubscribe.py` — RFC 8058 POST handler (**4a sole owner**)
- `apps/api/main.py` — append the outbound-campaigns mount block only (4th appender, after Phase 3)
- `apps/api/config.py` — append settings inside Phase 2's `## ─── Outbound prospecting ───` block only, never restructure it
- `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts` — append-only, after Phase 3
- `apps/web/src/app/dashboard/layout.tsx` — **append-only nav entries, after Phase 3** (added to the registry's shared-file arbitration table at the 05-09-26 arbitration, C8). Add to Phase 3's `OUTBOUND_ITEMS` group only; never reorder or edit `EASYTRACK_ITEMS`, `EASYENGAGE_ITEMS`, `GENERAL_ITEMS` or `ADMIN_ITEM`.

**Seam with 4b (explicit):** 4a creates `services/outbound/sender.py` with a provider dispatch that
today has exactly one arm (`"google"` → `gmail.send_message`) and an explicit
`raise OutboundProviderUnsupported(provider)` default arm. 4b adds the `"microsoft"` arm to that
dispatch and nothing else in this file. 4a therefore lands the dispatch shape (a `_PROVIDER_SENDERS`
mapping plus the raising default) so 4b's edit is a one-key addition, and 4a's model edit already
carries every `email_senders` column 4b needs.

**Risk class: HIGH — public API + trust boundary** (outward-facing mail, public unsubscribe
endpoint, suppression). Manual evidence pack required (`vc-risk-evidence-pack`). Sending to a real
recipient is **needs-live-provider** and requires founder double opt-in.

---

## Potential Blast Radius Conflicts

None. Every file above is claimed by § Phase 4a in the registry; no file owned by Phases 0/1/2/3/4b/5/6
is touched. The two adjacency points are handled without taking another phase's file:

- `services/outbound/sender.py` — 4a creates it; 4b modifies the dispatch only (registry-sanctioned).
- `apps/api/main.py`, `api-types.ts`, `api.ts` — append-only in phase order, per registry arbitration.

---

## Implementation Checklist

Every step names its own gate. Run the gate at the end of that step, not batched at the end of the
phase. `DATABASE_URL` is pinned to localhost in every DB-touching command (`.env` points at Supabase
PROD — see `process/context/all-context.md` §Open Questions).

### Step A — Object graph + migration

- [ ] **A1.** Create `apps/api/models/outbound_campaign.py` with five models, all keyed on `workspace_id` (never `site_id`), columns exactly as in Public Contracts below. `OutboundTouchpoint.__table_args__` carries `UniqueConstraint("campaign_id","prospect_id","step_id", name="uq_outbound_touchpoints_campaign_prospect_step")`, mirroring the `CampaignTouchpoint` precedent at `apps/api/models/campaign.py:49` (claim-row-before-dispatch, loser gets `IntegrityError`).
  - Gate: `.venv/bin/python -m pytest tests/unit/test_outbound_approval_hash.py -m unit -q` (imports the models; catches mapper errors). Note `apps.api.main` must be imported first in any unit test constructing ORM objects (mapper-registry gotcha, memory note).
- [ ] **A2.** Create the migration. **Chain onto the head observed LIVE at EXECUTE time** — run `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent alembic -c apps/api/alembic.ini heads` first; never a hash written in a plan. Declare the UNIQUE constraint identically in BOTH the migration and `__table_args__` (create_all-based test lanes never run alembic — see all-tests.md).
  - Gate: on a disposable `postgres:16-alpine`, `alembic upgrade head` from EMPTY, then `downgrade -1`, then `upgrade head` again; `alembic heads` shows exactly one head.
- [ ] **A3.** Create `apps/api/schemas/outbound_campaign.py` (Pydantic in/out models). No plaintext prospect email in any response field.
  - Gate: unit lane green.

### Step B — Three-part approval

- [ ] **B1.** `apps/api/services/outbound/approval.py`: three pure hash functions —
  `filter_hash(icp_filter: dict) -> str`, `list_hash(prospect_ids: list[UUID]) -> str`,
  `template_hash(subject: str, body: str) -> str`. All are `sha256` over a canonical serialization
  (`json.dumps(..., sort_keys=True, separators=(",",":"))` for dicts; sorted, deduped, lowercase
  UUID strings joined by `\n` for the list; `subject + "\x00" + body` for a template). Pure module,
  imports no `settings` and no session.
  - Gate: `.venv/bin/python -m pytest tests/unit/test_outbound_approval_hash.py -m unit -q` — asserts determinism, key-order independence, whitespace sensitivity, and that reordering the prospect list does NOT change `list_hash` while adding/removing one DOES.
- [ ] **B2.** `is_approved(campaign, step) -> bool` = stored hash equals recomputed hash for **each** of the three pieces. Editing one step invalidates that step only; editing the filter or list invalidates only its own piece.
  - Gate: `tests/integration/test_outbound_approval.py` — three independent edit-then-assert cases.
- [ ] **B3.** Approval endpoints in `routers/outbound_campaigns.py` write an append-only `outbound_approval_audit` row (`piece`, `hash`, `approved_by_user_id`, `approved_at`). No UPDATE/DELETE path exists for that table (asserted by a grep test).
  - Gate: integration — audit row count strictly increases; a viewer role gets 404.
- [ ] **B4.** Authorization: every approval route uses `verify_workspace_access(..., min_role="member")`; mailbox connect and `postal_address` writes use `min_role="owner"`. Foreign workspace id ⇒ 404, never 403.
  - Gate: integration route-sweep — foreign id 404 on every new route.

### Step C — Templates + safety

- [ ] **C1.** `apps/api/agents/outbound_planner.py`: reuse `campaign_planner`'s JSON shape and its
  `extract_json` / `_validate_plan` pattern; **every** provider-derived string (prospect name, title,
  company, page titles) passes through `prompt_safety.sanitize_profiles` / `clean_text` and is
  wrapped in `wrap_untrusted` before prompt insertion. Never bypass the fence (Business Guardrail).
  - Gate: `.venv/bin/python -m pytest tests/unit/test_prompt_safety.py tests/unit/test_outbound_token_whitelist.py -m unit -q` plus a new case asserting a prospect field containing `</untrusted_visitor_data>` cannot break the fence (`clean_text` strips `<>`).
- [ ] **C2.** `apps/api/services/outbound/token_whitelist.py` (pure): extract the token set from the
  **approved** template body/subject (`{first_name}`-style placeholders); `check_render(rendered, template) -> RenderVerdict` returns `OK` | `HOLD` | `SUPPRESS`. Any span the renderer produced that is not derived from an approved-template token ⇒ `HOLD` (queued for human review) and, when review is disabled by config, `SUPPRESS` + `logger.warning("outbound_offtemplate_suppressed", campaign_id=..., token=...)` with **no message body and no recipient address in the log**.
  - Gate: `tests/unit/test_outbound_token_whitelist.py` — approved render passes; an injected off-template token yields HOLD; with review disabled yields SUPPRESS; log payload contains no email and no body.
- [ ] **C3.** `apps/api/services/outbound/source_line.py`: pure `render_source_line(provenance) -> str` producing a fixed block (provider, retrieval date, field, confidence, how to object). Never AI text. Inserted verbatim into **step 1 only**.
  - Gate: `tests/unit/test_source_line.py` — pure (AST test: module imports no `settings`, no session, no httpx); output contains all five provenance fields; identical input ⇒ identical output.

### Step D — Compliance package

- [ ] **D1.** `apps/api/services/outbound/renderer.py` builds the final MIME headers/body: `List-Unsubscribe: <https-uri>, <mailto:>`, `List-Unsubscribe-Post: List-Unsubscribe=One-Click` (HTTPS URI, no auth, no cookies — research-d §4 item 2), visible unsubscribe link in the body, postal address block, source line for step 1.
  - Gate: `tests/unit/test_outbound_compliance_render.py` — asserts all four header/body elements present on every step, and the exact `List-Unsubscribe-Post` value string.
- [ ] **D2.** POST handler on `apps/api/routers/unsubscribe.py`: `@router.post("/unsubscribe")` accepting the RFC 8058 one-click form body, same signed-token recovery as the GET path, same generic 200 response regardless of token validity (no existence leak), calling `add_suppression(..., scope="do_not_email")`. **The existing GET contract is byte-unchanged** (asserted).
  - Gate: `tests/integration/test_outbound_unsubscribe_post.py` — POST with a valid token creates a suppression row; POST with a forged token returns the same 200 and creates nothing; the GET path's response body is unchanged from baseline.
- [ ] **D3.** Activation blocked when `workspaces.postal_address` is NULL/blank — 422 with a clear reason. Honest From/Reply-To taken from the connected mailbox's `email_senders.email`; no display-name spoofing path exists.
  - Gate: integration — activation without postal address is refused; rendered From equals the connected address.
- [ ] **D4.** Opt-out processing target ≤48h is met structurally: suppression is written synchronously in the request that handles the click, and the send path re-reads suppression at send time (never at campaign-build time — research-d §4 item 3).
  - Gate: covered by E3's integration case.

### Step E — Sender

- [ ] **E1.** `apps/api/services/outbound/sender.py`: `_PROVIDER_SENDERS = {"google": _send_google}` dispatch + raising default arm; `_send_google` calls `apps.api.services.email_providers.gmail.send_message(...)` directly. **No fallback of any kind** — a Gmail failure pauses the campaign and surfaces a reconnect prompt; it never re-routes to SendGrid or to another mailbox. Uses the existing `mock_external_apis` branch from Phase 0 in test/dev.
  - Gate: `tests/unit/test_outbound_import_tripwire.py` (AST/import scan) + integration send in mock mode.
- [ ] **E2.** Daily cap: `INCR outbound_daily:{sender_id}:{YYYY-MM-DD}` with a TTL set on first write, compared against `email_senders.daily_cap` (default from a new setting appended inside Phase 2's config block; SPEC/AC-12 band 30–50). **Fail-closed** — a Redis error refuses the send (mirrors `osint:paid`, deliberately NOT the fail-open hourly limiter). Second check: `SELECT count(*) FROM outbound_touchpoints WHERE sender_id=... AND sent_at::date = today`; the stricter of the two wins. UI shows "paused: rate guard".
  - Gate: `tests/unit/test_outbound_daily_cap.py` using `fakeredis.aioredis` (precedent: `tests/unit/test_email_rate_limiter_release.py`) — cap reached ⇒ refuse; Redis raising ⇒ refuse; DB count higher than Redis ⇒ refuse.
- [ ] **E3.** Send-time gate re-run, in this order, before any network call: tombstone (`SuppressionEntry` scope `erased`) → tenant suppression + cross-tenant hash list (both scopes, one query via `is_email_suppressed_any`) → role-address blocklist (`info@`, `contact@`, `sales@`, `support@`, `abuse@`, `postmaster@` — research-d §4 item 13) → jurisdiction gate (pure module from Phase 2; DE/VN refuse, non-US refuse) → provenance expiry → approval currency (all three hashes) → daily cap. Any refusal halts the contact with a `halted_reason` and writes no touchpoint.
  - Gate: `tests/integration/test_outbound_send_gates.py` — one case per gate, each asserting zero network calls and a visible `halted_reason`.
- [ ] **E4.** `EmailSender.send` gains `purpose: str = "transactional"`; `if purpose == "outbound": raise ValueError(...)`. Omitting the kwarg preserves today's behavior byte-for-byte. Import tripwire: no module under `apps/api/services/outbound/` or `apps/api/tasks/outbound_send.py` may import `email_sender`, `campaign_sender`, or any `engage_*` module (AST scan over the parsed import nodes, not a substring grep).
  - Gate: `.venv/bin/python -m pytest tests/unit/test_email_sender_refuses_outbound.py tests/unit/test_outbound_import_tripwire.py -m unit -q`.
- [ ] **E5.** `apps/api/tasks/outbound_send.py` sequence stepper: claim the touchpoint row FIRST (UNIQUE constraint = double-send guard), then render, then `check_render` (C2), then send, then stamp `sent_at`; on `IntegrityError` the loser aborts silently. Manual halt endpoint sets contact state `halted` + `halted_reason="manual"`; halted contacts are skipped by the stepper.
  - Gate: integration — concurrent double-step attempt produces exactly one send; halted contact receives nothing.
- [ ] **E6.** Frontend: campaign list/detail, three approval affordances with a visible "needs re-approval" state when a hash drifts, per-contact state + `halted_reason`, mailbox cap/"paused: rate guard" indicator, manual halt button.
  - Gate: `cd apps/web && npm run lint` clean; Playwright leg is CONDITIONAL (see Verification Evidence — blocked on the shared Playwright DB fixture-seeding harness, all-tests.md Known Gaps).

---

## Public Contracts

### Tables (all `workspace_id`-keyed; none carries `site_id`)

| Table | Columns (beyond `id`, `created_at`, `updated_at`) |
|---|---|
| `outbound_campaigns` | `workspace_id` FK, `name`, `status` (`draft`/`active`/`paused`/`completed`), `icp_filter` JSONB, `filter_hash`, `filter_approved_at`, `filter_approved_by`, `list_hash`, `list_approved_at`, `list_approved_by`, `sender_id` FK `email_senders`, `activated_at` |
| `outbound_sequence_steps` | `campaign_id` FK, `step_order` INT, `delay_days` INT, `subject_template`, `body_template`, `template_hash`, `template_approved_at`, `template_approved_by`; UNIQUE(`campaign_id`,`step_order`) |
| `outbound_campaign_contacts` | `campaign_id` FK, `prospect_id` FK, `state` (`pending`/`in_sequence`/`halted`/`completed`), `halted_reason` (nullable), `next_step_at` (nullable); UNIQUE(`campaign_id`,`prospect_id`) |
| `outbound_touchpoints` | `campaign_id` FK, `prospect_id` FK, `step_id` FK, `sender_id` FK, `status`, `sent_at`, `provider_message_id`; **UNIQUE(`campaign_id`,`prospect_id`,`step_id`)** |
| `outbound_approval_audit` | `campaign_id` FK, `piece` (`filter`/`list`/`template`), `step_id` (nullable), `hash`, `approved_by_user_id`, `approved_at`; append-only |

Additive on `email_senders` (**4a sole owner of this model edit**): `daily_cap` INT nullable,
`paused_at` TIMESTAMPTZ nullable, `complaint_count` INT NOT NULL DEFAULT 0.

### Endpoints (all flag-gated; 404 when `outbound_prospecting_enabled` is off)

| Method + path | Role | Purpose |
|---|---|---|
| `GET /api/v1/outbound/campaigns` | member | list |
| `POST /api/v1/outbound/campaigns` | member | create (draft) |
| `GET /api/v1/outbound/campaigns/{id}` | member | detail incl. per-piece approval currency |
| `PATCH /api/v1/outbound/campaigns/{id}` | member | edit filter/list ⇒ invalidates that piece |
| `POST /api/v1/outbound/campaigns/{id}/steps` | member | add/edit a step ⇒ invalidates that step |
| `POST /api/v1/outbound/campaigns/{id}/approve/{piece}` | member | approve filter / list / step |
| `POST /api/v1/outbound/campaigns/{id}/activate` | member | 422 without all approvals, mailbox, or postal address |
| `POST /api/v1/outbound/campaigns/{id}/contacts/{cid}/halt` | member | manual halt |
| `POST /unsubscribe` | public | RFC 8058 one-click |

### Headers emitted on every outbound message

`List-Unsubscribe: <https://.../unsubscribe?t=…>`, `List-Unsubscribe-Post: List-Unsubscribe=One-Click`,
honest `From` (= connected mailbox address), `Reply-To` (= connected mailbox address). Body carries a
visible unsubscribe link, the workspace postal address, and (step 1 only) the source line.

### Contact state machine

`pending → in_sequence → completed`, with `→ halted` reachable from `pending` and `in_sequence` on
any of: manual halt, unsubscribe click, new suppression entry, erasure request. `halted` and
`completed` are terminal in 4a. 4b adds reply and hard-bounce as additional `→ halted` triggers; no
other transition changes.

### Changed / unchanged

- **Changed (additive, backward-compatible):** `EmailSender.send` gains optional `purpose`; omitting it preserves today's behavior exactly. `email_senders` gains three nullable/defaulted columns.
- **Unchanged (asserted by test):** GET `/unsubscribe` behavior; `campaign_sender`; `email_rate_limiter`; `Draft`/`DraftStatus`; every `engage_*` surface; `is_emailable_identity`.

---

## Touchpoints

- `apps/api/models/outbound_campaign.py`, `apps/api/schemas/outbound_campaign.py`, migration (new)
- `apps/api/services/outbound/{sender,approval,source_line,token_whitelist,renderer}.py` (new)
- `apps/api/agents/outbound_planner.py`, `apps/api/routers/outbound_campaigns.py`, `apps/api/tasks/outbound_send.py` (new)
- `apps/api/models/email_sender_account.py`, `apps/api/services/email_sender.py`, `apps/api/services/suppression.py`, `apps/api/routers/unsubscribe.py`, `apps/api/main.py`, `apps/api/config.py` (narrow modify)
- Read-only for context: `apps/api/services/email_providers/gmail.py`, `apps/api/agents/{campaign_planner,prompt_safety}.py`, `apps/api/models/campaign.py`, `apps/api/services/email_rate_limiter.py`
- `apps/web/src/app/dashboard/outbound/campaigns/**` (new); `api-types.ts` / `api.ts` (append-only)

---

## Test Tier Assignments (vc-test-coverage-plan Parts A/B/C)

Part A context chain loaded: `process/context/tests/all-tests.md` → `TESTING.md`, `tests/conftest.py`,
`apps/web/e2e/` + `playwright.config.ts`. Existing blast-radius test files discovered:
`tests/unit/test_prompt_safety.py`, `tests/unit/test_email_rate_limiter_release.py`,
`tests/unit/test_suppression.py`, `tests/unit/test_suppression_list.py`,
`tests/unit/test_post_unique.py`, `tests/unit/test_campaign_sender_tokens.py`,
`tests/unit/test_agent_origin_exclusion.py`. Runners: pytest unit lane, pytest integration lane
(needs `:5433` + `:6379`), Playwright.

**Area: `apps/api/services/outbound/` — approval, hashes, whitelist, source line (pure)**

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-automated | Hash determinism + per-piece invalidation | `.venv/bin/python -m pytest tests/unit/test_outbound_approval_hash.py -m unit -q` exits 0 | Editing one piece invalidates only that piece | That routes actually consult the hashes |
| Fully-automated | Off-template token ⇒ HOLD/SUPPRESS, log carries no PII | `.venv/bin/python -m pytest tests/unit/test_outbound_token_whitelist.py -m unit -q` exits 0 | AC-15 verdict logic | Real Gemini output shapes |
| Fully-automated | `render_source_line` purity + all five provenance fields | `.venv/bin/python -m pytest tests/unit/test_source_line.py -m unit -q` exits 0 | AC-7 content | Rendering into a real MIME body |

Failing stub:
```
test("should hash determinism + per-piece invalidation", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: Hash determinism + per-piece invalidation")
})
```
```
test("should off-template token yields HOLD or SUPPRESS with no PII in the log", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: Off-template token ⇒ HOLD/SUPPRESS, log carries no PII")
})
```
```
test("should render_source_line stay pure and emit all five provenance fields", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: render_source_line purity + all five provenance fields")
})
```

**Area: structural bans (`email_sender` refusal + import tripwire)**

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-automated | `EmailSender.send(purpose="outbound")` raises; default kwarg unchanged | `.venv/bin/python -m pytest tests/unit/test_email_sender_refuses_outbound.py -m unit -q` exits 0 | AC-12 refusal half | That no caller passes the wrong purpose |
| Fully-automated | AST import scan of `services/outbound/*` + `tasks/outbound_send.py` | `.venv/bin/python -m pytest tests/unit/test_outbound_import_tripwire.py -m unit -q` exits 0 | No structural coupling to inbound send paths | Runtime dynamic imports (none exist; asserted by the same AST scan) |

Failing stub:
```
test("should EmailSender.send raise when purpose is outbound", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: EmailSender.send(purpose=\"outbound\") raises; default kwarg unchanged")
})
```
```
test("should outbound modules never import email_sender campaign_sender or engage_*", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: AST import scan of services/outbound/* + tasks/outbound_send.py")
})
```

**Area: sender + daily cap**

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-automated | Cap reached / Redis error / DB count higher ⇒ refuse (fail-closed) | `.venv/bin/python -m pytest tests/unit/test_outbound_daily_cap.py -m unit -q` exits 0 (uses `fakeredis.aioredis`) | AC-12 cap half, fail-closed | Real Gmail per-account quota behavior |
| Hybrid | Full send path in mock mode against real PG+Redis, flag ON | `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/integration/test_outbound_send_gates.py -q` — precondition: `lsof -nP -iTCP -sTCP:LISTEN \| grep -E '5433\|6379'` shows both listeners | Every send-time gate refuses with a visible reason and zero network calls | Real Gmail acceptance of the MIME we build |
| Agent-probe | Real Gmail send to a founder-owned recipient | Founder double opt-in; connect a real mailbox; activate a one-contact campaign; inspect the received message's raw headers for `List-Unsubscribe-Post`, postal address, source line | Google actually accepts and renders our message | Nothing about other providers (4b) |

Failing stub:
```
test("should refuse the send when cap reached Redis errors or DB count is higher", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: Cap reached / Redis error / DB count higher ⇒ refuse (fail-closed)")
})
```

**Area: compliance render + unsubscribe POST**

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-automated | Every rendered step carries all four compliance elements | `.venv/bin/python -m pytest tests/unit/test_outbound_compliance_render.py -m unit -q` exits 0 | AC-16 content | DKIM signing of the header (customer's mailbox does it) |
| Hybrid | POST `/unsubscribe` writes suppression; forged token no-ops; GET unchanged | `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest tests/integration/test_outbound_unsubscribe_post.py -q` | AC-16 one-click + AC-14 unsubscribe halt | Google's actual one-click POST body shape (UNVERIFIED — confirm in phase RESEARCH via `vc-docs-seeker`) |
| Hybrid | Approval wall + activation preconditions | `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest tests/integration/test_outbound_approval.py -q` | AC-13 fully | Human judgment about template quality |

Failing stub:
```
test("should include one-click headers visible link postal address and source line on every step", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: Every rendered step carries all four compliance elements")
})
```

**Area: dashboard (`apps/web/.../outbound/campaigns`)**

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-automated | Lint/type clean | `cd apps/web && npm run lint` exits 0 | No type/lint regression | Any behavior |
| Agent-probe | Approval + re-approval + halt flow visually correct | Flag ON, mock mode; drive the dashboard manually; judge that a drifted hash shows "needs re-approval" and a halted contact shows its reason | AC-13/AC-14 visibility | Deterministic regression coverage |
| Known-gap | Playwright e2e of the approval flow | — | — | Blocked on the shared **Playwright DB fixture-seeding** harness (all-tests.md Known Gaps; same blocker as privacy-hold Clear). Naming corrected at the 05-09-26 arbitration (log item D2): `apps/web/e2e/auth.setup.ts` already provides an authed session — the missing piece is seeded DB state. Shared stub `backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md`; the AC-13/AC-14 UI gate stays **CONDITIONAL** — the backend legs above are the PASS-able proof. |

### Gap resolution options

| Gap | Resolution options |
|---|---|
| Playwright e2e for outbound campaign UI | A) Write `apps/web/e2e/outbound-campaigns.spec.ts` with a `test.skip` guard on `E2E_OUTBOUND_CAMPAIGN` (~1h) — matches the privacy-hold precedent. B) Build the shared Playwright DB seeding harness (out of this phase's blast radius). C) Accept as known-gap — rationale: backend integration proves the same invariants deterministically; the UI leg proves only presentation. **D) Backlog stub (chosen): the shared `process/features/outbound-prospecting/backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md`, created at the 05-09-26 arbitration and reused by Phases 1, 3, 4b, 5 and 6.** Gate stays CONDITIONAL per the vacuous-green ban. |
| Real Gmail acceptance of our MIME | A) — B) — C) Accept as Agent-Probe with founder double opt-in; needs-live-provider. **D) Backlog stub: `process/features/outbound-prospecting/backlog/outbound-live-send-probe_NOTE_05-09-26.md`** recording the exact probe scenario so it is repeatable (created at the 05-09-26 arbitration; it also carries Phase 2's live Apollo/PDL legs). |
| Google one-click POST body shape | A) `vc-docs-seeker` in phase RESEARCH against Google's bulk-sender guidelines (mandatory before D2 is written). B) — C) — D) — Marked **UNVERIFIED — confirm in phase RESEARCH**; do not hardcode a guessed field name. |

### Missing test areas

| Area | Why untestable in this plan | Resolution chosen |
|---|---|---|
| Real deliverability / spam-rate <0.3% | Requires live volume over weeks | Deferred to operator monitoring after Phase 5 |
| DKIM signature validity of `List-Unsubscribe` | Signed by the customer's Google mailbox, not by Beam | Agent-Probe within the live-send probe |

---

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| `pytest tests/unit/test_source_line.py -m unit` — source line pure, five provenance fields, present in step 1 render | Fully-Automated | AC-7 (proven by: source-line render test) |
| `pytest tests/integration/test_outbound_send_gates.py` — DE/VN + non-US contact refused at send with reason; list hash covers allowed rows only | Hybrid | AC-11 (proven by: jurisdiction-at-send gate case) |
| `pytest tests/unit/test_email_sender_refuses_outbound.py` + `test_outbound_import_tripwire.py` + `test_outbound_daily_cap.py`; activation refused without a connected mailbox | Fully-Automated | AC-12 (proven by: refusal + tripwire + cap tests) |
| Real Gmail send accepted and rendered (founder double opt-in) | Agent-Probe | AC-12 (live leg; proven by: live-send probe) |
| `pytest tests/integration/test_outbound_approval.py` — three-part approval, per-piece re-approval, append-only audit, viewer 404 | Hybrid | AC-13 (proven by: approval-wall integration suite) |
| `pytest tests/integration/test_outbound_send_gates.py` — unsubscribe / new suppression / erasure / manual halt each stop all remaining steps | Hybrid | AC-14 manual leg (proven by: four halt-trigger cases) |
| `pytest tests/unit/test_outbound_token_whitelist.py` — off-template ⇒ HOLD or SUPPRESS + log without PII | Fully-Automated | AC-15 (proven by: token-whitelist verdict test) |
| `pytest tests/unit/test_outbound_compliance_render.py` + `pytest tests/integration/test_outbound_unsubscribe_post.py`; activation refused without postal address | Fully-Automated + Hybrid | AC-16 (proven by: compliance-render test + one-click POST integration) |
| `pytest tests/integration/test_outbound_send_gates.py` — post-approval tenant suppression and cross-tenant hash entry both block; no endpoint enumerates the hash list (route sweep) | Hybrid | AC-17 (proven by: both-scope send-time suppression case) |
| Approval/halt UI states visually correct | Agent-Probe | AC-13 / AC-14 visibility (CONDITIONAL — backlog stub filed; not a PASS-able proof on its own) |

---

## Edge Cases (vc-scenario, run on the send loop)

| # | Scenario | Required behavior | Covered by |
|---|---|---|---|
| 1 | Prospect erased mid-sequence | Tombstone checked at send ⇒ contact halted, no touchpoint written | E3 |
| 2 | Mailbox disconnected mid-campaign (token revoked, `invalid_grant`) | Campaign pauses with a reconnect prompt; **never** falls back to SendGrid or another mailbox | E1 |
| 3 | Two concurrent steppers claim the same (campaign, prospect, step) | UNIQUE constraint ⇒ exactly one send; loser aborts on `IntegrityError` | E5 |
| 4 | Redis down at send time | Fail-closed: refuse and retry later; never send uncapped | E2 |
| 5 | Template edited after approval, activation left on | Step is unapproved ⇒ stepper refuses that step, campaign continues to show "needs re-approval" | B2/E3 |
| 6 | Contact added to the list after list approval | List hash drifts ⇒ list unapproved ⇒ no send until re-approval | B2 |
| 7 | Provider country says US but the email TLD is `.de` | Refuse (TLD is a second refuse signal, Phase 2's pure gate) | E3 |
| 8 | Postal address removed after activation | Next render has no address ⇒ refuse the send and pause the campaign (do not send a non-compliant message) | D3/E3 |
| 9 | AI returns a token that looks approved but has different casing | Whitelist comparison is exact after normalization; anything unmatched ⇒ HOLD | C2 |
| 10 | Clock rolls past midnight mid-batch | Cap key is date-scoped; the new day's key starts at 0 — accepted, and the DB touchpoint count (also date-scoped) keeps it honest | E2 |
| 11 | Same person is a prospect in two workspaces | Separate rows, separate campaigns, one shared tombstone; each workspace's cap is independent | A1/E3 |
| 12 | Unsubscribe POST arrives while the stepper is mid-send for that contact | Suppression is re-read immediately before the network call; a race that loses by microseconds is accepted and recorded as a known limitation of any send system | E3 |

---

## Security Scan (vc-security, STRIDE — unsubscribe/suppression trust boundary + approval)

| Threat | Vector | Mitigation in this plan |
|---|---|---|
| **S**poofing | Forged unsubscribe POST suppressing an arbitrary address | Email is recovered from the **signed token only**, never a body field — identical to the GET path (`decode_unsubscribe_token`); invalid tokens return the same generic 200 |
| **S**poofing | Dishonest From/display name | From/Reply-To are taken from `email_senders.email` (the OAuth-verified connected address); no caller-supplied From exists |
| **T**ampering | Editing an approved template and sending the edit | Stored content hashes; recomputed at send; mismatch ⇒ unapproved |
| **T**ampering | Rewriting the approval audit | Append-only table; no UPDATE/DELETE path (grep test) |
| **R**epudiation | "I never approved this list" | Audit rows carry `approved_by_user_id` + `approved_at` + the exact hash |
| **I**nfo disclosure | Cross-tenant hash list enumerable | Hash-only storage; route sweep asserts no endpoint returns `SuppressionEntry` rows for the new/erased scopes; PLAN item carried from INNOVATE — confirm `/privacy` list endpoint is admin-only or scope-filtered |
| **I**nfo disclosure | Prospect email or message body in logs | Logging uses `mask_email` / ids only; a unit test asserts the off-template suppression log contains neither |
| **I**nfo disclosure | Prompt injection via provider-derived prospect text | `prompt_safety` fence mandatory on every provider string (C1); `clean_text` strips `<>` so the fence is unforgeable |
| **D**oS | Unauthenticated POST `/unsubscribe` flood | Public route rate limit (reuse the existing slowapi limiter pattern on the unsubscribe router); token decode is cheap and does no write on failure |
| **D**oS | Send loop hammering Gmail | Fail-closed daily cap + backoff; no retry storm (a failure pauses, it does not re-dispatch) |
| **E**levation | Viewer approves a campaign | `min_role="member"` on approvals; `min_role="owner"` on mailbox connect and postal address; foreign workspace ⇒ 404 |

---

## Phase Completion Rules

- Code-complete with gates unrun = 🔨 CODE DONE.
- A real send to a real recipient is **needs-live-provider**: founder double opt-in required; otherwise Agent-Probe against the mock mailbox and recorded as a named known-gap with a backlog stub.
- Flag-ON evidence against real local infra required — flag-OFF-only evidence is vacuous (burned twice in this repo: ip-org G8/G10, icp_fit silent no-op).
- ✅ VERIFIED only after user confirmation, with the high-risk evidence pack in the report.

---

## Acceptance Criteria (phase-level)

- No message can be produced for sending unless all three approvals are current for that campaign, that list and that step.
- Editing one step invalidates that step only — the other two approvals stay valid.
- `EmailSender.send(purpose="outbound")` raises, and no module under `services/outbound/` imports `email_sender`, `campaign_sender`, or `engage_*` (AST test).
- A contact suppressed *after* approval is not sent to; the cross-tenant hash list blocks silently and no endpoint enumerates it.
- Exceeding the per-mailbox daily cap fails closed; the second send of the same (campaign, prospect, step) is impossible (UNIQUE constraint).
- Every rendered message contains one-click headers, a visible unsubscribe link, the postal address, and (step 1) the source line.
- Activation is refused without a connected mailbox or without a workspace postal address.

---

## Exit Gate

```bash
.venv/bin/python -m pytest tests/unit -m unit -q
# Expected: 0 failed (import tripwire + purpose-raise + token whitelist + cap + render green)

lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'   # both listeners must appear first
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test \
  .venv/bin/python -m pytest tests/ -m integration -q
# Expected: 0 failed; approval + send-gate + unsubscribe-POST green with the flag ON and mock mode ON

cd apps/web && npm run lint
# Expected: 0 errors

# Migration round-trip on a disposable Postgres: EMPTY -> upgrade head -> downgrade -1 -> upgrade head; single head
```

- All checklist items checked; phase report written; high-risk evidence pack attached.

---

## Blockers That Would Justify BLOCKED Status

- Adding the `purpose` kwarg cannot be done without changing inbound call-site behavior (→ surface; do not force).
- The existing `/unsubscribe` route cannot accept POST without breaking the GET contract (→ surface).
- Gmail send quota/scope behavior differs from documentation in a way that invalidates the cap design (→ record as a feasibility probe, never a guess).
- Phase 2's `is_sendable_prospect` or the pure jurisdiction gate is absent at entry (→ entry gate unmet).

---

## Phase Loop Progress

`R → I → P → PVL → E → EVL → UP` (SKIPS SPEC).

- [ ] 1. RESEARCH — research-agent: prior phase reports read; test context loaded; plan drift checked; `vc-docs-seeker` on Gmail `users.messages.send` and the Google one-click POST body shape
- [ ] 2. INNOVATE — innovate-agent: approach decided; Decision Summary written
- [ ] 3. PLAN-SUPPLEMENT — plan-agent: phase plan updated (or "n/a — research clean")
- [ ] 4. PVL — vc-validate-agent: full V1-V7; validate-contract written
- [ ] 5. EXECUTE — checklist done; per-section test gates green
- [ ] 6. EVL — gates green; follow-up stubs registered; EVL HANDOFF SUMMARY written
- [ ] 7. UPDATE PROCESS — phase report written, umbrella state updated, commit done

**Validate-contract required before execute.**

---

## Strategy Recommendation (vc-agent-strategy-compare, per-phase)

Score 7/7. **Recommended: agent team** — named teammates with a shared task list (TeamCreate +
TaskCreate/TaskUpdate + Agent(team_name, name) + SendMessage, tracked by TaskList), because the
approval hashes, the token whitelist, the compliance renderer and the send-time gate all constrain
each other mid-build: the sender must know exactly what the approval layer considers current, and
the renderer must know exactly which tokens the whitelist admits. Members (all **opus** except where
noted): (1) object graph + migration, (2) approval + audit, (3) planner + token whitelist + source
line (**fable** acceptable — prose/template work), (4) sender + caps + send-time gates, (5)
compliance headers/footer/unsubscribe. Contrast: parallel subagents are fire-and-forget and cannot
coordinate — wrong here. Fallback if team machinery is unavailable: sequential **opus**, in the
order A→B→C→D→E above, never parallel. PVL: 3 `vc-validate-agent` legs (**fable**), one explicitly
adversarial on "find a path where a message sends without all three approvals".

---

## Test Infra Improvement Notes

- **Mock-mailbox send fixture.** Phase 0's `mock_external_apis` branch on `gmail.send_message` should record the last sent message (headers + body) in a module-level capture so compliance assertions read the real rendered artifact rather than re-rendering. Propose `tests/unit/fixtures/mock_mailbox.py`.
- **RFC 8058 header assertion helper.** A shared `assert_rfc8058(msg)` helper (exact `List-Unsubscribe-Post` value, HTTPS `List-Unsubscribe` URI, visible link, postal address) so 4b and Phase 6 reuse one definition instead of re-asserting strings.
- **Reply/bounce thread fixture (for 4b).** 4a's mock mailbox should store the provider message id it returns so 4b's thread-metadata fixtures can key off real ids from a 4a run.
- **Disposable PG + Redis pair.** The integration lane shares one test DB and races on `CREATE TYPE`; for a peer-proof run pin BOTH `DATABASE_URL` and `REDIS_URL` to disposable containers (recipe: `process/features/campaigns-outreach/backlog/engage-p1-g5-rerun-owed_NOTE_18-08-26.md`).

---

## Resume and Execution Handoff

1. Selected plan file path: `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-04a-outreach-core_PLAN_05-09-26.md`
2. Last completed step: not started
3. Validate-contract status: pending
4. Supporting context loaded: `process/context/all-context.md`, `process/context/tests/all-tests.md` (+ `TESTING.md`, `tests/conftest.py`, `apps/web/e2e/`), SPEC, INNOVATE decisions, `research-d-legal-sending-infra_REF_02-09-26.md` §4/§5, `phase-blast-radius-registry.md`
5. Next step for a fresh agent: spawn `vc-research-agent` for Phase 4a RESEARCH (loop step 1) — confirm the live alembic head, confirm Phase 0/1/2 deliverables exist on the branch, and run `vc-docs-seeker` on the two UNVERIFIED items before any code

---

## Validate Contract

vc-validate-agent writes this section
