---
name: plan:outbound-prospecting-phase-04b-mailbox-signals
description: "Outbound Prospecting — Phase 4b: Microsoft 365 mailbox provider, outbound read-scope consent + thread-metadata polling for automatic reply/bounce halts, complaint auto-pause, SPF/DKIM/DMARC pre-check"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: plan
  feature: outbound-prospecting
  phase: 4b
---

# Phase 4b — Mailbox Providers + Signals

**Program:** outbound-prospecting
**Umbrella plan:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting-umbrella_PLAN_05-09-26.md`
**Date**: 05-09-26
**Status**: ⏳ PLANNED
**Complexity**: COMPLEX (phase of a phase program)
**Phase status:** ⏳ PLANNED
**Report destination:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-04b-mailbox-signals_REPORT_05-09-26.md`
**Execute anchor:** this file is the primary execute anchor for this phase; supporting phase files (context only, never execute targets) are the umbrella plan and `phase-blast-radius-registry.md`.

**depends-on:** Phase 4a. **parallel-safe with:** Phase 5.

---

## Session Goal

Give outbound a second mailbox provider and the two signals the send-only scope cannot see. Add
Microsoft 365 as a sending mailbox; add a **separate, minimal read-scope consent on the outbound
mailbox only** so Beam can observe replies and hard bounces on threads it created; convert those two
signals into automatic contact halts; auto-pause a mailbox whose complaint count crosses the
threshold; and refuse to activate a campaign whose sending domain fails SPF/DKIM/DMARC.

**Observable outcome:** with the flag ON, mock mode ON and mock thread fixtures, a reply on a
Beam-created thread and a hard-bounce DSN each halt every remaining step for that contact and are
visible on the contact — while the inbound Connect-Gmail consent scope string is byte-unchanged and
no test can find a persisted or logged message body.

**TL;DR:** 4b closes AC-14's automatic half and adds M365, without widening the inbound consent and
without ever storing a message body.

---

## Overview

Phase 4b closes hidden requirement **G-7**. Beam's Connect-Gmail consent requests `gmail.send` only
(`apps/api/services/email_providers/gmail.py:29` — `SCOPES = ["openid","email",".../gmail.send"]`),
and Microsoft `Mail.Send` is the same shape. With send-only scopes Beam **cannot** observe replies or
hard bounces (mailer-daemon DSNs land in the customer's mailbox). AC-14's *automatic* reply/bounce
halts therefore require a minimal **read scope on the outbound mailbox consent only**: Gmail
`gmail.metadata` (a restricted scope needing Google verification — that is operator gate G-7) and
Graph `Mail.ReadBasic`. Polling touches only thread ids Beam itself created, and stores no message
bodies. **The inbound Connect-Gmail consent is not widened** — a test asserts the `SCOPES` list in
`gmail.py` is byte-unchanged.

Phase 4b also adds Microsoft 365 as a second sending mailbox, the complaint monitor that auto-pauses
a mailbox crossing the threshold, and the SPF/DKIM/DMARC pre-activation check that makes Beam refuse
to send from an unauthenticated domain.

**Seam with 4a (explicit, registry-sanctioned):** 4a created `services/outbound/sender.py` with a
`_PROVIDER_SENDERS` dispatch containing exactly `{"google": _send_google}` plus a raising default
arm. 4b's **only** edit to that file is adding `"microsoft": _send_microsoft` to that mapping. 4a is
and remains the sole owner of the `email_senders` model edit (`daily_cap`, `paused_at`,
`complaint_count` already exist); **4b writes provider values only** (`provider="microsoft"`) and
adds no column to that model.

Context: `process/context/all-context.md`, `process/context/tests/all-tests.md` and the docs it
routes to (`TESTING.md`, `tests/conftest.py`, `apps/web/e2e/`).

---

## Entry Gate

- Phase 4a exit gate green (a campaign can send from Gmail with manual halts; `sender.py` dispatch and the `email_senders` columns exist).
- **G-7 (Google restricted-scope verification) for the LIVE reply/bounce leg only.** Without G-7 the code ships behind its own flag with mock thread fixtures and the live leg is Agent-Probe. G-7 does not block the M365, complaint-monitor, or DNS-precheck work.

---

## SPEC Acceptance Criteria This Phase Proves

| AC | Contribution |
|---|---|
| AC-12 (M365 leg) | Sends also work from a connected Microsoft 365 mailbox, same cap, same no-fallback rule. |
| AC-14 (automatic leg) | Reply signal and hard bounce halt all remaining steps for that contact immediately and are visible on the contact. |
| AC-19 | Thread polling, M365 send, and DNS checks all have deterministic mock branches. |
| SPEC NFR #22 | SPF/DKIM/DMARC/PTR/TLS pre-check on the sending domain; Beam refuses otherwise. |
| SPEC NFR #12 | Complaint monitor; a mailbox crossing the threshold auto-pauses. |

---

## Scope

**In scope**
- `services/email_providers/microsoft.py` mirroring `gmail.py`'s module shape; M365 OAuth connect/callback/disconnect.
- `provider="microsoft"` **values** on `email_senders` (columns were created in 4a).
- The one-key `"microsoft"` addition to 4a's `_PROVIDER_SENDERS` dispatch.
- A **separate outbound mailbox consent** requesting the minimal read scope, with its own consent screen explaining "only threads we sent".
- Thread-metadata polling limited to Beam-created thread ids, per campaign, with backoff; no bodies stored; ids and hashes only in logs.
- Reply detection ⇒ halt; hard-bounce/DSN detection ⇒ halt + do-not-email.
- Complaint counter on the mailbox; threshold ⇒ `paused_at` set; campaigns using that mailbox pause, never fall back.
- SPF/DKIM/DMARC/PTR/TLS pre-activation check on the sending domain.

**Out of scope**
- Widening the inbound Connect-Gmail consent (explicitly forbidden; asserted by test).
- Reading or storing message bodies, ever.
- Answering replies (Beam never answers replies).
- Adding any column to `email_senders` (4a owns that model edit).
- Billing, pricing, copy (Phase 5).

---

## Blast Radius

Equals `phase-blast-radius-registry.md` § Phase 4b exactly.

CREATE
- `apps/api/services/email_providers/microsoft.py`
- `apps/api/services/outbound/thread_signals.py` (polling + reply/bounce classification)
- `apps/api/services/outbound/mailbox_health.py` (complaint counter, auto-pause, DNS pre-check)
- `apps/api/routers/outbound_mailboxes.py` (M365 + outbound-consent OAuth)
- `apps/api/tasks/outbound_signals.py` (polling scheduler job)
- `apps/api/schemas/outbound_mailbox.py`
- `apps/api/migrations/versions/<rev>_add_outbound_mailbox_signals.py` — **only if** a table/column beyond 4a's is genuinely required (see A0 below; the default expectation is **no migration**)
- `apps/web/src/app/dashboard/outbound/mailboxes/**`
- `tests/unit/test_thread_signal_classification.py`, `test_no_body_storage.py`, `test_inbound_scope_unchanged.py`, `test_mailbox_dns_precheck.py`, `test_complaint_autopause.py`
- `tests/integration/test_outbound_mailbox_signals.py`

MODIFY
- `apps/api/services/outbound/sender.py` — **provider dispatch branch only** (one key added to `_PROVIDER_SENDERS`; 4a owns the file)
- `apps/api/main.py` — append the outbound-mailboxes mount block only (5th appender, after 4a)
- `apps/api/config.py` — append settings inside Phase 2's `## ─── Outbound prospecting ───` block only
- `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts` — append-only, after 4a
- `apps/web/src/app/dashboard/layout.tsx` — **append-only nav entries, after 4a** (registry arbitration table, added 05-09-26, C8)
- `apps/api/jobs/scheduler.py` — **register the outbound thread-polling job only** (Step C1), gated at BOTH registration and runtime on the 4b flag. **4b is the sole scheduler owner in this program** as of the 05-09-26 arbitration (C9 / log item A9): Phase 6 deliberately registers nothing. Never reorder or edit an existing `add_job` call.

EXPLICITLY FORBIDDEN (registry)
- widening the inbound Connect-Gmail consent scope string
- adding any column to `email_senders`

**Risk class: HIGH — public API + trust boundary + secrets** (a new OAuth consent carrying a
restricted read scope, plus refresh-token storage). `vc-security` STRIDE pass recorded below; manual
evidence pack required (`vc-risk-evidence-pack`).

---

## Potential Blast Radius Conflicts

None. The single shared file, `services/outbound/sender.py`, is edited under the registry's explicit
4a→4b arbitration ("4a created the file; 4b adds the microsoft branch"). If 4a is still in flight at
4b RESEARCH, coordinate then — do not edit ahead of 4a landing the dispatch shape. `email_senders`
is read/written but its **model** is not edited, per the registry.

---

## Implementation Checklist

Every step names its own gate. `DATABASE_URL` pinned to localhost in every DB-touching command.
All Gmail/Graph request and response shapes below are **UNVERIFIED — confirm in phase RESEARCH**
via `vc-docs-seeker`; do not hardcode a guessed signature.

### Step A — Microsoft 365 sending

- [ ] **A0.** Confirm no new column is needed: 4a already added `daily_cap`, `paused_at`, `complaint_count`; `provider`, `scopes[]`, `access_token`, `refresh_token`, `token_expires_at`, `is_active` already exist on `email_senders`. If (and only if) thread-id tracking needs storage beyond `outbound_touchpoints.provider_message_id`, add ONE table (`outbound_threads`) in ONE migration chained on the LIVE head; otherwise ship **no migration**.
  - Gate: decision recorded in the phase report with the reason; `alembic heads` shows one head either way.
- [ ] **A1.** `apps/api/services/email_providers/microsoft.py` mirroring `gmail.py`'s module shape: `SCOPES` (send-only for the sending consent), `is_configured()`, `build_auth_url(state)`, `exchange_code(code)`, `refresh_access_token(rt)`, `send_message(...)` with the same argument names as `gmail.send_message`, a `MicrosoftOAuthError(invalid_grant=…)` mirroring `GmailOAuthError`, and a `mock_external_apis` branch returning a deterministic fake. Endpoint: Graph `POST /v1.0/me/sendMail` — **UNVERIFIED — confirm in phase RESEARCH** (request envelope, whether a custom `internetMessageHeaders` entry can carry `List-Unsubscribe-Post`, and the error-code shape).
  - Gate: `.venv/bin/python -m pytest tests/unit/test_thread_signal_classification.py -m unit -q` plus a new unit case asserting the mock branch returns without network and the interface matches `gmail.send_message`'s parameter names.
- [ ] **A2.** `apps/api/routers/outbound_mailboxes.py`: connect/callback/disconnect for M365, reusing the `oauth_state` + `encryption.encrypt_token` pattern from `apps/api/routers/email_sender_oauth.py`. `min_role="owner"` on every mailbox route. Disconnect = `is_active=False` + token discard.
  - Gate: `tests/integration/test_outbound_mailbox_signals.py` — connect/callback/disconnect round-trip in mock mode; foreign workspace ⇒ 404; member role ⇒ 404.
- [ ] **A3.** Add `"microsoft": _send_microsoft` to 4a's `_PROVIDER_SENDERS` in `services/outbound/sender.py`. **No fallback of any kind** — an M365 failure pauses the campaign exactly as a Gmail failure does. The 4a daily cap and every 4a send-time gate apply unchanged (they are provider-agnostic).
  - Gate: integration — a campaign on a `provider="microsoft"` mailbox sends in mock mode under the same cap; the 4a gate suite still passes unmodified (regression).

### Step B — Outbound read-scope consent (G-7)

- [ ] **B1.** Separate scope constants for the **outbound** consent only: Gmail `https://www.googleapis.com/auth/gmail.metadata`, Graph `Mail.ReadBasic` (both **UNVERIFIED — confirm in phase RESEARCH** for exact strings and consent-screen requirements). These live in the new modules; `gmail.py`'s `SCOPES` list is not touched.
  - Gate: `.venv/bin/python -m pytest tests/unit/test_inbound_scope_unchanged.py -m unit -q` — asserts `gmail.SCOPES == ["openid","email","https://www.googleapis.com/auth/gmail.send"]` exactly (byte-for-byte), and that the outbound read scope appears in no inbound code path.
- [ ] **B2.** Distinct consent screen copy: what is read (thread metadata only, only threads Beam created), what is never read (message bodies, other mail), and how to revoke. Consent is opt-in and independent — declining leaves 4a's manual halts as the shipped behavior.
  - Gate: Agent-Probe — read the rendered consent screen and judge the four claims are present and true of the code.
- [ ] **B3.** Token storage identical to the existing mailbox-token pattern: Fernet-encrypted `access_token`/`refresh_token`, `scopes[]` recorded at grant time, `token_expires_at` honored. The read-scope token is stored as its own row/scope set — never merged into the inbound Connect-Gmail row.
  **Fail closed when no key is configured (05-09-26 arbitration, log item D1):** `encryption.encrypt_token` returns the **plaintext unchanged** when `TOKEN_ENCRYPTION_KEY` is unset (`encryption.py:41-46`) — it does not raise. This connect path must therefore check for a configured key and **refuse to persist the connection** when there is none, rather than inheriting the inbound mailbox path's silent passthrough. Phase 2 Step C2 applies the same rule to provider tokens; the two must not diverge.
  *Gate:* `tests/unit/test_outbound_token_fail_closed.py` — with the key unset, the connect path raises/refuses and writes **no** row; with the key set, the stored value is not equal to the plaintext.
  - Gate: unit — a grep/AST test asserts no plaintext token is logged and no code path writes a read scope onto an inbound row.

### Step C — Thread polling

- [ ] **C1.** `apps/api/services/outbound/thread_signals.py` + `apps/api/tasks/outbound_signals.py`: poll **only** thread ids Beam created (from `outbound_touchpoints.provider_message_id` / the recorded thread id), batched per campaign, with exponential backoff on provider errors and a hard per-run ceiling. Gmail `users.threads.get?format=metadata` and the Graph message-metadata equivalent — **UNVERIFIED — confirm in phase RESEARCH**. Scheduler registration is gated at BOTH registration and runtime on the 4b flag (precedent: coop expiry sweep).
  - Gate: `tests/unit/test_thread_signal_classification.py` — a thread id not created by Beam is never requested (assert on the mock transport call list).
- [ ] **C2.** Classification from metadata only: a message in the thread whose `From` is the recipient ⇒ **reply** ⇒ halt contact (`halted_reason="reply"`); a message from a mailer-daemon/DSN sender with a permanent-failure status ⇒ **hard bounce** ⇒ halt contact (`halted_reason="bounce"`) + `add_suppression(scope="do_not_email")`. Soft/transient failures do NOT halt. Both reuse 4a's existing `→ halted` transition; no new contact state is added.
  - Gate: `tests/unit/test_thread_signal_classification.py` — reply / hard bounce / soft bounce / own-echo fixtures each classify correctly; `tests/integration/test_outbound_mailbox_signals.py` — each halt stops every remaining step.
- [ ] **C3.** No-body guarantee: the polling request asks for metadata format only; the classifier receives headers only; nothing persists or logs a body or a snippet.
  - Gate: `.venv/bin/python -m pytest tests/unit/test_no_body_storage.py -m unit -q` — AST scan asserting no module under `services/outbound/` writes a field named `body`/`snippet`/`content` from a thread payload, plus a runtime case feeding a fixture containing a body and asserting it appears in neither the DB write set nor the captured log records.

### Step D — Mailbox health

- [ ] **D1.** `apps/api/services/outbound/mailbox_health.py`: increment `email_senders.complaint_count` on a complaint signal; when the count crosses the configured threshold (target <0.10%, hard ceiling <0.3% — research-d §5 bulk-sender rules), set `paused_at` and pause every campaign using that mailbox. Pausing never re-routes to another mailbox or to SendGrid.
  - Gate: `.venv/bin/python -m pytest tests/unit/test_complaint_autopause.py -m unit -q` — below threshold no pause; at threshold pause + campaigns paused; idempotent (a second crossing does not double-pause).
- [ ] **D2.** SPF/DKIM/DMARC/PTR/TLS pre-activation check on the sending domain; failure refuses activation with a specific, human-readable reason naming the failing record. Deterministic mock branch for tests (no live DNS in the unit lane).
  - Gate: `.venv/bin/python -m pytest tests/unit/test_mailbox_dns_precheck.py -m unit -q` — each of the five checks failing individually yields its own named refusal; all passing yields activation-eligible.
- [ ] **D3.** Frontend `apps/web/src/app/dashboard/outbound/mailboxes/**`: connect M365, the separate outbound-consent affordance with its explanation, DNS-check results per record, complaint count and paused state.
  - Gate: `cd apps/web && npm run lint` clean; Playwright leg CONDITIONAL (Playwright DB fixture seeding — see Verification Evidence).

---

## Public Contracts

### Endpoints (all flag-gated; 404 when off; `min_role="owner"`)

| Method + path | Purpose |
|---|---|
| `GET /api/v1/outbound/mailboxes` | list connected mailboxes + health (provider, cap, complaint count, `paused_at`, DNS status) |
| `GET /api/v1/outbound/mailboxes/connect/microsoft` | M365 send consent URL |
| `GET /api/v1/outbound/mailboxes/callback/microsoft` | M365 callback |
| `GET /api/v1/outbound/mailboxes/connect/signals` | **separate** outbound read-scope consent URL (Gmail or Graph, per the mailbox's provider) |
| `GET /api/v1/outbound/mailboxes/callback/signals` | read-scope callback |
| `POST /api/v1/outbound/mailboxes/{id}/disconnect` | `is_active=False` + token discard |
| `POST /api/v1/outbound/mailboxes/{id}/dns-check` | re-run the SPF/DKIM/DMARC/PTR/TLS pre-check |

### Values written (no schema ownership)

`email_senders.provider = "microsoft"`; `email_senders.scopes[]` records the granted set;
`complaint_count` incremented; `paused_at` set by the monitor. **No column is added** — 4a owns that
model edit.

### State machine delta

4a's contact state machine is unchanged in shape. 4b adds two additional triggers into the existing
`→ halted` transition: `reply` and `bounce` (with `halted_reason` set accordingly). No new state and
no new terminal state.

### Unchanged (asserted by test)

The inbound Connect-Gmail consent scope string (`gmail.SCOPES`); `gmail.py`'s existing
`send_message` interface; every 4a contract, gate and cap.

---

## Touchpoints

- `apps/api/services/email_providers/microsoft.py` (new)
- `apps/api/services/outbound/{thread_signals,mailbox_health}.py` (new)
- `apps/api/routers/outbound_mailboxes.py`, `apps/api/tasks/outbound_signals.py`, `apps/api/schemas/outbound_mailbox.py` (new)
- `apps/api/services/outbound/sender.py` (dispatch key only), `apps/api/main.py`, `apps/api/config.py` (narrow modify)
- Read-only for context: `apps/api/services/email_providers/gmail.py`, `apps/api/routers/email_sender_oauth.py`, `apps/api/services/encryption.py`, `apps/api/models/email_sender_account.py`
- `apps/web/src/app/dashboard/outbound/mailboxes/**` (new); `api-types.ts` / `api.ts` (append-only)

---

## Test Tier Assignments (vc-test-coverage-plan Parts A/B/C)

Part A context chain loaded: `process/context/tests/all-tests.md` → `TESTING.md`, `tests/conftest.py`,
`apps/web/e2e/` + `playwright.config.ts`. Existing blast-radius test files discovered:
`tests/unit/test_apollo_hunter_providers.py` (provider-client mock precedent),
`tests/unit/test_email_rate_limiter_release.py` (`fakeredis` precedent),
`tests/unit/test_suppression.py`, `tests/unit/test_prompt_safety.py`, plus 4a's new suites. Runners:
pytest unit lane, pytest integration lane (needs `:5433` + `:6379`), Playwright.

**Area: `apps/api/services/email_providers/microsoft.py` + dispatch**

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-automated | Mock branch returns deterministically; interface matches `gmail.send_message`; error type mirrors `GmailOAuthError` | `.venv/bin/python -m pytest tests/unit/test_thread_signal_classification.py -m unit -q` exits 0 (module-shape cases live here) | AC-19 mock parity for M365 | That Graph accepts our envelope (**UNVERIFIED**) |
| Hybrid | Campaign on a `provider="microsoft"` mailbox sends in mock mode under the 4a cap; 4a gate suite still green | `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/integration/test_outbound_mailbox_signals.py tests/integration/test_outbound_send_gates.py -q` — precondition: `lsof -nP -iTCP -sTCP:LISTEN \| grep -E '5433\|6379'` | AC-12 M365 leg + no 4a regression | Real M365 acceptance |
| Agent-probe | Real M365 send from a founder-owned tenant | Founder double opt-in; connect a real M365 mailbox; send one message; inspect raw headers | Graph really sends what we build | Nothing about Gmail |

Failing stub:
```
test("should microsoft mock branch return deterministically with a gmail-matching interface", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: Mock branch returns deterministically; interface matches gmail.send_message; error type mirrors GmailOAuthError")
})
```

**Area: consent boundary (G-7)**

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-automated | `gmail.SCOPES` byte-unchanged; read scope absent from every inbound path | `.venv/bin/python -m pytest tests/unit/test_inbound_scope_unchanged.py -m unit -q` exits 0 | The forbidden widening did not happen | That Google grants the restricted scope (G-7) |
| Hybrid | Read-scope OAuth round-trip in mock; token encrypted; scopes recorded; never merged onto the inbound row | `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest tests/integration/test_outbound_mailbox_signals.py -q` | Token handling matches the existing pattern | Live Google consent behavior |
| Agent-probe | Consent screen states the four claims truthfully | Render the outbound consent screen; judge: reads thread metadata only, only Beam-created threads, never bodies, how to revoke | AC-14 consent honesty | Deterministic regression |
| Known-gap | Live restricted-scope grant | — | — | Blocked on **G-7** (Google verification, operator gate). Backlog stub required; the live reply/bounce leg stays **CONDITIONAL** until granted. |

Failing stub:
```
test("should keep the inbound Connect-Gmail scope list byte-unchanged", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: gmail.SCOPES byte-unchanged; read scope absent from every inbound path")
})
```

**Area: thread polling + classification**

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-automated | reply / hard bounce / soft bounce / own-echo fixtures classify correctly; non-Beam thread ids never requested | `.venv/bin/python -m pytest tests/unit/test_thread_signal_classification.py -m unit -q` exits 0 | AC-14 automatic classification logic | Real provider metadata shapes (**UNVERIFIED**) |
| Fully-automated | No body or snippet persisted or logged (AST scan + runtime fixture) | `.venv/bin/python -m pytest tests/unit/test_no_body_storage.py -m unit -q` exits 0 | The privacy guarantee | That the provider does not send bodies (it may; we must not keep them — this is what the runtime case covers) |
| Hybrid | Reply and hard bounce each halt all remaining steps, visibly, flag ON against real PG+Redis | `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest tests/integration/test_outbound_mailbox_signals.py -q` | AC-14 end-to-end in mock | Live provider timing/latency |
| Agent-probe | Live thread metadata read after a real send | Requires G-7 + founder double opt-in; send one message, reply from another account, confirm the halt | The real signal path | Nothing until G-7 |

Failing stub:
```
test("should classify reply hard-bounce soft-bounce and own-echo correctly and never poll foreign threads", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: reply / hard bounce / soft bounce / own-echo fixtures classify correctly; non-Beam thread ids never requested")
})
```
```
test("should never persist or log a message body or snippet", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: No body or snippet persisted or logged (AST scan + runtime fixture)")
})
```

**Area: mailbox health (complaints + DNS)**

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-automated | Threshold crossing pauses the mailbox + its campaigns; idempotent | `.venv/bin/python -m pytest tests/unit/test_complaint_autopause.py -m unit -q` exits 0 | NFR-12 | Real complaint-feed availability |
| Fully-automated | Each of SPF/DKIM/DMARC/PTR/TLS failing individually yields its own named refusal | `.venv/bin/python -m pytest tests/unit/test_mailbox_dns_precheck.py -m unit -q` exits 0 | NFR-22 | Real DNS for a real customer domain |
| Agent-probe | DNS pre-check against a real domain | Run the check against a known-good and a known-bad domain; judge the reasons are accurate | Real resolver behavior | Deterministic regression |

Failing stub:
```
test("should pause the mailbox and its campaigns once the complaint threshold is crossed", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: Threshold crossing pauses the mailbox + its campaigns; idempotent")
})
```
```
test("should name the specific failing record for each of SPF DKIM DMARC PTR and TLS", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: Each of SPF/DKIM/DMARC/PTR/TLS failing individually yields its own named refusal")
})
```

**Area: dashboard (`apps/web/.../outbound/mailboxes`)**

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-automated | Lint/type clean | `cd apps/web && npm run lint` exits 0 | No regression | Any behavior |
| Known-gap | Playwright e2e of mailbox connect + consent | — | — | Blocked on the shared **Playwright DB fixture-seeding** harness (all-tests.md Known Gaps). Naming corrected at the 05-09-26 arbitration (log item D2): authentication is already handled by `apps/web/e2e/auth.setup.ts`; seeded DB state is the gap. Shared stub `backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md`; the UI gate stays **CONDITIONAL**. |

### Gap resolution options

| Gap | Resolution options |
|---|---|
| G-7 restricted-scope verification | A) — B) Operator action: submit Google OAuth verification for the outbound consent (weeks-long, outside agent scope). C) Accept as known-gap while the automatic-halt leg ships flag-off and 4a's manual halts remain the shipped behavior. **D) Backlog stub (chosen, created 05-09-26): `process/features/outbound-prospecting/backlog/g7-google-restricted-scope_NOTE_05-09-26.md`.** AC-14's automatic half stays **CONDITIONAL** until granted. |
| Real Gmail/Graph thread-metadata response shapes | A) `vc-docs-seeker` in phase RESEARCH (mandatory before C1/C2 are written). B) Record a real response into `tests/unit/fixtures/` during the Agent-Probe and promote the Fully-Automated fixtures to real shapes. C) — D) — Marked **UNVERIFIED — confirm in phase RESEARCH**. |
| Playwright e2e for mailbox UI | A) Write a `test.skip`-guarded spec (~1h). B) Build the seeding harness (out of blast radius). C) — **D) Backlog stub: reuse the shared `backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md`**, adding the 4b screens to its consumer list. |

### Missing test areas

| Area | Why untestable in this plan | Resolution chosen |
|---|---|---|
| Real complaint feedback loop (Google/Microsoft postmaster) | Requires live volume and postmaster enrollment | Deferred to operator monitoring after Phase 5 |
| Long-run polling cost/quota behavior | Requires days of live traffic | Backlog note at EVL if the Agent-Probe suggests a problem |

---

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| `pytest tests/integration/test_outbound_mailbox_signals.py tests/integration/test_outbound_send_gates.py` — M365 campaign sends in mock under the 4a cap with no fallback; 4a suite unchanged | Hybrid | AC-12 M365 leg (proven by: M365 send + 4a regression suite) |
| Real M365 send accepted (founder double opt-in) | Agent-Probe | AC-12 live M365 leg (proven by: live M365 send probe) |
| `pytest tests/unit/test_thread_signal_classification.py` + `pytest tests/integration/test_outbound_mailbox_signals.py` — reply and hard bounce each halt all remaining steps, visibly | Fully-Automated + Hybrid | AC-14 automatic leg (proven by: classification unit suite + halt integration cases) |
| Live reply/bounce observed on a real thread | Agent-Probe | AC-14 live leg (CONDITIONAL — gated on G-7; backlog stub filed) |
| `pytest tests/unit/test_thread_signal_classification.py tests/unit/test_mailbox_dns_precheck.py tests/unit/test_complaint_autopause.py` — every new external call has a deterministic mock branch; flag-off leaks no route | Fully-Automated | AC-19 (proven by: mock-parity + flag-off route sweep) |
| `pytest tests/unit/test_mailbox_dns_precheck.py` — each failing record yields its own named refusal; activation refused | Fully-Automated | NFR-22 (proven by: DNS pre-check refusal matrix) |
| `pytest tests/unit/test_complaint_autopause.py` — threshold crossing pauses the mailbox and its campaigns, idempotently | Fully-Automated | NFR-12 (proven by: complaint auto-pause test) |
| `pytest tests/unit/test_inbound_scope_unchanged.py` — `gmail.SCOPES` byte-unchanged | Fully-Automated | Phase constraint / AC-14 consent boundary (proven by: inbound-scope-unchanged assertion) |
| `pytest tests/unit/test_no_body_storage.py` — no body or snippet persisted or logged | Fully-Automated | Privacy guardrail behind AC-14 (proven by: no-body AST + runtime test) |

---

## Edge Cases (vc-scenario, run on the polling + provider legs)

| # | Scenario | Required behavior | Covered by |
|---|---|---|---|
| 1 | Read-scope consent declined or revoked mid-campaign | Polling stops; campaign continues with 4a manual halts; UI prompts reconnect; never falls back to reading anything else | B3/C1 |
| 2 | Out-of-office auto-reply | Classified as a reply by the naive rule ⇒ halts the contact. Accepted as a conservative failure direction (over-halting is safe); recorded as a known limitation | C2 |
| 3 | Soft bounce (mailbox full) | Does NOT halt and does NOT set do-not-email | C2 |
| 4 | Our own sent message appears in the thread | Own-echo ignored (From equals the connected mailbox) | C2 |
| 5 | Thread id belongs to a different campaign or a non-Beam thread | Never requested; the poll set is built from Beam-created ids only | C1 |
| 6 | Provider returns a body despite a metadata-format request | Classifier reads headers only; nothing persists or logs the body (runtime fixture asserts this exact case) | C3 |
| 7 | Both providers connected for one workspace | Each mailbox has its own cap, complaint count and pause state; a campaign is bound to one `sender_id` | A3/D1 |
| 8 | Complaint threshold crossed while a batch is in flight | `paused_at` is checked at send time (4a gate order), so in-flight sends stop at the next contact | D1 |
| 9 | DNS record removed after activation | Re-check on the periodic job pauses the campaign with the failing record named | D2 |
| 10 | Graph token refresh fails (`invalid_grant`) | `is_active=False`, campaign pauses, reconnect prompt — mirrors the Gmail path exactly, no fallback | A1/A3 |
| 11 | Poll job runs with the flag off | Registration AND runtime both gated; the job is a no-op (coop-expiry-sweep precedent) | C1 |
| 12 | Two poll runs overlap | Idempotent halts: halting an already-halted contact changes nothing and writes no second suppression | C2 |

---

## Security Scan (vc-security, STRIDE — new consent + token storage)

| Threat | Vector | Mitigation in this plan |
|---|---|---|
| **S**poofing | Forged OAuth callback | Reuse the existing `oauth_state` single-use state pattern from `email_sender_oauth.py`; state mismatch ⇒ reject |
| **S**poofing | Attacker-controlled "reply" injected into a thread | Classification requires the message to be in a **Beam-created** thread and the From to be the intended recipient; a stranger's message cannot halt a third party's contact beyond causing a conservative over-halt in that one workspace |
| **T**ampering | Read scope silently merged onto the inbound Connect-Gmail row, widening it | Separate row/scope set; `test_inbound_scope_unchanged.py` asserts the inbound `SCOPES` list byte-for-byte; registry marks the widening explicitly forbidden |
| **R**epudiation | "Beam read my mail" | `scopes[]` recorded at grant time; consent screen states the boundary; no body ever stored, so there is nothing to have read |
| **I**nfo disclosure | Message bodies in DB or logs | Metadata-format request + AST scan + runtime fixture (C3); ids and hashes only in logs |
| **I**nfo disclosure | Plaintext refresh tokens | Fernet encryption via `services/encryption.py`, same as `EmailSenderAccount`; grep test asserts no token is logged. **Fail-closed on a missing key (added at the 05-09-26 arbitration, log item D1):** `encrypt_token` is a **no-op that returns plaintext** when `TOKEN_ENCRYPTION_KEY` is unset (`encryption.py:41-46`). Step B3 must REFUSE to persist an outbound mailbox connection when no key is configured — deliberately unlike the inbound mailbox path's silent passthrough. Phase 2 applies the identical rule to provider tokens. |
| **I**nfo disclosure | DNS pre-check leaking customer domains into a third-party resolver | Use the system resolver; record only pass/fail per record, never the raw response |
| **D**oS | Polling storm against Gmail/Graph | Per-campaign batching, exponential backoff, hard per-run ceiling, flag gate at registration and runtime |
| **D**oS | Complaint counter used to force-pause a competitor's mailbox | Counter is workspace-scoped and only incremented from signals on that workspace's own mailbox |
| **E**levation | A member connects or disconnects a mailbox | `min_role="owner"` on every mailbox route; foreign workspace ⇒ 404, never 403 |

---

## Phase Completion Rules

- Code-complete with gates unrun = 🔨 CODE DONE.
- Live Gmail/M365 send + live thread-metadata read are **needs-live-provider**: founder double opt-in required; otherwise Agent-Probe with mock thread fixtures + a named known-gap backed by a backlog stub.
- Without G-7 the automatic-halt leg ships flag-off, AC-14's automatic half stays a recorded known-gap with its gate **CONDITIONAL**, and 4a's manual halts remain the shipped behavior.
- Flag-ON evidence against real local infra required — flag-OFF-only evidence is vacuous.
- ✅ VERIFIED only after user confirmation.

---

## Acceptance Criteria (phase-level)

- A campaign can send from a connected M365 mailbox under the same cap and with no fallback.
- With mock thread fixtures, a reply and a hard bounce each halt every remaining step for that contact, visibly.
- The inbound Connect-Gmail scope string is byte-unchanged.
- No test can find a persisted or logged message body.
- A mailbox over the complaint threshold is paused automatically and its campaigns pause with it.
- Activation is refused when the sending domain fails the DNS pre-check, naming the failing record.
- Every 4a gate still passes unmodified.

---

## Exit Gate

```bash
.venv/bin/python -m pytest tests/unit -m unit -q
# Expected: 0 failed (no-body-storage + inbound-scope-unchanged + classification + DNS + autopause green)

lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'   # both listeners must appear first
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test \
  .venv/bin/python -m pytest tests/ -m integration -q
# Expected: 0 failed; signal-halt + M365 send green with flags ON and mock mode ON; 4a suites unchanged

cd apps/web && npm run lint
# Expected: 0 errors

# If (and only if) A0 concluded a migration is needed: round-trip on a disposable Postgres, single head
```

- All checklist items checked; phase report written; STRIDE findings + evidence pack attached.

---

## Blockers That Would Justify BLOCKED Status

- G-7 refused ⇒ the automatic-halt leg cannot go live (→ known-gap + backlog stub; manual halt is the shipped behavior; **NOT** a phase block).
- Graph or Gmail metadata responses cannot be resolved from primary docs (→ feasibility probe, never a guessed signature).
- 4a has not landed the `_PROVIDER_SENDERS` dispatch shape (→ entry gate unmet; do not edit ahead of it).

---

## Phase Loop Progress

`R → I → P → PVL → E → EVL → UP` (SKIPS SPEC).

- [ ] 1. RESEARCH — research-agent: prior phase reports read; test context loaded; plan drift checked; `vc-docs-seeker` MANDATORY on Gmail `users.threads.get` metadata format, Graph `sendMail`, and `Mail.ReadBasic` / `gmail.metadata` scope strings
- [ ] 2. INNOVATE — innovate-agent: approach decided; Decision Summary written
- [ ] 3. PLAN-SUPPLEMENT — plan-agent: phase plan updated (or "n/a — research clean")
- [ ] 4. PVL — vc-validate-agent: full V1-V7; validate-contract written
- [ ] 5. EXECUTE — checklist done; per-section test gates green
- [ ] 6. EVL — gates green; follow-up stubs registered; EVL HANDOFF SUMMARY written
- [ ] 7. UPDATE PROCESS — phase report written, umbrella state updated, commit done

**Validate-contract required before execute.**

---

## Strategy Recommendation (vc-agent-strategy-compare, per-phase)

Score 6/7 (S1, S2, S4, S6, S7). **Recommended: parallel subagents — 3 `vc-execute-agent` legs (opus)**
on disjoint files: (1) `microsoft.py` + mailbox OAuth router + the one-key dispatch addition,
(2) `thread_signals.py` + polling task + the outbound consent scope, (3) `mailbox_health.py`
(complaints + DNS pre-check). The only shared file is `sender.py`'s provider dispatch, which leg 1
owns exclusively. PVL: 2 `vc-validate-agent` legs (**fable**) — one adversarial on "prove a message
body can be persisted", one on inbound-consent-unchanged. Rejected: agent team (legs are genuinely
independent once dispatch ownership is fixed); sequential (three independent surfaces, unnecessary
serialization).

---

## Test Infra Improvement Notes

- **Thread fixture for reply/bounce.** Record real Gmail `users.threads.get?format=metadata` and Graph message-metadata responses during the Agent-Probe and store them under `tests/unit/fixtures/thread_metadata/` — the ip-org lesson applies exactly: invented snake_case fixtures masked a 100%-skip bug until real records replaced them. Until then the fixtures are hand-built and marked UNVERIFIED in the file header.
- **Shared `assert_no_body(payload, db_writes, log_records)` helper** so the no-body guarantee is asserted identically wherever a provider payload is handled.
- **Reuse 4a's RFC 8058 header helper** (`assert_rfc8058`) for the M365 render path rather than re-asserting header strings — one definition for both providers.
- **Mock mailbox provider-message-id capture** (proposed in 4a) is a hard prerequisite for building deterministic thread fixtures here; if 4a shipped without it, add it in 4b's test infra rather than inventing ids.
- **Disposable PG + Redis pair** for any peer-proof integration run (shared test DB races on `CREATE TYPE` — all-tests.md).

---

## Resume and Execution Handoff

1. Selected plan file path: `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-04b-mailbox-signals_PLAN_05-09-26.md`
2. Last completed step: not started
3. Validate-contract status: pending
4. Supporting context loaded: `process/context/all-context.md`, `process/context/tests/all-tests.md` (+ `TESTING.md`, `tests/conftest.py`, `apps/web/e2e/`), SPEC, INNOVATE decisions (G-7), `research-d-legal-sending-infra_REF_02-09-26.md` §4/§5, `phase-blast-radius-registry.md`, Phase 4a plan (dispatch seam)
5. Next step for a fresh agent: spawn `vc-research-agent` for Phase 4b RESEARCH (loop step 1) — resolve every UNVERIFIED Gmail/Graph shape via `vc-docs-seeker`, confirm 4a's `_PROVIDER_SENDERS` dispatch exists on the branch, and confirm the G-7 status before deciding the automatic-halt leg's flag posture

---

## Validate Contract

vc-validate-agent writes this section
