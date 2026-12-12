---
name: report:outbound-prospecting-phase-blast-radius-registry
description: "Outbound Prospecting — per-phase blast-radius claims and shared-file arbitration; single writer at outer PLAN, append-only thereafter"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: report
  feature: outbound-prospecting
  phase: umbrella
---

# Phase Blast-Radius Registry — Outbound Prospecting

**Program:** outbound-prospecting
**Umbrella plan:** `outbound-prospecting-umbrella_PLAN_05-09-26.md` (same folder)
**Written by:** M1 (outer PLAN, 05-09-26) — the single writer at program kickoff.
**Arbitrated by:** M3 (outer PLAN consistency review, 05-09-26) — the single writer for the
arbitration pass. Every change M3 made is logged in the umbrella's
`## Pre-PVL Arbitration Log (05-09-26)`. After this pass the file is append-only again.

## How to use this file

- Claims below are **authoritative** for the parallel phase planners. A planner may add detail
  inside its own `## Phase N` section; it may **not** claim a file another phase already owns.
- Append-only after kickoff. Never rewrite another phase's section.
- No `status:` field appears below — all claims are active. Values written later by the orchestrator
  are limited to `BLOCKED-skipped` / `DONE` / `SUPERSEDED`.
- If a phase discovers it needs a file owned by another phase: do **not** take it. Add a
  `## Potential Blast Radius Conflicts` note to your phase plan and surface it.

---

## Shared-File Arbitration (one owner per file per edit)

| Shared file | Owner(s) and rule |
|---|---|
| `apps/api/config.py` | Phase 1 adds the master `outbound_prospecting_enabled` flag only. **Phase 2 is the sole owner of the full `## ─── Outbound prospecting ───` settings block.** Phases 3–6 add settings **only** by appending inside that block, never restructuring it. |
| `apps/api/services/billing.py` | **Phase 2 first appender** (`PLAN_OUTBOUND_CREDITS` + `get_effective_outbound_plan`). **Phase 5 second and final appender** (outbound plan resolution + limits). No other phase edits this file. Neither appender may touch `PLAN_LIMITS`, `monthly_identified_count`, or `daily_resolution_budget`. |
| `apps/api/services/email_sender.py` | **Phase 0** adds the `mock_external_apis` branch. **Phase 4a** adds the additive `purpose` kwarg + outbound refusal. No other phase. |
| `apps/api/models/email_sender_account.py` (`email_senders`) | **Phase 4a is the sole owner of the model edit** (adds `daily_cap`, `paused_at`, `complaint_count`). **Phase 4b writes provider values only** (`provider="microsoft"`) and adds no column to this model. |
| `apps/api/services/suppression.py` | **Phase 4a sole owner** (expose the send-time both-scope check). Phase 1 only *reads* the existing `SUPPRESSED_SCOPES` tuple. |
| `apps/api/routers/unsubscribe.py` | **Phase 4a sole owner** (RFC 8058 POST handler). |
| `apps/api/routers/billing.py` | **Phase 5 sole owner** — the additive second-Gumroad-product branch inside `gumroad_webhook` (`apps/api/routers/billing.py:545`) only. **Arbitrated 05-09-26 (M3):** the kickoff registry named `apps/api/routers/webhooks.py`, which contains only the SendGrid and Leadpipe handlers — verified on disk. `apps/api/routers/webhooks.py` is claimed by **no phase**. |
| `apps/web/src/app/dashboard/layout.tsx` | **Append-only, in phase order:** Phase 3 first appender → 4a → 4b → 5 → 6. Each phase appends nav entries only; never reorder or edit `EASYTRACK_ITEMS`, `EASYENGAGE_ITEMS`, `GENERAL_ITEMS` or `ADMIN_ITEM`. Phase 3 lands the `OUTBOUND_ITEMS: NavItem[]` group and its render block; later phases add entries to that group. **Added 05-09-26 (M3)** — resolves Phase 3 Conflict 2. |
| `apps/api/jobs/scheduler.py` | **Phase 4b sole owner** — registers the outbound thread-polling job only, gated at BOTH registration and runtime on the 4b flag (coop-expiry-sweep precedent; Phase 4b Step C1). No other phase registers a job: **Phase 6 deliberately ships no scheduler registration** (on-demand `scan_workspace` only — its fail-closed spend posture, Phase 6 Conflict 2). **Added 05-09-26 (M3).** |
| `apps/api/main.py` (router mounts) | **Append-only, one mount block per phase, in phase order:** Phase 1 (workspaces) → Phase 2 (outbound providers) → Phase 3 (outbound search) → Phase 4a (outbound campaigns) → Phase 4b (outbound mailboxes) → Phase 5 (outbound usage) → Phase 6 (outbound warm). Never reorder or rewrite an earlier phase's mount. |
| `apps/web/src/lib/api-types.ts` | **Append-only, in phase order:** Phase 3 first appender → 4a → 4b → 5 → 6. Never rewrite an earlier append. |
| `apps/web/src/lib/api.ts` | Same append-only rule and same order as `api-types.ts`. |
| `apps/web/src/lib/plans.ts` | **Phase 5 sole owner** (`OUTBOUND_PLANS`). |
| `apps/web/src/app/pricing/page.tsx` + marketing copy surfaces | **Phase 5 sole owner.** |
| `pyproject.toml`, `tests/conftest.py` | **Phase 0 sole owner** (pytest marker fix). Later phases add test files, never marker configuration. |
| Alembic chain | **One migration per phase, chained onto the head observed LIVE at that phase's EXECUTE time** (`alembic -c apps/api/alembic.ini heads`), never onto a hash written down in a plan. Order: Phase 1 → Phase 2 → Phase 4a → Phase 4b (only if genuinely needed) → Phase 6 (only if genuinely needed). Phases 0, 3 and 5 ship **no** migration. |
| Frozen — no phase may edit | `apps/api/services/identity_classification.py` (`is_emailable_identity` + its tests/tripwire), `apps/api/models/team_member.py`, `apps/api/routers/team.py`, `apps/api/services/team.py`, `apps/api/schemas/team.py`, `apps/web/src/lib/use-site-role.ts`, `apps/api/services/campaign_sender.py`, every `engage_*` module, `apps/api/models/draft.py`. |

---

## Phase 0 — Prerequisites

**depends-on:** —

CREATE
- `tests/unit/test_mock_parity_send_path.py`

MODIFY
- `apps/api/services/email_sender.py` — `mock_external_apis` short-circuit branch only
- `apps/api/services/email_providers/gmail.py` — `mock_external_apis` branch in `send_message` only
- `pyproject.toml` — pytest marker configuration (sole owner)
- `tests/conftest.py` — marker application (sole owner)

VERIFY-ONLY (no edit)
- `apps/api/services/identity_providers/hunter.py` — **moved from MODIFY to VERIFY-ONLY 05-09-26 (M3).** The `mock_external_apis` branch already exists inside `_call_hunter_api` (`hunter.py:42`, verified on disk). Edit only if a network call without a branch is found; consistent with `phase-00-prerequisites_PLAN_05-09-26.md` §Blast Radius.
- `apps/api/services/identity_providers/apollo.py` (commit `06d5345` already landed)
- the `_GUARDED_FILES` / 3-argument AST tripwire test (commit `3b1534b` already landed)

---

## Phase 1 — Workspace + Prospect Store + Gate

**depends-on:** Phase 0

CREATE
- `apps/api/models/workspace.py`
- `apps/api/models/prospect.py`
- `apps/api/migrations/versions/<rev>_add_workspaces_and_prospects.py`
- `apps/api/services/workspace_access.py`
- `apps/api/services/outbound/__init__.py`
- `apps/api/services/outbound/prospect_gate.py`
- `apps/api/schemas/workspace.py`
- `apps/api/routers/workspaces.py`
- `tests/unit/test_prospect_gate.py`
- `tests/integration/test_workspace_tenancy.py`, `tests/integration/test_workspace_backfill.py`

MODIFY
- `apps/api/models/site.py` — add `workspace_id` column + relationship ONLY (`user_id` untouched)
- `apps/api/models/api_usage.py` (class `ApiUsageLog`, `__tablename__ = "api_usage_logs"`) — add nullable `workspace_id` ONLY. **Corrected 05-09-26 (M3):** the kickoff registry named `apps/api/models/api_usage_log.py`, which does not exist.
- `apps/api/config.py` — master `outbound_prospecting_enabled` flag ONLY
- `apps/api/main.py` — mount workspaces router (append)
- `apps/api/routers/sites.py` — call `get_or_create_default_workspace` on the true-create path inside `create_site` (`sites.py:101`) ONLY; no other change to the router. **Added 05-09-26 (M3)** — resolves Phase 1 Conflict 3; claimed by no other phase.
- `tests/unit/test_outbound_identity_gate.py` — **APPEND-ONLY.** The file already exists on disk (6,249 bytes). Phase 1 appends the `outbound:*` cases; it never edits or deletes an existing assertion (AC-8 forbids editing the shipped gate test to pass). **Moved from CREATE to MODIFY 05-09-26 (M3).**

MIGRATION CLAIM (single Phase 1 migration, `<rev>_add_workspaces_and_prospects.py`)
- `workspaces`, `prospects`, `prospect_provenance` tables; `sites.workspace_id`; `api_usage_logs.workspace_id`.
- `workspaces.icp_definition JSONB NULL` — **added 05-09-26 (M3)** on a SUPPLEMENT REQUEST from Phase 3 (Conflict 1). Whole ICP filter object, versioned by an inner `"v": 1` key, exactly like `sites.site_profile`. **Time-sensitive: it must be in the migration before Phase 1 EXECUTE**, because Phase 3 is downstream and the registry gives Phase 3 no migration of its own.

---

## Phase 2 — Providers + Metering

**depends-on:** Phase 1

CREATE
- `apps/api/services/prospecting/__init__.py`, `base.py`, `registry.py`, `hunter.py`, `millionverifier.py`, `pdl.py`, `apollo_oauth.py`, `mock.py`
- `apps/api/models/outbound_provider_connection.py`
- `apps/api/migrations/versions/<rev>_add_outbound_provider_connections.py`
- `apps/api/routers/outbound_providers.py`
- `apps/api/tasks/outbound_prospecting.py`
- `tests/unit/test_prospecting_registry.py`, `test_verification_gate.py`, `test_no_apollo_key_in_outbound.py`
- `tests/integration/test_outbound_provider_oauth.py`, `test_outbound_credits.py`

MODIFY
- `apps/api/config.py` — the full `## ─── Outbound prospecting ───` settings block (sole owner)
- `apps/api/services/billing.py` — `PLAN_OUTBOUND_CREDITS` + `get_effective_outbound_plan` (first appender)
- `apps/api/main.py` — mount outbound-providers router (append)
- `apps/api/services/usage_logger.py` — **additive kwarg only**: `workspace_id: str | None = None` on `log_api_call` plus passing it to `ApiUsageLog(...)`. `log_api_call` has no such parameter today (verified on disk), so Phase 1's `api_usage_logs.workspace_id` column has no writer without this. Zero behaviour change for the ~existing call sites that omit it. **Added 05-09-26 (M3)** — resolves Phase 2 Conflict 1; claimed by no other phase.
- `apps/api/services/api_pricing.py` — **additive keys only**, namespaced so no existing key changes value: `prospecting:hunter-find`, `prospecting:millionverifier`, `prospecting:pdl-search`, `prospecting:apollo-oauth`. `_DEFAULT_PRICES` has no `millionverifier` entry and its `"hunter": 0.0` / `"pdl": 0.28` describe the INBOUND plans (verified on disk); without namespaced keys every prospecting call logs `cost_usd=0.0` and the spend cap has no cost basis. **Added 05-09-26 (M3)** — resolves Phase 2 Conflict 2; claimed by no other phase.

READ-ONLY (import, never fork)
- `apps/api/services/identity_providers/base.py` (`_http_retry`, `ProviderUnavailableError`, `safe_failure_detail`)

---

## Phase 3 — ICP + Search UI

**depends-on:** Phase 2 · **parallel-safe with:** Phase 4a

CREATE
- `apps/api/routers/outbound_search.py`, `apps/api/schemas/outbound_search.py`
- `apps/api/services/outbound/ranking.py`, `apps/api/services/outbound/list_builder.py`
- `apps/api/services/outbound/icp_inference.py` + `tests/unit/test_icp_inference.py` — **added 05-09-26 (M3)**; inside Phase 3's exclusive `services/outbound/` namespace, claimed by no other phase
- `apps/web/src/app/dashboard/outbound/**` (search + candidates screens)
- `apps/web/e2e/outbound-search.spec.ts`
- `tests/integration/test_outbound_search.py`, `tests/unit/test_outbound_ranking.py`, `tests/unit/test_list_builder_jurisdiction.py`

MODIFY
- `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts` — FIRST appender
- `apps/api/main.py` — mount outbound-search router (append)
- `apps/web/src/app/dashboard/layout.tsx` — FIRST appender: adds the `OUTBOUND_ITEMS: NavItem[]` group + its render block, master-flag gated. Never reorder or edit the three existing groups. **Added 05-09-26 (M3)** — resolves Phase 3 Conflict 2.
- `apps/api/config.py` — append ≤3 settings INSIDE Phase 2's `## ─── Outbound prospecting ───` block; never restructure it

READ-ONLY
- the icp-fit semantic scorer (consume behind its flag; never edit)
- `apps/api/services/site_content.py` — the URL-fetch path for ICP inference (**not** a content-reader module; `research-b-explee-competitors_REF_02-09-26.md` §8 row 1 named the wrong module and Phase 3 corrected it)

---

## Phase 4a — Outreach Core

**depends-on:** Phase 2 · **parallel-safe with:** Phase 3

CREATE
- `apps/api/models/outbound_campaign.py` (campaigns, sequence steps, campaign contacts, touchpoints, approval audit)
- `apps/api/migrations/versions/<rev>_add_outbound_campaigns.py`
- `apps/api/services/outbound/sender.py`, `approval.py`, `source_line.py`, `token_whitelist.py`
- `apps/api/agents/outbound_planner.py`
- `apps/api/routers/outbound_campaigns.py`
- `apps/api/tasks/outbound_send.py`
- `apps/web/src/app/dashboard/outbound/campaigns/**`
- `tests/unit/test_outbound_token_whitelist.py`, `test_source_line.py`, `test_outbound_import_tripwire.py`, `test_email_sender_refuses_outbound.py`
- `tests/integration/test_outbound_approval.py`, `test_outbound_send_gates.py`

MODIFY
- `apps/api/models/email_sender_account.py` — additive `daily_cap`, `paused_at`, `complaint_count` (sole owner of this model edit)
- `apps/api/services/email_sender.py` — additive `purpose` kwarg + raise on `"outbound"`
- `apps/api/services/suppression.py` — send-time both-scope check (sole owner)
- `apps/api/routers/unsubscribe.py` — RFC 8058 POST handler (sole owner)
- `apps/api/main.py` — mount outbound-campaigns router (append)
- `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts` — append after Phase 3
- `apps/web/src/app/dashboard/layout.tsx` — append nav entries after Phase 3
- `apps/api/config.py` — append settings INSIDE Phase 2's block only

---

## Phase 4b — Mailbox Providers + Signals

**depends-on:** Phase 4a · **parallel-safe with:** Phase 5

CREATE
- `apps/api/services/email_providers/microsoft.py`
- `apps/api/services/outbound/thread_signals.py`, `apps/api/services/outbound/mailbox_health.py`
- `apps/api/routers/outbound_mailboxes.py`, `apps/api/tasks/outbound_signals.py`
- `apps/api/migrations/versions/<rev>_add_outbound_mailbox_signals.py` (ONLY if a column/table beyond 4a's is genuinely required)
- `apps/web/src/app/dashboard/outbound/mailboxes/**`
- `tests/unit/test_thread_signal_classification.py`, `test_no_body_storage.py`
- `tests/integration/test_outbound_mailbox_signals.py`

MODIFY
- `apps/api/services/outbound/sender.py` — provider dispatch branch only (4a created the file; 4b adds the microsoft branch — coordinate at RESEARCH if 4a is still in flight)
- `apps/api/main.py` — mount outbound-mailboxes router (append)
- `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts` — append after 4a
- `apps/web/src/app/dashboard/layout.tsx` — append nav entries after 4a
- `apps/api/jobs/scheduler.py` — **sole owner in this program.** Registers the outbound thread-polling job only, gated at BOTH registration and runtime on the 4b flag (Phase 4b Step C1; coop-expiry-sweep precedent). Never reorder or edit an existing `add_job` call. **Added 05-09-26 (M3)** — resolves Phase 6 Conflict 2: Phase 6 registers no job, so 4b is the only claimant.

EXPLICITLY FORBIDDEN
- widening the inbound Connect-Gmail consent scope string (test asserts it unchanged)
- adding columns to `email_senders` (4a owns that model edit)

---

## Phase 5 — Billing + SKU + Copy

**depends-on:** Phase 3 + Phase 4a · **parallel-safe with:** Phase 4b

CREATE
- `apps/api/routers/outbound_usage.py`
- `apps/web/src/app/dashboard/outbound/usage/**`
- `tests/unit/test_outbound_plan_limits.py`
- `tests/integration/test_outbound_billing_webhook.py`, `test_inbound_meter_unchanged.py`

MODIFY
- `apps/api/services/billing.py` — outbound plan resolution + limits (second and final appender), **and** the additive second-Gumroad-product branch inside `gumroad_webhook` (`billing.py:545`) — sole owner of both edits. **Corrected 05-09-26 (M3):** the kickoff registry put the Gumroad branch in `apps/api/routers/webhooks.py`; that file holds only the SendGrid and Leadpipe handlers. `apps/api/routers/webhooks.py` is claimed by no phase and must not be edited by this program.
- `apps/web/src/lib/plans.ts` — `OUTBOUND_PLANS` (sole owner)
- `apps/web/src/app/pricing/page.tsx` + marketing copy surfaces incl. `apps/web/public/beam/index.html` (sole owner — mind the static JSON-LD price drift)
- `apps/api/main.py` — mount outbound-usage router (append)
- `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts` — append after 4a
- `apps/web/src/app/dashboard/layout.tsx` — append nav entries after 4b

---

## Phase 6 — Warm Outbound

**depends-on:** Phase 4b + Phase 5

CREATE
- `apps/api/services/outbound/warm_trigger.py`, `apps/api/services/outbound/company_people.py`
- `apps/api/routers/outbound_warm.py`, `apps/api/tasks/outbound_warm.py`
- `apps/web/src/app/dashboard/outbound/warm/**`
- `tests/unit/test_warm_trigger.py`, `test_warm_never_targets_visitor.py`
- `tests/integration/test_warm_outbound_journey.py`
- `apps/web/e2e/outbound-warm.spec.ts` — **added 05-09-26 (M3)**; new file, claimed by no other phase
- ~~`apps/api/migrations/versions/<rev>_add_outbound_warm.py`~~ — **NOT CREATED.** Phase 6's own plan declares no migration is genuinely required. Actual migration-bearing phases: **1, 2, 4a** (4b only if its Step A0 finds `outbound_touchpoints.provider_message_id` cannot carry thread ids). **Confirmed 05-09-26 (M3).**

MODIFY
- `apps/api/main.py` — mount outbound-warm router (append, last)
- `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts` — append last
- `apps/web/src/app/dashboard/layout.tsx` — append nav entries last

EXPLICITLY NOT CLAIMED
- `apps/api/jobs/scheduler.py` — Phase 6 registers **no** scheduled job; `tasks/outbound_warm.py` exposes `scan_workspace(db, workspace_id)` invoked on demand by the router. Phase 4b is the sole scheduler owner.

READ-ONLY
- inbound visitor/company tables (trigger + context only, never written)
- `apps/api/services/roster_ranking.py` if present on the branch (consume, never edit)
