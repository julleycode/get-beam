---
name: plan:outbound-prospecting-phase-02-providers-metering
description: "Outbound Prospecting — Phase 2: services/prospecting registry (Hunter, MillionVerifier, PDL, Apollo OAuth), verification gate, provenance rows, outbound credit meter and fail-closed spend cap"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: plan
  feature: outbound-prospecting
  phase: 2
---

# Phase 2 — Providers + Metering

**Program:** outbound-prospecting
**Umbrella plan:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting-umbrella_PLAN_05-09-26.md`
**Date**: 05-09-26
**Status**: ⏳ PLANNED
**Complexity**: COMPLEX (phase of a phase program)
**Phase status:** ⏳ PLANNED
**Report destination:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-02-providers-metering_REPORT_05-09-26.md`
**Execute anchor:** this file is the primary execute anchor for this phase; supporting phase files (context only, never execute targets) are the umbrella plan and `phase-blast-radius-registry.md`.

---

## Session Goal

Give the Phase 1 prospect store something to fill it — a provider layer that can find, verify and
attribute a stranger's work email — while making every paid call metered, capped fail-closed, and
keeping Beam off Apollo's key entirely.

**Observable outcome:** with `outbound_prospecting_enabled=true` and `MOCK_EXTERNAL_APIS=true`, one
call to the search job endpoint produces prospect rows that each carry provider + retrieval date +
confidence + expiry; none is sendable until a stored passing verification row exists; the workspace's
`outbound_credits_used` moves; `monthly_identified_count` and the per-site daily identification
budget do not; and zero network sockets are opened.

**TL;DR:** new `services/prospecting/` registry (ads-pattern) + `outbound_provider_connections`
OAuth table + verification gate + provenance rows + workspace credit meter with a fail-closed Redis
daily spend cap. Apollo is OAuth-only; PDL is operator-gated; everything ships with mock parity.

---

## Overview

Phase 2 adds a new `services/prospecting/` provider package modelled on the proven
`services/ads/` registry+factory precedent (`base.py` abstract class + `READY` map, `factory.py`
name→class resolver), the mandatory verification gate, the provenance rows that make provenance
first-class, and the outbound credit meter with a **fail-closed** per-workspace daily Beam-spend cap.

Two provider legs are operator-gated: **PDL** search is gated on G-1 (written SSA §2.2
confirmation), and **Apollo** is customer-BYOK **OAuth only** (G-4) — Beam never holds an Apollo
key and no paste box exists. The scaffolding and mock parity ship regardless; the live legs are
Agent-Probe until the gates clear.

Context loaded: `process/context/all-context.md` (mock-mode rule, provider waterfall, quota
guardrails, `.env`-points-at-prod hazard), the full `process/context/tests/all-tests.md` routing
chain (`TESTING.md`, `tests/conftest.py`, `apps/web/e2e/`), SPEC, INNOVATE decisions 4/5/9,
`research-c-apollo-provider-licensing_REF_02-09-26.md`.

---

## Entry Gate

- Phase 1 exit gate green (workspace + prospect store + gate exist and are proven). Specifically
  required on disk before EXECUTE: `apps/api/models/workspace.py`, `apps/api/models/prospect.py`
  (`Prospect`, `ProspectProvenance`), `apps/api/services/workspace_access.py`
  (`verify_workspace_access`, `get_or_create_default_workspace`),
  `apps/api/services/outbound/prospect_gate.py::is_sendable_prospect`, the nullable
  `api_usage_logs.workspace_id` column, and `settings.outbound_prospecting_enabled`.
- G-1 answered ⇒ PDL search leg is buildable live; G-1 unanswered ⇒ PDL leg ships mock-only and ICP
  search runs on Hunter Discover + BYOK Apollo (does **not** block the phase).
- G-4 answered ⇒ Apollo live leg testable; unanswered ⇒ OAuth scaffolding + mock only, AC-5 live leg
  is Agent-Probe.
- The two unclaimed shared files in `## Potential Blast Radius Conflicts` have been arbitrated by
  the orchestrator (registry updated) — otherwise E3 cannot be implemented as written.

**Depends-on:** Phase 1

---

## SPEC Acceptance Criteria This Phase Proves

| AC | Contribution | Proven by (scenario) | Strategy |
|---|---|---|---|
| AC-4 | Search returns candidates each naming provider + retrieval date; no placeholder address shown as real. | `icp_search_mock_providers_provenance_on_every_row`, `apollo_placeholder_email_never_treated_as_address` | Fully-Automated |
| AC-5 | Apollo connect-by-OAuth only; no Beam Apollo key consulted; disconnect revokes immediately. | `outbound_never_reads_beam_apollo_key`, `apollo_oauth_connect_disconnect_mock` | Fully-Automated (+ Agent-Probe live handshake) |
| AC-6 | Verification mandatory before sendable; failed/risky/catch-all/pattern-guessed unsendable. | `verify_gate_blocks_unverified_and_catch_all`, `pattern_guess_never_labeled_verified` | Fully-Automated |
| AC-7 (partial) | Provenance record written per fetch with all five fields. | `provenance_record_five_fields` (source-line half is Phase 4a) | Fully-Automated |
| AC-18 | Outbound credits are their own meter; inbound counters and per-site daily budget unchanged. | `outbound_meter_decrements_inbound_counters_frozen`, `credit_exhaustion_stops_paid_steps` | Fully-Automated |
| AC-19 (partial) | Every new external call has a deterministic mock branch; flag-off leaks no provider surface. | `outbound_provider_journey_mock_zero_network`, `outbound_provider_routes_404_when_flag_off` | Fully-Automated |

---

## Scope

**In scope**
- `services/prospecting/` package: `base.py` (capability flags search/find/verify, `ProviderResult`
  carrying provenance), `hunter.py`, `millionverifier.py`, `pdl.py` (G-1), `apollo_oauth.py` (G-4),
  `mock.py`, `registry.py`.
- Reuse `identity_providers/base.py` helpers (`_http_retry`, `ProviderUnavailableError`,
  `ProviderNotConfiguredError`, `safe_failure_detail`) — import, do not fork.
- `outbound_provider_connections` table + the OAuth router flow reusing `oauth_state` and
  `encryption.encrypt_token`.
- Verification gate: a stored passing verification row is the ONLY thing that makes an address
  sendable.
- Provenance rows per fetch; per-provider TTL constants; `prospects.expires_at = min(provenance)`.
- Credits: `workspaces.outbound_credits_used` + lazy monthly reset (mirrors
  `monthly_identified_count`), `PLAN_OUTBOUND_CREDITS` + `get_effective_outbound_plan` in
  `billing.py`, `log_api_call(category="prospecting")` writing `api_usage_logs.workspace_id`.
- Per-workspace daily Beam-spend cap in Redis, **fail-closed** (mirrors `osint:paid`, NOT the
  fail-open hourly limiter).
- Queued/async search + verify jobs with provider backoff.
- The full `## ─── Outbound prospecting ───` settings block in `config.py` (Phase 2 sole owner).

**Out of scope**
- Any sending, campaign, template or approval logic (Phase 4a).
- Any UI (Phase 3).
- Gumroad/second-SKU billing wiring and pricing (Phase 5) — Phase 2 uses operator-configurable
  placeholder prices per G-6.
- Any `user_api_keys` / `key_vault` path for any outbound provider.
- Reintroducing any LinkedIn-scraping provider (Proxycurl is dead; Apify/LinkedIn PROHIBITED).
- Editing `identity_providers/*`, the identity resolver waterfall, or `is_emailable_identity`.

---

## Blast Radius

Create / modify (equals `phase-blast-radius-registry.md` § Phase 2 exactly):

- `apps/api/services/prospecting/**` (new — `__init__.py`, `base.py`, `registry.py`, `hunter.py`,
  `millionverifier.py`, `pdl.py`, `apollo_oauth.py`, `mock.py`)
- `apps/api/models/outbound_provider_connection.py` (new)
- `apps/api/migrations/versions/<rev>_add_outbound_provider_connections.py` (new — Phase 2 owns
  exactly one migration, chained on the LIVE head at EXECUTE time)
- `apps/api/routers/outbound_providers.py` (new — OAuth connect/callback/disconnect + search/verify
  job endpoints)
- `apps/api/tasks/outbound_prospecting.py` (new — queued search/verify)
- `apps/api/services/billing.py` (modify: add the `PLAN_OUTBOUND_CREDITS` block +
  `get_effective_outbound_plan` ONLY — Phase 2 is the first appender; Phase 5 appends after)
- `apps/api/config.py` (modify: the full `## ─── Outbound prospecting ───` settings block — Phase 2
  is the sole owner of this block; Phase 1 owns only the `outbound_prospecting_enabled` line)
- `apps/api/main.py` (modify: mount the outbound-providers router only — append)
- `tests/unit/test_prospecting_registry.py`, `tests/unit/test_verification_gate.py`,
  `tests/unit/test_no_apollo_key_in_outbound.py` (new)
- `tests/integration/test_outbound_provider_oauth.py`,
  `tests/integration/test_outbound_credits.py` (new)

Read-only (import, never fork): `apps/api/services/identity_providers/base.py`,
`apps/api/services/encryption.py`, `apps/api/services/oauth_state.py`,
`apps/api/services/workspace_access.py`, `apps/api/models/workspace.py`,
`apps/api/models/prospect.py`, `apps/api/services/outbound/prospect_gate.py`.

**Blast-radius size:** 15 create + 3 narrow modify + 5 new test files, one package
(`apps/api`), one migration.

**Risk class: HIGH — secrets / OAuth tokens + billing credits** (encrypted provider tokens, trust
boundary, money meter). `vc-security` STRIDE pass required before Public Contracts are finalized
(recorded below); **manual evidence pack required at EXECUTE handoff** per
`orchestration.md` §High-Risk Execution Handoff — this phase may not be closed on automated gates
alone.

---

## Potential Blast Radius Conflicts

**BOTH RESOLVED 05-09-26** by the outer-PLAN consistency review: each file is now an explicit
Phase 2 claim in `phase-blast-radius-registry.md` § Phase 2, additive-only, and the Blast Radius
above has been updated. See the umbrella's `## Pre-PVL Conflict Resolution` (C5, C6) and
`## Pre-PVL Arbitration Log (05-09-26)` (A5, A6). The original flags are kept below for provenance.

Two files Phase 2 genuinely needs were **claimed by no phase** in
`phase-blast-radius-registry.md`. Per the no-take rule they were not self-granted and were
surfaced for orchestrator arbitration:

| File | Why Phase 2 needs it | Owning phase | Proposed resolution |
|---|---|---|---|
| `apps/api/services/usage_logger.py` | `log_api_call()` has **no `workspace_id` parameter** today (confirmed by reading the source). Phase 1 adds the nullable `api_usage_logs.workspace_id` COLUMN but nothing can write it. Step E3 is unimplementable without a one-line additive kwarg + `ApiUsageLog(workspace_id=...)`. | unclaimed | Assign to Phase 2 as an additive-kwarg-only modify (`workspace_id: str \| None = None`), or to Phase 1 alongside the column it belongs to. Phase 1 is the cleaner owner (column + writer in one migration-bearing phase). |
| `apps/api/services/api_pricing.py` | `_DEFAULT_PRICES` has no `millionverifier` entry, and `"hunter": 0.0` / `"pdl": 0.28` describe the INBOUND plans, not the outbound ones. Without new keys every prospecting call logs `cost_usd=0.0` and the spend cap has no cost basis. | unclaimed | Assign to Phase 2 as an additive-keys-only modify (`prospecting:hunter-find`, `prospecting:millionverifier`, `prospecting:pdl-search`), namespaced so no existing key changes value. |

**Path defect (not a conflict) — RESOLVED 05-09-26:** the *registry* (not Phase 1's plan) named
`apps/api/models/api_usage_log.py`, which does not exist; the real model is
`apps/api/models/api_usage.py` (`class ApiUsageLog`). The registry has been corrected (log item A1);
Phase 1's own plan already used the right path.

**Arbitrated shared file (no conflict):** `apps/api/config.py` is touched by both Phase 1 (the
`outbound_prospecting_enabled` line only) and Phase 2 (the full settings block). The registry
arbitrates this split explicitly; Phase 2 must append its block **below** Phase 1's flag and must
not move or reword it.

---

## Architecture Note (data flow)

1. Client POSTs a search job → `routers/outbound_providers.py` → `verify_workspace_access` (404 on
   foreign id) → flag check → **credit precheck** (`check_outbound_credits_allowed`) → **spend-cap
   check** (fail-closed) → enqueue `tasks/outbound_prospecting.py`.
2. Task resolves a provider from `services/prospecting/registry.get_provider(name)` → calls
   `search()` → provider returns `list[ProviderResult]` (never an ORM object; the provider layer
   knows nothing about `Prospect`).
3. Task maps each `ProviderResult` → upsert `Prospect` (Phase-1 model, workspace-keyed) + insert one
   `ProspectProvenance` row per fetch → recompute `prospects.expires_at = min(provenance.expires_at)`.
4. `find()` (paid) and `verify()` (paid) each: increment `outbound_credits_used`, increment the
   Redis daily spend counter, `log_api_call(provider=…, category="prospecting", workspace_id=…)`.
5. `verify()` writes a **verification row**; `is_sendable_prospect` (Phase 1, read-only here) reads
   that row. No other write path can make an address sendable.

Cross-service failure modes considered (`vc-scenario`): Redis down mid-search (spend cap reads
fail-closed → job refuses paid steps, search-only steps still run); provider 429 after retries
(`ProviderUnavailableError` → job marks the fetch unavailable, writes NO provenance row, spends NO
credit); token expired mid-job (refresh once, then `is_active=False` and job halts); two concurrent
jobs in one workspace racing the credit counter (atomic `UPDATE … SET x = x + 1` + a post-increment
re-read, mirroring `increment_usage`); a workspace disconnecting Apollo mid-job (connection re-read
per call, not cached across the job).

---

## Security (vc-security STRIDE, OAuth token + credit surface)

| Threat | Surface | Mitigation (must exist in code) |
|---|---|---|
| Spoofing | OAuth callback | `oauth_state` store/validate (existing helper); state is single-use; callback rejects unknown/expired state before any token exchange. |
| Tampering | Stored tokens | `encryption.encrypt_token` at rest (Fernet). **Note the graceful-degradation trap:** `encrypt_token` is a no-op when `TOKEN_ENCRYPTION_KEY` is unset. Outbound provider tokens are third-party *data* credentials — Step C2 must refuse to persist a connection when no key is configured (fail-closed), unlike the mailbox path's passthrough. |
| Repudiation | Connect/disconnect | Structlog events `outbound_provider_connected` / `_disconnected` with `workspace_id` + `provider` only — never token material, never a prospect email. |
| Info disclosure | Provider errors | `safe_failure_detail(exc)` for anything persisted or logged. Never `str(exc)` — Hunter puts `api_key=` in the query string, so raw httpx messages leak a live key into `api_usage_logs.meta`. |
| DoS / credit burn | Paid calls | Fail-closed Redis daily cap + per-provider backoff + Apollo per-TEAM rate awareness (see B/C notes). |
| Elevation | Connect endpoints | `verify_workspace_access(min_role="owner")` for connect/disconnect; `min_role="member"` for search/verify jobs; 404 never 403. |

---

## Implementation Checklist

**Mandatory before writing any provider call signature:** invoke `vc-docs-seeker` for Hunter
`email-finder` + `email-verifier`, MillionVerifier v1 `/api/v3/`, PDL Person Search, and the Apollo
OAuth partner endpoints. None are confirmed from repo source. Any signature not confirmed at EXECUTE
time is written as `UNVERIFIED — confirm in phase RESEARCH` and the leg ships mock-only.

### Step A — Provider package skeleton

- [ ] **A1.** `apps/api/services/prospecting/base.py`:
  - `HTTP_TIMEOUT = 10.0` (matches `services/ads/base.py`).
  - `class Capability(StrEnum)`: `SEARCH`, `FIND`, `VERIFY`.
  - `CAPABILITIES: dict[str, frozenset[Capability]]` — the capability-flag map: `hunter` =
    {FIND, VERIFY}, `millionverifier` = {VERIFY}, `pdl` = {SEARCH}, `apollo` = {SEARCH, FIND},
    `mock` = all three. (Sourced from the research-c provider matrix: Hunter has no people search,
    MillionVerifier verify-only, PDL search + enrich, Apollo search-free/enrich-paid.)
  - `READY: dict[str, bool]` mirroring `ads/base.py` — `pdl` and `apollo` READY only when their
    gate flag is on.
  - `@dataclass(frozen=True) ProviderResult`: `provider: str`, `retrieved_at: datetime`,
    `fields: list[str]`, `confidence: float`, `ttl_days: int`, plus payload
    `email: str | None`, `full_name: str | None`, `title: str | None`, `company_domain: str | None`,
    `country: str | None` (ISO-2, feeds the Phase-1 jurisdiction gate), `email_status: str | None`.
    `expires_at` is a computed property `retrieved_at + timedelta(days=ttl_days)`.
  - `@dataclass VerificationResult`: `provider`, `checked_at`, `status`
    (`valid|invalid|risky|catch_all|unknown`), `is_pass: bool` (True **only** for `valid`).
  - `PROVIDER_TTL_DAYS: dict[str, int]` — one constant per provider, the only place TTL is written.
  - `class ProspectingProvider(ABC)` with `provider: str` and async `search()`, `find()`,
    `verify()`; the base raises `NotImplementedError` for capabilities the subclass does not declare.
  - **Gate:** `tests/unit/test_prospecting_registry.py::test_capability_map_matches_implemented_methods`.

- [ ] **A2.** `apps/api/services/prospecting/registry.py` — `_PROVIDERS: dict[str, type[…]]`,
  `get_provider(name)` (raises `ValueError` on unknown), `supported_providers()`, `is_ready(name)`.
  Byte-for-byte shape of `services/ads/factory.py`.
  **Gate:** `test_prospecting_registry.py::test_unknown_provider_raises`, `test_registry_covers_every_module`.

- [ ] **A3.** `apps/api/services/prospecting/mock.py` — deterministic keyless provider satisfying
  every capability. Derives values from a hash of the input (domain/name) so repeated runs are
  identical: `search()` → N synthetic candidates with `country="US"`, `find()` → a stable address,
  `verify()` → `valid` for `mock.contact*@`, `catch_all` for any address at `catchall.example`,
  `invalid` for `bounce@`. Opens no socket.
  **Gate:** `test_prospecting_registry.py::test_mock_provider_deterministic_across_two_runs`.

- [ ] **A4.** Every live provider module short-circuits on `settings.mock_external_apis` **at the
  service layer** (the repo's mock-mode rule) by delegating to `mock.py`, before any key check.
  **Gate:** `test_prospecting_registry.py::test_every_provider_returns_without_key_in_mock_mode`
  (parametrized over `supported_providers()` — a new provider added without a mock branch fails
  this test automatically; this is the AC-19 tripwire).

### Step B — Live provider clients

- [ ] **B1.** `hunter.py` — `find()` (email-finder) + `verify()` (email-verifier). Decorate the HTTP
  call with the imported `_http_retry`; classify with `_raise_if_transient`-equivalent logic; raise
  `ProviderUnavailableError` on 401/403/429-after-retries/5xx/timeout, `ProviderNotConfiguredError`
  when `hunter_api_key` is empty and mock mode is off. Endpoint paths/params:
  `UNVERIFIED — confirm in phase RESEARCH` via `vc-docs-seeker`.
  **Hard rule (AC-6):** any address whose Hunter response indicates a *pattern-inferred* origin
  (the `domain-search`-style generic-pattern signal — exact field name
  `UNVERIFIED — confirm in phase RESEARCH`) is stored with `email_status="pattern_guess"` and is
  **never** eligible to produce a passing verification row without a separate verifier call.
  **Gate:** `tests/unit/test_verification_gate.py::test_pattern_guess_never_labeled_verified`.

- [ ] **B2.** `millionverifier.py` — `verify()` only. Maps the provider's result code to the
  `VerificationResult.status` vocabulary; `is_pass` True **only** for `valid`. Sandbox keys
  `API_KEY_FOR_TEST` / `API_KEY_FOR_CATCH_ALL` (research-c) drive the Hybrid leg. Endpoint/response
  shape: `UNVERIFIED — confirm in phase RESEARCH`.
  **Gate:** `test_verification_gate.py::test_status_mapping_only_valid_passes` (parametrized over all
  five statuses).

- [ ] **B3.** `pdl.py` — `search()` (Person Search) behind `settings.outbound_pdl_search_enabled`
  (G-1 gate). Flag off ⇒ `is_ready("pdl")` is False ⇒ registry refuses ⇒ ICP search falls back to
  Hunter + BYOK Apollo without error. Request/response shape:
  `UNVERIFIED — confirm in phase RESEARCH`.
  **Gate:** `test_prospecting_registry.py::test_pdl_not_ready_when_gate_flag_off`.

- [ ] **B4.** `tests/unit/test_no_apollo_key_in_outbound.py` — walks every file under
  `apps/api/services/prospecting/` **and** `apps/api/routers/outbound_providers.py` +
  `apps/api/tasks/outbound_prospecting.py`, asserting the literal substrings `apollo_api_key`,
  `user_api_keys` and `key_vault` appear **nowhere** (source-text scan, plus an AST import check
  that `apps.api.services.key_vault` is never imported). This is the AC-5 tripwire.
  **Gate:** that test.

### Step C — Apollo OAuth connection

- [ ] **C1.** `apps/api/models/outbound_provider_connection.py` — clone the shape of
  `models/email_sender_account.py`: `id` UUID PK, `workspace_id` UUID FK
  `workspaces.id ondelete="CASCADE"`, `provider` String(20), `access_token` Text (encrypted),
  `refresh_token` Text nullable, `token_expires_at` DateTime(timezone=True) nullable, `scopes`
  `ARRAY(String)` nullable, `is_active` Boolean default True, `external_account_id` String nullable,
  `created_at`/`updated_at`. Unique index
  `uq_outbound_provider_workspace_provider` on `(workspace_id, provider)` — declared **identically
  in the model `__table_args__` and in the migration** (the conftest `create_all` lane never runs
  alembic; a migration-only index silently breaks any `ON CONFLICT`).
  Migration: one additive revision, `down_revision` set to the **live** head read at EXECUTE time via
  `DATABASE_URL=postgresql+asyncpg://…@localhost:5433/… alembic -c apps/api/alembic.ini heads` —
  never a hardcoded hash (concurrent programs move it).
  **Gate:** live up/down/up round-trip on a disposable Postgres.

- [ ] **C2.** `apps/api/routers/outbound_providers.py` OAuth flow, mirroring
  `routers/email_sender_oauth.py`:
  - `GET /api/v1/outbound/providers/status` — connected providers for the workspace (no token
    material in the response).
  - `GET /api/v1/outbound/providers/connect/{provider}` — `min_role="owner"`; refuses when
    `settings.token_encryption_key` is unset (fail-closed, see STRIDE/Tampering); `state =
    uuid4().hex` + `store_oauth_state(state, str(user.id))`; returns `ConnectResponse(auth_url=…)`.
  - `GET /api/v1/outbound/providers/callback/{provider}` — `validate_oauth_state` first, then token
    exchange, then `encrypt_token` on both access and refresh, then upsert on the unique index.
  - Scopes come from a **config constant** (`settings.outbound_apollo_scopes`, comma-separated,
    parsed to a list) locked at registration — never a request parameter.
  - Auth header on every downstream Apollo call is `Authorization: Bearer <decrypted access_token>`
    (research-c: `x-api-key` is the API-key path and returns 401 for Bearer; the OAuth partner path
    is Bearer). Exact partner authorize/token URLs: `UNVERIFIED — confirm in phase RESEARCH`.
  - **There is no API-key input field or endpoint for Apollo anywhere.**
  **Gate:** `tests/integration/test_outbound_provider_oauth.py::test_connect_callback_stores_encrypted_token`,
  `::test_callback_rejects_unknown_state`, `::test_connect_refuses_without_encryption_key`.

- [ ] **C3.** `DELETE /api/v1/outbound/providers/{provider}` — sets `is_active=False` **and**
  overwrites `access_token`/`refresh_token` with empty strings in the same transaction (discard, not
  just deactivate). A disconnected workspace loses access on the very next call because
  `apollo_oauth.py` re-reads the connection per call and treats `is_active=False` as
  `ProviderNotConfiguredError`.
  **Gate:** `test_outbound_provider_oauth.py::test_disconnect_discards_tokens_and_blocks_next_call`.

- [ ] **C4.** `apollo_oauth.py` — `search()` (People Search, free, returns **no** emails) and
  `find()` (`people/match`, paid). **Placeholder guard:** any returned address equal to or matching
  `email_not_unlocked@*` is treated as **no match** — never stored, never counted, never shown. The
  inbound `identity_providers/apollo.py` already rejects this (commit `06d5345`); Phase 2
  reimplements it locally rather than importing, so the two layers stay decoupled.
  Rate limits are **per Apollo TEAM, not per key** (research-c) — all keys in a customer workspace
  share the limit, so the backoff in Step F must be keyed on `(workspace_id, provider)`, not on the
  token.
  **Gate:** `tests/unit/test_verification_gate.py::test_apollo_placeholder_email_never_treated_as_address`.

### Step D — Verification + provenance

- [ ] **D1.** Verification result persistence. The verification row is written by the verify job and
  read by `is_sendable_prospect` (Phase 1). Phase 2 writes it via the Phase-1 model field/table
  Phase 1 exposes (`prospects.verification` reference — exact column/table name confirmed against
  `apps/api/models/prospect.py` at EXECUTE; if Phase 1 shipped only a reference column and no row
  store, Phase 2's single migration adds the `prospect_verifications` table).
  Invariant: **no code path other than the verify job writes a passing verification row.**
  **Gate:** `tests/integration/test_outbound_credits.py` fixture + a source-scan assertion that the
  passing-status literal is written in exactly one module.

- [ ] **D2.** Pattern-inferred addresses (B1) and Apollo placeholders (C4) can never reach a passing
  verification row: the verify job refuses to run on a prospect whose `email_status` is
  `pattern_guess` unless a real verifier call is made and returns `valid`.
  **Gate:** `test_verification_gate.py::test_verify_gate_blocks_unverified_and_catch_all`.

- [ ] **D3.** Provenance write. One `ProspectProvenance` row per **fetch** (not per prospect):
  `provider`, `retrieved_at`, `fields` (which fields this fetch supplied), `confidence`,
  `expires_at = retrieved_at + PROVIDER_TTL_DAYS[provider]`. After every write, recompute
  `prospect.expires_at = min(p.expires_at for p in provenance)`.
  **Gate:** `test_outbound_credits.py::test_provenance_record_five_fields_and_min_expiry`.

### Step E — Metering

- [ ] **E1.** `check_outbound_credits_allowed(db, workspace_id)` + `increment_outbound_credits(db,
  workspace_id, n=1)` in `billing.py`, mirroring `check_usage_allowed`/`increment_usage` exactly,
  including the **lazy monthly reset** anchored on `workspaces.outbound_cycle_reset_at` (there is no
  scheduler in this deployment; the counter rolls over the first time it is checked in a new
  calendar month). Increment uses an atomic `UPDATE … SET outbound_credits_used =
  outbound_credits_used + n` (never read-modify-write).
  **Gate:** `test_outbound_credits.py::test_lazy_monthly_reset_rolls_counter`.

- [ ] **E2.** `PLAN_OUTBOUND_CREDITS: dict[str, Optional[int]]` + `get_effective_outbound_plan(plan,
  outbound_period_end, now=None)` appended to `billing.py` **below** the existing blocks. Values are
  operator placeholders per G-6, with the same "unknown plan falls back to the most restrictive
  tier" posture as `get_site_limit`. `PLAN_LIMITS`, `PLAN_SITE_LIMITS`, `PLAN_SEAT_LIMITS`,
  `get_effective_plan`, `check_usage_allowed`, `increment_usage` are **not edited**.
  **Gate:** `test_outbound_credits.py::test_inbound_billing_symbols_unchanged` (asserts
  `PLAN_LIMITS == {"free": 10, "pro": 50, "max": None}` and that `get_effective_plan` is importable
  with its current signature).

- [ ] **E3a.** `apps/api/services/usage_logger.py` — **additive kwarg only**: add
  `workspace_id: str | None = None` to `log_api_call`'s keyword-only signature and pass it through to
  `ApiUsageLog(workspace_id=workspace_id, ...)`. Nothing else in the module changes. Every existing
  call site omits the kwarg and is byte-unchanged in behaviour. Phase 1 adds the
  `api_usage_logs.workspace_id` column; this is its only writer.
  **Arbitrated 05-09-26 — assigned to Phase 2** (umbrella `## Pre-PVL Conflict Resolution` C5, log
  item A5). No longer blocked.
  **Gate:** `test_outbound_credits.py::test_log_api_call_accepts_workspace_id_and_existing_callers_unchanged`
  — asserts the new kwarg defaults to `None` and that a call omitting it still writes a row with
  `workspace_id IS NULL`.

- [ ] **E3b.** `apps/api/services/api_pricing.py` — **additive keys only**, namespaced so no existing
  key changes value: `"prospecting:hunter-find"`, `"prospecting:millionverifier"`,
  `"prospecting:pdl-search"`, `"prospecting:apollo-oauth"`. The existing `"hunter": 0.0` and
  `"pdl": 0.28` describe the INBOUND plans and must not be touched — without the namespaced keys
  every prospecting call logs `cost_usd=0.0` and the spend cap in E4 has no cost basis. Values are
  operator placeholders until G-6 (see the Known-Gap row).
  **Arbitrated 05-09-26 — assigned to Phase 2** (C6 / log item A6). No longer blocked.
  **Gate:** `test_outbound_credits.py::test_prospecting_price_keys_present_and_inbound_keys_unchanged`.

- [ ] **E3c.** Call `log_api_call(provider=…, category="prospecting", operation=…,
  workspace_id=…, success=…, response_time_ms=…, db=db)` at every paid call site, with the provider
  string resolving to one of E3b's namespaced keys.
  **Gate:** `test_outbound_credits.py::test_paid_call_writes_api_usage_row_with_workspace_id`.

- [ ] **E4.** Fail-closed Redis daily Beam-spend cap, in a new section of the prospecting package
  (NOT in `usage_limits.py`, which is unclaimed):
  - key `outbound_spend:{workspace_id}:{YYYYMMDD}`, 2-day TTL set on first incr.
  - `get_outbound_spend_usage()` — on **any** Redis exception returns
    `settings.outbound_daily_spend_cap` (i.e. "already exhausted"), copying
    `get_osint_paid_usage`'s fail-closed posture verbatim. Do **not** copy `get_osint_usage`'s
    fail-open `return 0`.
  - `outbound_spend_budget_left(workspace_id) -> bool`.
  - Not BYOK-exempt: these are SYSTEM keys, the operator pays (same reasoning as the paid-OSINT
    block's comment).
  **Gate:** `test_outbound_credits.py::test_spend_cap_fails_closed_when_redis_down` (patch the redis
  client to raise) + `::test_credit_exhaustion_stops_paid_steps`.

- [ ] **E5.** AC-18 isolation regression: run a full mock search → find → verify journey, then assert
  `users.monthly_identified_count` is byte-identical, `resolution_logs` row count unchanged, and the
  per-site daily identification budget counter (`usage_limits.get_resolution_attempts_today`)
  unchanged.
  **Gate:** `test_outbound_credits.py::test_outbound_meter_decrements_inbound_counters_frozen`.

### Step F — Jobs, config, mount

- [ ] **F1.** `apps/api/tasks/outbound_prospecting.py` — Celery tasks
  `run_outbound_search_task(workspace_id, provider, filters)` and
  `run_outbound_verify_task(workspace_id, prospect_ids)`, following `tasks/ads_tasks.py` exactly:
  `asyncio.run(_run(...))` (fresh loop per task — reusing the worker loop breaks asyncpg), service
  imported **inside** the function to avoid a circular import, `async_session()` per run. Falls back
  to a synchronous in-request path when `settings.outbound_async_jobs` is off, so a worker-less
  deploy never silently swallows a job (the `ads_async_push` precedent).
  Per-provider backoff keyed on `(workspace_id, provider)` — a Redis cooldown key set on
  `ProviderUnavailableError`, checked before the next call.
  **Gate:** `test_prospecting_registry.py::test_task_falls_back_to_sync_when_async_off`.

- [ ] **F2.** `config.py` — append the full `## ─── Outbound prospecting ───` block below Phase 1's
  `outbound_prospecting_enabled` line. Settings (all defaults chosen to be inert):
  `outbound_pdl_search_enabled: bool = False` (G-1), `outbound_apollo_oauth_enabled: bool = False`
  (G-4), `outbound_apollo_client_id: str = ""`, `outbound_apollo_client_secret: str = ""`,
  `outbound_apollo_scopes: str = ""`, `millionverifier_api_key: str = ""`,
  `outbound_daily_spend_cap: int = 50`, `outbound_provider_timeout: float = 10.0`,
  `outbound_async_jobs: bool = False`, `outbound_hunter_ttl_days`/`_pdl_`/`_apollo_` TTL ints.
  Every setting carries a one-line comment naming its gate and its rollout order.
  **Does not touch** the existing `hunter_api_key` / `apollo_api_key` lines (their stale free-tier
  comments are a known defect owned by no phase — record in Test Infra Notes, do not fix here).
  **Gate:** `test_prospecting_registry.py::test_outbound_settings_default_inert`.

- [ ] **F3.** `main.py` — append the router mount, guarded so that with
  `outbound_prospecting_enabled=False` every route 404s (Phase 1 established the pattern; Phase 2
  reuses it, does not invent a second one).
  **Gate:** `tests/integration/test_outbound_provider_oauth.py::test_outbound_provider_routes_404_when_flag_off`.

---

## Touchpoints

- `apps/api/services/prospecting/**` (new package — 8 modules)
- `apps/api/models/outbound_provider_connection.py` + one migration (new)
- `apps/api/routers/outbound_providers.py`, `apps/api/tasks/outbound_prospecting.py` (new)
- `apps/api/services/billing.py`, `apps/api/config.py`, `apps/api/main.py` (narrow append-only modify)
- Read-only imports: `identity_providers/base.py`, `encryption.py`, `oauth_state.py`,
  `workspace_access.py`, `models/workspace.py`, `models/prospect.py`, `outbound/prospect_gate.py`
- 5 new test files (3 unit, 2 integration)
- Arbitrated to Phase 2 on 05-09-26 (C5/C6): `usage_logger.py` (additive kwarg only), `api_pricing.py` (additive namespaced keys only)

---

## Public Contracts

**New HTTP endpoints** (all flag-gated, workspace-scoped, 404 on foreign workspace, never 403):

| Method + path | Min role | Purpose |
|---|---|---|
| `GET /api/v1/outbound/providers/status` | member | Which providers this workspace has connected |
| `GET /api/v1/outbound/providers/connect/{provider}` | owner | Returns `auth_url`; refuses without an encryption key |
| `GET /api/v1/outbound/providers/callback/{provider}` | (state-authenticated) | Stores encrypted tokens |
| `DELETE /api/v1/outbound/providers/{provider}` | owner | `is_active=False` + token discard |
| `POST /api/v1/outbound/search` | member | Enqueue an ICP search job |
| `POST /api/v1/outbound/verify` | member | Enqueue a verification job |

**New internal contracts:** `services.prospecting.registry.get_provider/supported_providers/is_ready`;
`ProspectingProvider.search/find/verify`; `ProviderResult`, `VerificationResult`,
`PROVIDER_TTL_DAYS`, `CAPABILITIES`, `READY`;
`billing.PLAN_OUTBOUND_CREDITS`, `billing.get_effective_outbound_plan`,
`billing.check_outbound_credits_allowed`, `billing.increment_outbound_credits`;
`outbound_spend_budget_left`.

**Explicitly unchanged (regression-asserted):** every `identity_providers/*` client, the identity
resolver waterfall, `is_emailable_identity` (signature + both tripwires), `PLAN_LIMITS`,
`get_effective_plan`, `check_usage_allowed`, `increment_usage`, `daily_resolution_budget`, the
per-site OSINT budgets, `EmailSender`, `campaign_sender`.

---

## Test Plan (vc-test-coverage-plan, Parts A/B/C)

Part A complete: `process/context/tests/all-tests.md` and its full routing chain
(`TESTING.md`, `tests/conftest.py`, `apps/web/e2e/`) loaded; existing blast-radius-adjacent tests
discovered — `tests/unit/test_ads_*.py` (7 files, the registry/flag-off/rate-limit pattern),
`tests/unit/test_enrichment_fallback.py`, `tests/unit/test_osint_scanner.py`,
`tests/integration/test_usage_limits.py`, `tests/integration/test_ads_flag.py`,
`tests/integration/test_billing_gumroad_routes.py`.

**Area: `apps/api/services/prospecting/**` (provider registry + clients)**

| Tier | Scenario | Command / Steps | Proves | Does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `test_capability_map_matches_implemented_methods` | `.venv/bin/python -m pytest tests/unit/test_prospecting_registry.py -m unit -q` exits 0 | Registry shape matches the ads precedent | Real provider behavior |
| Fully-Automated | `test_every_provider_returns_without_key_in_mock_mode` (parametrized) | same | AC-19 mock parity for every registered provider | Response-shape fidelity vs live |
| Fully-Automated | `test_mock_provider_deterministic_across_two_runs` | same | Deterministic keyless fakes | — |
| Fully-Automated | `test_pdl_not_ready_when_gate_flag_off` | same | G-1 gate is structural, not advisory | PDL live licensing |
| Hybrid | Hunter sandbox find+verify | `HUNTER_API_KEY=test-api-key MOCK_EXTERNAL_APIS=false .venv/bin/python -m pytest tests/unit/test_prospecting_registry.py -k hunter_sandbox -q` — precondition: network + Hunter's documented `test-api-key` sandbox (3 endpoints) | Real Hunter response shape | Paid-tier behavior, quota |
| Hybrid | MillionVerifier sandbox status mapping | `MILLIONVERIFIER_API_KEY=API_KEY_FOR_TEST` and `=API_KEY_FOR_CATCH_ALL`, same runner, `-k millionverifier_sandbox` — precondition: network | valid vs catch_all mapping against the real API | Bulk/large-list behavior |
| Agent-Probe | PDL Person Search against the PDL sandbox | Manual: run one search with the sandbox key, confirm `country` is ISO-2 and confidence is present | Live PDL field availability | Nothing until G-1 clears |
| Known-Gap | Apollo live OAuth handshake | — | — | Apollo has **no sandbox** (research-c). Requires an approved partner app (G-4) + founder double opt-in. See §Known Gaps. |

**Area: `outbound_provider_connections` + OAuth router**

| Tier | Scenario | Command / Steps | Proves | Does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `test_connect_callback_stores_encrypted_token`, `test_callback_rejects_unknown_state`, `test_connect_refuses_without_encryption_key`, `test_disconnect_discards_tokens_and_blocks_next_call`, `test_outbound_provider_routes_404_when_flag_off` | `DATABASE_URL=postgresql+asyncpg://…@localhost:5433/retarget_agent_test OUTBOUND_PROSPECTING_ENABLED=true .venv/bin/python -m pytest tests/integration/test_outbound_provider_oauth.py -m integration -q` | OAuth state discipline, encryption-at-rest, disconnect revocation, flag-off silence | That a real Apollo token is accepted |
| Hybrid | Migration live round-trip | Disposable `postgres:16-alpine`; `DATABASE_URL` pinned to the container; `alembic -c apps/api/alembic.ini upgrade head` → `downgrade <prev>` → `upgrade head`; single head asserted via `alembic heads` | Migration is reversible against real PG, unique index present | Prod apply |
| Agent-Probe | Consent-screen copy review | Manual: read the Apollo consent screen, confirm it names the scopes and that Beam stores no key | Human judgment on consent honesty | — |

**Area: metering (`billing.py` block, credit counter, Redis cap, `api_usage_logs`)**

| Tier | Scenario | Command / Steps | Proves | Does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `test_lazy_monthly_reset_rolls_counter`, `test_inbound_billing_symbols_unchanged`, `test_paid_call_writes_api_usage_row_with_workspace_id`, `test_spend_cap_fails_closed_when_redis_down`, `test_credit_exhaustion_stops_paid_steps`, `test_outbound_meter_decrements_inbound_counters_frozen` | `DATABASE_URL=…localhost:5433/retarget_agent_test OUTBOUND_PROSPECTING_ENABLED=true .venv/bin/python -m pytest tests/integration/test_outbound_credits.py -m integration -q` | AC-18 in full, fail-closed posture, ledger write | Real money |
| Fully-Automated | Full-lane regression | `.venv/bin/python -m pytest tests/unit -m unit -q` and `.venv/bin/python -m pytest tests/ -m integration -q` | No regression across the repo | — |
| Known-Gap | Real per-call cost accuracy | — | — | Prices in `api_pricing.py` are operator placeholders until G-6. Backlog stub required (see below); the AC-18 **mechanism** is Fully-Automated, only the *numbers* are the gap, so no AC is left proven by a Known-Gap alone. |

**Area: verification gate + provenance**

| Tier | Scenario | Command / Steps | Proves | Does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `test_pattern_guess_never_labeled_verified`, `test_status_mapping_only_valid_passes`, `test_apollo_placeholder_email_never_treated_as_address`, `test_verify_gate_blocks_unverified_and_catch_all` | `.venv/bin/python -m pytest tests/unit/test_verification_gate.py -m unit -q` | AC-6 in full | Real catch-all domain behavior |
| Fully-Automated | `test_provenance_record_five_fields_and_min_expiry` | integration command above | AC-7 storage half | The first-email source line (Phase 4a) |

**Area: AC-5 no-key tripwire**

| Tier | Scenario | Command / Steps | Proves | Does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `test_no_beam_apollo_key_referenced_anywhere_in_outbound` (source-text + AST import scan) | `.venv/bin/python -m pytest tests/unit/test_no_apollo_key_in_outbound.py -m unit -q` | AC-5 structural half | That Apollo will approve the partner app |

### Gap resolution

| Gap | Resolution options |
|---|---|
| Apollo live OAuth handshake (no sandbox exists) | A) Not writable — no sandbox. B) Requires an approved Apollo partner app (G-4). **C) Accept as a named known-gap** with the Agent-Probe manual leg queued for the moment G-4 clears; the structural half (no Beam key, no paste box, disconnect works) is Fully-Automated today. D) Backlog stub `outbound-apollo-partner-handshake_NOTE_05-09-26.md` for the G-4 gate; the repeatable probe scenario is already recorded as leg L3 of `backlog/outbound-live-send-probe_NOTE_05-09-26.md`. **Chosen: C + D.** |
| PDL Person Search live field availability | A) — B) PDL sandbox key (research-c: sandbox ✅). **C) Agent-Probe once G-1 clears.** D) Backlog stub `outbound-pdl-g1-live-probe_NOTE_05-09-26.md` for the G-1 gate; the repeatable probe scenario is already recorded as leg L4 of `backlog/outbound-live-send-probe_NOTE_05-09-26.md`. **Chosen: C + D.** |
| Real per-call cost accuracy | **A) Namespaced placeholder keys in `api_pricing.py` now**, real numbers at G-6. B) — C) Known-gap on the *numbers* only. D) Backlog stub `outbound-provider-pricing-g6_NOTE_05-09-26.md`. **Chosen: A + D.** |
| Provider response fixtures invented rather than recorded | **A) Record real sandbox responses (Hunter `test-api-key`, MillionVerifier test keys) into `tests/fixtures/` during the Hybrid legs and build every unit fixture from those** — the ip-org lesson (invented snake_case fixtures masked a 100%-skip bug). B) — C) — D) —. **Chosen: A.** |

### Missing test areas

| Area | Why untestable in this plan | Resolution |
|---|---|---|
| Apollo per-TEAM rate-limit behavior under real load | Needs a live Apollo team account and sustained traffic | Backlog stub; backoff correctness is unit-tested against a simulated 429 |
| Production migration apply | Prod DDL is an operator step; Railway auto-applies on push | Manual evidence pack + explicit operator step in the phase report |
| Concurrent credit-counter race at scale | Single-process pytest cannot produce real contention | Atomic `UPDATE` is the structural mitigation; note as a residual |

---

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| `.venv/bin/python -m pytest tests/unit/test_prospecting_registry.py -m unit -q` — `test_every_provider_returns_without_key_in_mock_mode` | Fully-Automated | AC-19 (mock branch on every new external call) |
| `.venv/bin/python -m pytest tests/unit/test_no_apollo_key_in_outbound.py -m unit -q` | Fully-Automated | AC-5 (no Beam Apollo key, no paste box) |
| `pytest tests/integration/test_outbound_provider_oauth.py -m integration -q` — `test_disconnect_discards_tokens_and_blocks_next_call` | Fully-Automated | AC-5 (disconnect revokes immediately) |
| `pytest tests/integration/test_outbound_provider_oauth.py` — `test_outbound_provider_routes_404_when_flag_off` | Fully-Automated | AC-19 (flag-off leaks no surface) |
| `.venv/bin/python -m pytest tests/unit/test_verification_gate.py -m unit -q` — `test_pattern_guess_never_labeled_verified`, `test_verify_gate_blocks_unverified_and_catch_all` | Fully-Automated | AC-6 (verification mandatory before sendable) |
| `test_verification_gate.py::test_apollo_placeholder_email_never_treated_as_address` | Fully-Automated | AC-4 (no placeholder address shown as real) |
| `pytest tests/integration/test_outbound_credits.py` — `test_provenance_record_five_fields_and_min_expiry` | Fully-Automated | AC-4 + AC-7 (provider + date + confidence + expiry on every row) |
| `pytest tests/integration/test_outbound_credits.py` — `test_outbound_meter_decrements_inbound_counters_frozen` | Fully-Automated | AC-18 (inbound counters and budget unchanged) |
| `pytest tests/integration/test_outbound_credits.py` — `test_spend_cap_fails_closed_when_redis_down`, `test_credit_exhaustion_stops_paid_steps` | Fully-Automated | AC-18 (exhaustion stops paid steps; never blocks sending) |
| Hunter `test-api-key` sandbox find+verify, MillionVerifier `API_KEY_FOR_TEST` / `API_KEY_FOR_CATCH_ALL` | Hybrid | AC-6 (real verifier status vocabulary), AC-4 (real response shape) |
| Migration up/down/up on a disposable `postgres:16-alpine`, `DATABASE_URL` pinned to the container | Hybrid | AC-19 (schema additive and reversible) |
| PDL sandbox search field availability | Agent-Probe | AC-4 (provenance fields exist live) — gated on G-1 |
| Apollo live partner OAuth handshake | Agent-Probe (founder **double opt-in** required; billed/live third-party call, no sandbox exists) | AC-5 residual |

---

## Test Infra Improvement Notes

- **Record, never invent, provider fixtures.** Every unit fixture for Hunter/MillionVerifier/PDL must
  be built from a response captured during the Hybrid sandbox legs and committed under
  `tests/fixtures/prospecting/`. The ip-org phase lost a cycle to invented snake_case fixtures that
  masked a 100%-skip bug; the same failure mode is live here.
- **Unique index must be declared twice.** The `(workspace_id, provider)` unique index goes in BOTH
  the model `__table_args__` and the migration with a textually identical definition — the conftest
  lane builds schema with `create_all` and never runs alembic. Consider a shared constant (the
  engage-learning-agent `_DEDUP_PREDICATE` pattern) if a partial predicate is ever added.
- **Docker detection.** Use `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'`, never `which docker`.
  "environment-blocked" is not a valid known-gap category in this repo.
- **Concurrent pytest hazard.** All pytest runs share `retarget_agent_test`. For a peer-proof run use
  a disposable Postgres **and** a disposable Redis with BOTH URLs pinned inline.
- **Stale config comments (owned by no phase):** `config.py` Hunter "25 free/month" (now 50) and
  Apollo "10K credits free/month" (actually 900/seat/YEAR ≈ 75/mo — a ~130× overstatement), plus
  `api_pricing.py` `"pdl": 0.28` describing the inbound plan. Phase 2 does not fix them (out of its
  claimed block); record a backlog stub.
- Backlog stubs to register at EXECUTE: `outbound-apollo-partner-handshake_NOTE_05-09-26.md`,
  `outbound-pdl-g1-live-probe_NOTE_05-09-26.md`, `outbound-provider-pricing-g6_NOTE_05-09-26.md`,
  `outbound-config-comment-drift_NOTE_05-09-26.md`.

---

## Phase Completion Rules

- Code-complete with gates unrun = 🔨 CODE DONE.
- Live-provider legs are **needs-live-provider**: they require founder double opt-in and are
  Agent-Probe until then. Their absence does not block ✅ VERIFIED for the mock+scaffolding scope,
  but must be recorded as a named known-gap with a backlog stub.
- Flag-ON evidence against real local infra is required; **flag-OFF-only evidence is vacuous** (the
  icp_fit silent no-op survived 4 PVL cycles and 2 EVL passes on flag-OFF evidence).
- No behavior in this phase may reach PASS on a Known-Gap alone (every AC above has at least one
  Fully-Automated or Hybrid row).
- ✅ VERIFIED only after user confirmation **and** the high-risk manual evidence pack.

---

## Acceptance Criteria (phase-level)

- With mock mode on, search → find → verify → provenance completes deterministically with zero
  network calls, twice, with identical output.
- No code path in `services/prospecting/`, `routers/outbound_providers.py` or
  `tasks/outbound_prospecting.py` reads a Beam-owned Apollo key, imports `key_vault`, or exposes a
  paste-box endpoint for Apollo.
- An address without a stored passing verification row is never sendable by `is_sendable_prospect`.
- Every returned candidate carries provider + retrieval date + confidence + expiry, and
  `prospects.expires_at` equals the minimum provenance expiry.
- A full outbound provider journey leaves `monthly_identified_count`, `resolution_logs` count and the
  per-site daily identification budget unchanged.
- Exhausting the daily Beam-spend cap fails closed (refuses the paid call) and is visible in the job
  result; a Redis outage also fails closed.
- With the master flag off, every outbound provider route returns 404 and no scheduler job registers.

---

## Exit Gate

```bash
# 1. Unit lane
.venv/bin/python -m pytest tests/unit -m unit -q
# Expected: 0 failed (incl. the no-Apollo-key tripwire and the verification-gate tests)

# 2. Integration lane, flag ON, against real local Postgres + Redis
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5433/retarget_agent_test \
OUTBOUND_PROSPECTING_ENABLED=true \
.venv/bin/python -m pytest tests/ -m integration -q
# Expected: 0 failed; outbound OAuth + credits tests green

# 3. Migration live round-trip on a DISPOSABLE Postgres (never the dev DB, never .env's DSN)
#    DATABASE_URL pinned to the disposable container:
#      alembic -c apps/api/alembic.ini heads      -> single head, note it
#      alembic -c apps/api/alembic.ini upgrade head
#      alembic -c apps/api/alembic.ini downgrade <prev-rev>
#      alembic -c apps/api/alembic.ini upgrade head
# Expected: clean up/down/up, single head, unique index present after upgrade
```

- All checklist items checked; phase report written; `vc-security` STRIDE findings recorded;
  the four backlog stubs registered; high-risk manual evidence pack produced.

---

## Blockers That Would Justify BLOCKED Status

- ~~The two unclaimed files (`usage_logger.py`, `api_pricing.py`) are not arbitrated~~ —
  **RESOLVED 05-09-26.** Both are now Phase 2 registry claims (additive-only). Steps E3a/E3b/E3c are
  implementable; this is no longer a blocker.
- G-1 refused outright **and** Hunter Discover proves insufficient for any usable ICP search
  (→ escalate; PDL-less search is the planned fallback, so a hard block is unlikely).
- Apollo's OAuth partner endpoints cannot be discovered from primary docs (→ ship mock +
  scaffolding, record as a known-gap; **never guess signatures**).
- Encryption key material unavailable in the test environment for the token round-trip tests.
- Phase 1's `Prospect`/`ProspectProvenance` models differ materially from what this plan assumes
  (→ return to PLAN-SUPPLEMENT, do not improvise a second store).

---

## Phase Loop Progress

`R → I → P → PVL → E → EVL → UP` (SKIPS SPEC).

- [ ] 1. RESEARCH — research-agent: prior phase reports read; test context loaded; plan drift checked
- [ ] 2. INNOVATE — innovate-agent: approach decided; Decision Summary written
- [ ] 3. PLAN-SUPPLEMENT — plan-agent: phase plan updated (or "n/a — research clean")
- [ ] 4. PVL — vc-validate-agent: full V1-V7; validate-contract written
- [ ] 5. EXECUTE — checklist done; per-section test gates green
- [ ] 6. EVL — gates green; follow-up stubs registered; EVL HANDOFF SUMMARY written
- [ ] 7. UPDATE PROCESS — phase report written, umbrella state updated, commit done

**Validate-contract required before execute.**

---

## Strategy Recommendation (vc-agent-strategy-compare, per-phase)

Score 6/7 (S1, S2, S4, S6, S7; S3 no). **Recommended: parallel subagents — 3 `vc-execute-agent` legs
(opus)** partitioned by disjoint file groups: (1) `services/prospecting/**` provider clients +
registry + `config.py` block, (2) `outbound_provider_connections` model + OAuth router + migration +
`main.py` mount, (3) metering (`billing.py` block, credit counter, Redis cap). The three groups share
no file; `config.py` is written once by leg 1 **before** legs 2 and 3 start (they read
`settings.*`). PVL fan-out: 3 `vc-validate-agent` legs (**fable**) — provider mock determinism,
OAuth/token STRIDE, credit-isolation (AC-18) adversarially. Rejected: sequential (slow, three
genuinely disjoint surfaces); agent team (no mid-run coordination needed once the file partition is
fixed by the registry).

---

## Known Gaps (named, each with a backlog stub — none is a terminal PASS)

| Gap | Class | Stub |
|---|---|---|
| Apollo live partner OAuth handshake (no sandbox exists; needs G-4 + founder double opt-in) | needs-live-provider | Probe scenario is leg **L3** of `backlog/outbound-live-send-probe_NOTE_05-09-26.md` (created 05-09-26); the G-4 gate itself is tracked separately as `outbound-apollo-partner-handshake_NOTE_05-09-26.md`, written at this phase's UPDATE PROCESS |
| PDL Person Search live field availability (needs G-1) | needs-live-provider | Probe scenario is leg **L4** of `backlog/outbound-live-send-probe_NOTE_05-09-26.md` (created 05-09-26); the G-1 gate itself is tracked separately as `outbound-pdl-g1-live-probe_NOTE_05-09-26.md`, written at this phase's UPDATE PROCESS |
| Real per-call provider prices (placeholders until G-6) | operator-gated | `outbound-provider-pricing-g6_NOTE_05-09-26.md` |
| Stale `config.py` / `api_pricing.py` provider comments (unowned) | doc drift | `outbound-config-comment-drift_NOTE_05-09-26.md` |

---

## Resume and Execution Handoff

1. **Selected plan file path:**
   `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-02-providers-metering_PLAN_05-09-26.md`
2. **Last completed step:** not started (plan written 05-09-26)
3. **Validate-contract status:** pending — vc-validate-agent has not run
4. **Supporting context loaded:** `process/context/all-context.md`,
   `process/context/tests/all-tests.md` (+ `TESTING.md`, `tests/conftest.py`, `apps/web/e2e/`),
   `outbound-prospecting_SPEC_02-09-26.md`, `outbound-prospecting_INNOVATE-DECISIONS_02-09-26.md`
   (decisions 4/5/9), `research-c-apollo-provider-licensing_REF_02-09-26.md`,
   `phase-blast-radius-registry.md` § Phase 2; source read: `services/ads/{base,factory}.py`,
   `services/identity_providers/{base,hunter,apollo,pdl}.py`,
   `services/{usage_logger,api_pricing,usage_limits,billing,encryption}.py`,
   `models/{email_sender_account,api_usage}.py`, `routers/email_sender_oauth.py`,
   `tasks/ads_tasks.py`, `config.py` provider + osint blocks
5. **Next step for a fresh agent:** spawn `vc-research-agent` for Phase 2 RESEARCH (loop step 1).
   RESEARCH must (a) confirm Phase 1's `Prospect`/`ProspectProvenance` column names on disk, (b) run
   `vc-docs-seeker` for all four provider APIs and replace every
   `UNVERIFIED — confirm in phase RESEARCH` marker, (c) re-read the live alembic head with
   `DATABASE_URL` pinned to `localhost:5433`, and (d) confirm the orchestrator arbitrated
   `usage_logger.py` / `api_pricing.py`.

---

## Handoff to Phase Planner

Complete. Remaining planner work is RESEARCH-dependent only: replace each
`UNVERIFIED — confirm in phase RESEARCH` marker with a `vc-docs-seeker`-confirmed signature, and
reconcile the D1 verification-row storage against Phase 1's shipped `models/prospect.py`.

**Next step:** ENTER VALIDATE MODE for this phase plan (RIPER-5 PVL, loop step 4).

---

## Validate Contract

vc-validate-agent writes this section
