---
name: plan:outbound-prospecting-umbrella
description: "Outbound Prospecting — umbrella/orchestration plan for the 8-phase program (workspace, prospect store, providers, ICP search, outreach core, mailbox signals, billing SKU, warm outbound)"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: plan
  feature: outbound-prospecting
  phase: umbrella
---

# Outbound Prospecting — Umbrella Plan

**Date**: 05-09-26
**Status**: ⏳ PLANNED
**Complexity**: COMPLEX
**Program type:** PHASE PROGRAM (8 phases, sequential with two gated parallel joins)
**Feature folder:** `process/features/outbound-prospecting/`
**Task folder (everything flat inside):** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/`

---

## Overview

Beam today identifies people who **already visited** a customer's site. This program builds the other
half: acquiring people the customer has never met, through licensed third-party data, and reaching
them from the customer's own mailbox under human approval.

The chosen shape (INNOVATE, 02-09-26) is **"sibling, not extension"**: a thin owner-keyed
`Workspace` above `Site`, a per-workspace prospect store that never touches the cross-tenant
identity graph, and a new outbound send loop that *composes* existing low-level bricks (Gmail OAuth
client, suppression hashes, unsubscribe tokens, prompt fence, usage ledger) but never reuses the
site-keyed inbound house (`campaign_sender`, `EmailSender` transactional send, `Campaign`, `Draft`).
Every existing inbound path stays byte-identical.

Repo context: `process/context/all-context.md` (Business Guardrails, migration-head status, the
`.env`-points-to-prod hazard), `process/context/tests/all-tests.md` (lanes, Docker detection,
Playwright rules).

---

## Program SPEC

Locked requirements contract (20 acceptance criteria, 7 founder decisions, NFR checklist, data
requirements, open gates):

- `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting_SPEC_02-09-26.md`

Founder decisions inside the SPEC are **fixed** and are not re-openable by any phase.

---

## Decision Record

Full Decision Summary (11 decisions with chosen/rejected/rationale, the reconciled Workspace
proposal + backfill, hidden requirement G-7, risk predictions, STRIDE scan, edge cases):

- `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting_INNOVATE-DECISIONS_02-09-26.md`

| # | Topic | Chosen | Rejected |
|---|---|---|---|
| 1 | Workspace shape | Thin owner-keyed workspace; `sites.workspace_id` backfilled; `Site.user_id` + seats untouched; one new `verify_workspace_access` | Workspace as real tenant (rewrites ~15 files, breaks in-flight RBAC); workspace for outbound objects only |
| 2 | Prospect store | New `prospects` + `prospect_provenance` under Workspace; no phantom visitor ever minted | Phantom-visitor via `contact_importer`; hybrid mint-on-approval |
| 3 | Emailability gate | Separate `services/outbound/prospect_gate.py::is_sendable_prospect()`; `outbound:*` provider strings | 4th param on `is_emailable_identity`; new provider mapped to "person" |
| 4 | Provider layer | New `services/prospecting/` registry mirroring `services/ads/`; credits counter + `api_usage_logs.workspace_id`; fail-closed daily spend cap | Extending `identity_providers/*`; a full co-op-style ledger table |
| 5 | Apollo | New `outbound_provider_connections` OAuth table (clone of the mailbox-token pattern) | `user_api_keys` paste-box vault |
| 6 | Sending path | New `services/outbound/sender.py` → Gmail/M365 directly, no fallback, daily cap fail-closed, RFC 8058 | `EmailSender.send` (SendGrid — forbidden); `campaign_sender.send_campaign_emails` |
| 7 | Approval model | New outbound campaign/step/contact/touchpoint/audit tables with three-part approval hashes | Reusing `Campaign`/`CampaignTouchpoint` with nullable `site_id`; reusing `Draft` |
| 8 | Jurisdiction | Provider country → ISO-2 on the prospect; missing = excluded; `.de`/`.vn` TLD is a second refuse; constants in a settings-free pure module | TLD as primary signal; geoip |
| 9 | Provenance / TTL / tombstone | Provenance rows + `expires_at`; pure `render_source_line()`; tombstone via existing `SuppressionEntry(scope="erased")` | New tombstone table; visitor-keyed `enqueue_erasure` |
| 10 | Billing | Second Gumroad product; `PLAN_OUTBOUND_CREDITS`; workspace-scoped limits | Folding credits into Max; Stripe |
| 11 | Phase split | 8 phases (Phase 4 split 4a/4b); Phase 0 shrunk to verify-only for already-landed items | Merging Phase 0 into Phase 1 |

---

## Program Goal Charter

```
Outbound Prospecting — Program Goal Charter

North star:
- Give Beam customers a compliant way to reach people who have never visited their site —
  licensed data in, human-approved sequences out of the customer's own mailbox — without
  touching a single inbound guarantee.

Definition of done (an unattended agent must be able to do all of these):
1. Create a workspace (with or without any site), define an ICP, and get ranked candidates
   whose every row carries provider, retrieval date, confidence and expiry.
2. Verify an address, build a list with non-US rows excluded for a stated reason, approve the
   filter, the list and each step template, and send step 1 from a connected Gmail/M365 mailbox
   under the per-mailbox daily cap — with the source line, unsubscribe headers and postal
   address present.
3. Halt a contact on reply, hard bounce, unsubscribe, new suppression, or erasure; meter every
   paid provider action against the outbound credit meter only; prove no inbound counter moved.

What "verified" means (program level):
- Every phase gate runs FLAG-ON against real local Postgres/Redis. Flag-OFF-only evidence is
  vacuous (this repo has been burned twice: ip-org G8/G10 and the icp_fit silent no-op).
- Migration phases require a live up/down/up round-trip on a DISPOSABLE Postgres from an EMPTY DB.
- A validate-contract must exist for the phase; a phase without one cannot reach VERIFIED.
- High-risk phases (1, 2, 4a, 4b, 5) additionally require the manual evidence pack.
- ✅ VERIFIED requires explicit user confirmation.

Scope tiers → phase mapping:
- Tier 1 Foundation (tenancy + the data wall) → Phases 0, 1
- Tier 2 Acquisition (providers, metering, ICP search) → Phases 2, 3
- Tier 3 Outreach (approval, compliant sending, mailbox signals) → Phases 4a, 4b
- Tier 4 Commercial (SKU, limits, copy) → Phase 5
- Tier 5 Differentiator (warm outbound from inbound) → Phase 6
- This program retires Tiers 1-5.

Explicitly out of scope (deferred tier):
- EU/EEA recipients (needs LIA + Art 14 notice block — a later program).
- Any autonomy / auto-send path (engage-learning-agent Phase 3b owns the only autonomy surface).
- Moving seats or plan entitlement onto the Workspace (G-5 forward-compat note only).
- Reintroducing any LinkedIn-scraping provider.

Hard safety constraints (non-negotiable, per phase):
- See ## Hard Safety Constraints below — that list is the charter's safety clause.
- Commit each phase's execution changes before starting the next. Keep process/plan/context
  commits separate from execution commits.
```

---

## Stable Program Goal

```
SESSION GOAL: outbound-prospecting — Outbound Prospecting (8 phases)
Ref: process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting-umbrella_PLAN_05-09-26.md

TARGET: complete all 8 phases until every phase exit gate is green, every phase has a
validate-contract, and all 20 SPEC acceptance criteria are proven or recorded as named
known-gaps. Test tiers: automated (iterate to green) / hybrid (fix if in blast radius) /
agent-probe (record judgment).

AUTONOMY: before ANY subagent spawn read (1) umbrella ## Current Execution State for loop step
+ contract status, (2) the phase plan ## Phase Loop Progress — first unchecked box is the next
subagent. Report via phase reports, not questions.

PER-PHASE LOOP (7-step inner loop, never skip, never reorder; SKIPS SPEC):
1 RESEARCH -> 2 INNOVATE -> 3 PLAN-SUPPLEMENT -> 4 PVL -> 5 EXECUTE -> 6 EVL -> 7 UPDATE-PROCESS
- PVL is NEVER skipped; a placeholder contract = blocked.
- Every subagent FIRST ACTION: vc-context-discovery AND vc-plan-discovery.
- Every phase-END: invoke vc-agent-strategy-compare for the next step.

HARD STOPS (pause for the user):
- Any irreversible/outward-facing action not in the validate-contract (push, deploy, prod DDL,
  real mail to a real recipient, live billed provider call).
- G-2 counsel opinion forbidding the outbound model.
- Two consecutive phases BLOCKED with no backlog path.

SAFETY (never override):
- Never widen is_emailable_identity or edit its tests/tripwire.
- Outbound never imports email_sender / campaign_sender / engage_*; never SendGrid for cold mail.
- All outbound tables key on workspace_id; none on site_id. Prospects never enter
  beam_identity_graph or the co-op.
- US-only; DE/VN hard-blocked with no override; EU off.
- DATABASE_URL pinned to localhost for EVERY gate command (bare alembic hits Supabase PROD).
- Flag-ON evidence required; every new behavior behind a default-OFF flag.
- Phase 1 edits none of the five team-seats files.

TEST GATES (every phase exit). Use `python3.11 -m pytest` — the `.venv/bin/pytest` shebang is broken.
  .venv/bin/python3.11 -m pytest tests/unit/test_outbound_identity_gate.py tests/unit/test_agent_origin_exclusion.py tests/unit/test_prompt_safety.py -q
  .venv/bin/python3.11 -m pytest tests/unit -m unit -q   (marker fix lands in Phase 0; until then the explicit-path line above is the gate — `-m unit` deselects the marker-less guard tests)
  DATABASE_URL=<localhost DSN> .venv/bin/python3.11 -m pytest tests/ -m integration -q
  node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs <phase plan>
  node .claude/skills/vc-generate-phase-program/scripts/validate-phase-stub.mjs <phase plan>
  node .claude/skills/vc-generate-phase-program/scripts/validate-umbrella-artifact.mjs <umbrella>

VALIDATE CONTRACT: per-phase, written by vc-validate-agent into each phase plan before EXECUTE.

START: Phase 0 (Prerequisites), loop step 1 RESEARCH. Spawn vc-research-agent for
phase-00-prerequisites_PLAN_05-09-26.md.
```

---

## Phase Ordering

Order: **0 → 1 → 2 → {3 ∥ 4a} → {4b ∥ 5} → 6**

| Phase | Plan file | Scope summary | Entry gate / depends on |
|---|---|---|---|
| 0 — Prerequisites | `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-00-prerequisites_PLAN_05-09-26.md` | Mock parity on the send path + Hunter; `-m unit` marker fix; verify-only Apollo + tripwire; send G-1/G-2 | none |
| 1 — Workspace + prospect store + gate | `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-01-workspace-prospect-store_PLAN_05-09-26.md` | Workspace + invisible backfill, prospect store, `verify_workspace_access`, outbound sendability gate | Phase 0 (incl. team-seats coexistence condition) |
| 2 — Providers + metering | `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-02-providers-metering_PLAN_05-09-26.md` | `services/prospecting/` registry, Apollo OAuth, verification gate, provenance, credits + fail-closed spend cap | Phase 1; G-1 gates PDL, G-4 gates live Apollo |
| 3 — ICP + search UI | `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-03-icp-search-ui_PLAN_05-09-26.md` | ICP definition, search UI, provenance-first cards, ranking, jurisdiction at list build | Phase 2 · parallel-safe with 4a |
| 4a — Outreach core | `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-04a-outreach-core_PLAN_05-09-26.md` | Campaign graph, three-part approval, template planner + token whitelist, compliance package, Gmail sender with caps, manual halts | Phase 2 · parallel-safe with 3 |
| 4b — Mailbox providers + signals | `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-04b-mailbox-signals_PLAN_05-09-26.md` | M365, outbound read-scope consent + thread polling (reply/bounce halts), complaint auto-pause, DNS pre-check | Phase 4a; **G-7** for the live leg · parallel-safe with 5 |
| 5 — Billing + SKU + copy | `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-05-billing-sku-copy_PLAN_05-09-26.md` | Second Gumroad product, workspace-scoped limits, usage history, sub-processor list, copy pass | Phases 3 + 4a; **G-6** prices, **G-2** public launch · parallel-safe with 4b |
| 6 — Warm outbound | `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-06-warm-outbound_PLAN_05-09-26.md` | Qualifying visit → ≤3 verified ICP people at the company → draft referencing the page, identical gates | Phases 4b + 5; both SKUs; ranker-availability check |

### Join conditions

- Phase 1 MUST NOT start until Phase 0's exit gate passes, **including** the team-seats coexistence condition.
- Phase 2 MUST NOT start until Phase 1's exit gate passes.
- Phases 3 and 4a may run in parallel once Phase 2 passes; their blast radii are disjoint per the registry (`api-types.ts` / `api.ts` are append-only with Phase 3 first).
- Phases 4b and 5 may run in parallel once their own entry gates pass.
- Phase 6 requires both 4b and 5.

### Operator gates mapped to phases

| Gate | Item | Gates |
|---|---|---|
| G-1 | PDL written confirmation that the SSA still licenses displaying PDL data to customers (§2.2) | Phase 2 — Beam-owned PDL search. Unanswered ⇒ search runs on Hunter Discover + BYOK Apollo; phase proceeds. |
| G-2 | Counsel opinion on California data-broker registration (inbound graph + outbound resale) | Phase 5 — public launch of the Outbound SKU. Code may complete dark. |
| G-3 | California SB 690 status (private CIPA pen-register claims) | Phase 5 — the inbound-risk narrative in marketing copy only. No code. |
| G-4 | Apollo OAuth partner-app approval | Phase 2 — live Apollo BYOK. Scaffolding + mock proceed; AC-5 live leg is Agent-Probe until granted. |
| G-5 | Workspace-vs-team-seats long-term boundary | Phase 1 — forward-compatibility note only; nothing at launch. |
| G-6 | Outbound credit pricing per paid action + plan tier limits | Phase 5 — real prices. Phases 1-4 use operator placeholders. |
| G-7 | Google restricted-scope verification for the outbound mailbox consent | Phase 4b — the LIVE automatic reply/bounce halt leg. Until granted, manual halt + verified-only (Phase 4a) is the shipped behavior. Backlog stub: `backlog/g7-google-restricted-scope_NOTE_05-09-26.md`. |

Operator gates are the only items outside agent scope. Two further **founder double opt-in** probes
are not gates but are equally outside agent scope, and each has a backlog stub recording the exact
repeatable scenario: a real Gmail/M365 send plus a live Apollo/PDL call
(`backlog/outbound-live-send-probe_NOTE_05-09-26.md`) and a real Gumroad second-product transaction
(`backlog/billing-e2e-and-price-drift-guard_NOTE_05-09-26.md`).

---

## Hard Safety Constraints

Verbatim from the SPEC guardrails and the INNOVATE "Key constraints accepted". No phase may relax any of these.

- `is_emailable_identity` signature, semantics, tests and both tripwires are **frozen**. Never widened. Prospects use their own gate and `outbound:*` provider strings.
- No outbound code imports `email_sender`, `campaign_sender`, or any `engage_*` module, and none reads `settings.apollo_api_key`. Each ban is enforced by an AST/import tripwire, not by convention.
- **Never SendGrid (or any Beam transactional service) for cold outbound mail.** `EmailSender.send` raises on `purpose="outbound"`.
- All outbound tables key on `workspace_id`; **none** carries `site_id`. `Site.user_id` and `team_members` are read-only to this program.
- Prospects are never written to `beam_identity_graph`, the identity co-op, or any other shared store; a full prospect journey must leave shared-store row counts unchanged.
- US recipients only. Germany and Vietnam are hard-blocked with **no override flag, setting or role**. EU/EEA is off, shown as unavailable rather than a toggle.
- `DATABASE_URL` is pinned to `localhost` (or a disposable container DSN) for **every** gate command. Bare alembic from the repo root applies to Supabase PROD.
- Flag-ON evidence against real infrastructure is required; flag-OFF-only evidence is vacuous. Every new behavior sits behind a default-OFF flag and flag-off leaves zero surface.
- Automatic reply/bounce hard stops require the G-7 read-scope consent; the **inbound** Connect-Gmail consent is never widened.
- Phase 1 edits **none** of the five uncommitted team-seats files.
- Never auto-send: three approvals precede every message; no second autonomy path is added.
- Never log prospect email addresses or message bodies; ids, keys and hashes only.

---

## Risks

Carried from the INNOVATE risk predictions (verdict CAUTION).

| # | Risk | Likelihood / impact | Mitigation |
|---|---|---|---|
| 1 | Google restricted-scope (G-7) verification timeline slips | Medium / Medium | 4a is complete and usable without it (manual halt + verified-only); 4b's live leg is Agent-Probe until granted; poll metadata only, per campaign, with backoff. |
| 2 | The uncommitted team-seats/RBAC feature lands mid-Phase-1 | Medium / Medium | Phase 1 touches none of its five files; the Phase 0 exit gate forces the coexistence decision before Phase 1 starts; `verify_workspace_access` reuses `get_membership_role` without editing it. |
| 3 | Provider country fields are sparse ⇒ heavy exclusions ⇒ weak lists | Medium / Low | Fail-closed by design with visible per-row reasons; measured in Phase 3 and reported before Phase 5 pricing. |
| 4 | `-m unit` marker blindness still hides guard tests | Medium / High | Phase 0 fixes it and records the before/after selected-test count; every later phase's guard evidence depends on this. |
| 5 | `roster_ranking.py` is absent on `main` | High / Low | Phase 6's entry gate checks importability; if absent, Phase 6 ships its own small deterministic ranker. |
| 6 | Phase 1 ships before Phase 3's `workspaces.icp_definition` request is applied, leaving Phase 3 with no owned column | Low / Medium | Arbitrated 05-09-26 (C4/A4): the column is in Phase 1's migration claim and checklist, marked time-sensitive. If Phase 1 EXECUTE somehow lands without it, Phase 3 falls back to a request-scoped ICP and files `outbound-saved-icp-surface_NOTE_{date}.md`. |
| 7 | `TOKEN_ENCRYPTION_KEY` unset in an environment ⇒ `encrypt_token` silently stores plaintext third-party credentials | Low / High | Phases 2 and 4b both refuse to persist a connection when no key is configured (fail-closed), deliberately unlike the inbound mailbox path's passthrough. Gate: a unit test asserting refusal, in both phases. |
| 8 | Per-mailbox daily cap set too high for a warm mailbox ⇒ deliverability damage on first campaign | Medium / High | Left open for PVL (B1): SPEC band 30–50 vs research 100–150 practical vs the 2,000 Google ceiling. PVL pins one number; EXECUTE may not choose it. |

---

## Per-Phase Loop

Each phase runs the canonical 7-step inner loop `R → I → P → PVL → E → EVL → UP`. It **SKIPS SPEC** —
SPEC ran once, in the outer program loop, and the umbrella SPEC governs every phase.

1. **RESEARCH** — read prior phase reports (immediately prior in full; earlier phases' Forward Preview only), load context, check plan drift.
2. **INNOVATE** — decide the approach; write the Decision Summary.
3. **PLAN-SUPPLEMENT** — update the existing phase plan with research/innovate findings, or mark "n/a — research clean".
4. **PVL** — full V1–V7; write the validate-contract in the full example-validate-output format. Never skipped.
5. **EXECUTE** — implement per plan + contract; per-section test gates green before moving on.
6. **EVL** — independent gate re-run by a spawned vc-tester; follow-up stubs registered; EVL HANDOFF SUMMARY written.
7. **UPDATE PROCESS** — write the phase report, rewrite `## Current Execution State` here, commit.

---

## Implementation Checklist (program level)

- [ ] Phase 0 — Prerequisites: mock parity, marker fix, verify-only items, G-1/G-2 sent
- [ ] Phase 1 — Workspace + prospect store + outbound gate (high-risk: schema + auth)
- [ ] Phase 2 — Providers + metering (high-risk: secrets/OAuth)
- [ ] Phase 3 — ICP + search UI
- [ ] Phase 4a — Outreach core (high-risk: public API + trust boundary)
- [ ] Phase 4b — Mailbox providers + signals (high-risk: secrets + trust boundary)
- [ ] Phase 5 — Billing + SKU + copy (high-risk: billing)
- [ ] Phase 6 — Warm outbound from inbound

---

## Acceptance Criteria (program level)

The program is complete when all 20 SPEC acceptance criteria (AC-1 … AC-20) are either proven by a
named gate or recorded as an explicitly justified known-gap with a backlog stub, and:

- every phase has a validate-contract and a phase report;
- every migration has a live up/down/up round-trip on a disposable Postgres;
- the full unit and integration lanes show no regression versus the Phase 0 baseline;
- the high-risk evidence pack exists for Phases 1, 2, 4a, 4b and 5;
- ✅ VERIFIED is set only after explicit user confirmation per phase.

---

## Phase Completion Rules

- 🔨 CODE DONE = code written, gates unrun. Never call this VERIFIED.
- 🧪 TESTING = gates running or partially green, or blocked on an operator gate.
- ✅ VERIFIED = all in-blast-radius tiers green flag-ON, validate-contract recorded, regression evidence present, **and the user confirmed**.
- 🚧 BLOCKED = an entry gate or a hard safety constraint cannot be satisfied; write the backlog note and advance to the next unblocked phase.

---

## Program Status Table

| Phase | Status |
|---|---|
| 0 — Prerequisites | ⏳ PLANNED |
| 1 — Workspace + prospect store + gate | ⏳ PLANNED |
| 2 — Providers + metering | ⏳ PLANNED |
| 3 — ICP + search UI | ⏳ PLANNED |
| 4a — Outreach core | ⏳ PLANNED |
| 4b — Mailbox providers + signals | ⏳ PLANNED |
| 5 — Billing + SKU + copy | ⏳ PLANNED |
| 6 — Warm outbound | ⏳ PLANNED |

Status values: ⏳ PLANNED | 🔨 CODE DONE | 🧪 TESTING | ✅ VERIFIED | 🚧 BLOCKED

---

## Durable Report Destinations

All flat inside `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/`:

| Phase | Report file |
|---|---|
| 0 | `phase-00-prerequisites_REPORT_05-09-26.md` |
| 1 | `phase-01-workspace-prospect-store_REPORT_05-09-26.md` |
| 2 | `phase-02-providers-metering_REPORT_05-09-26.md` |
| 3 | `phase-03-icp-search-ui_REPORT_05-09-26.md` |
| 4a | `phase-04a-outreach-core_REPORT_05-09-26.md` |
| 4b | `phase-04b-mailbox-signals_REPORT_05-09-26.md` |
| 5 | `phase-05-billing-sku-copy_REPORT_05-09-26.md` |
| 6 | `phase-06-warm-outbound_REPORT_05-09-26.md` |

---

## Global Constraints

- Blast-radius claims are governed by `phase-blast-radius-registry.md` (same folder). A phase may not edit a file another phase owns; surface the conflict instead.
- One migration per phase, chained onto the head observed **live** at that phase's EXECUTE time.
- Related in-flight work is a dependency, not a duplicate: `campaigns-outreach/active/engage-learning-agent_17-08-26/` (owns `DraftStatus` + the only autonomy path), `campaigns-outreach/active/icp-fit-semantic_18-08-26/` (consumed behind its flag), `visitors-identity/active/proxycurl-removal_22-08-26/` (no LinkedIn scraping may return), the uncommitted team-seats/RBAC work, and `process/general-plans/active/e2e-full-sweep_02-09-26/` (test-lane baselines).
- Commit each phase's execution changes before the next phase; keep process/plan commits separate from execution commits.

---

## Touchpoints

Program-level (per-phase detail in `phase-blast-radius-registry.md`):

- New: `apps/api/services/outbound/**`, `apps/api/services/prospecting/**`, `apps/api/models/{workspace,prospect,outbound_provider_connection,outbound_campaign}.py`, `apps/api/routers/outbound_*.py`, `apps/api/agents/outbound_planner.py`, `apps/api/services/email_providers/microsoft.py`, `apps/web/src/app/dashboard/outbound/**`
- Narrow modify: `apps/api/models/site.py`, `apps/api/models/api_usage_log.py`, `apps/api/models/email_sender_account.py`, `apps/api/services/{email_sender,suppression,billing}.py`, `apps/api/routers/{unsubscribe,webhooks}.py`, `apps/api/config.py`, `apps/api/main.py`, `apps/web/src/lib/{api-types.ts,api.ts,plans.ts}`, `apps/web/src/app/pricing/page.tsx`
- Frozen: `identity_classification.py`, the five team-seats files, `campaign_sender.py`, all `engage_*`, `models/draft.py`

---

## Public Contracts

- **New:** workspace, outbound provider/OAuth, outbound search, outbound campaign + approval, outbound mailbox, outbound usage, and warm-outbound endpoints — all flag-gated, workspace-scoped, 404 (never 403) on a foreign workspace id.
- **Changed (additive, backward-compatible):** `EmailSender.send` optional `purpose` kwarg; `email_senders` three nullable columns; `sites.workspace_id` nullable; `api_usage_logs.workspace_id` nullable; POST on `/unsubscribe`; a second Gumroad product branch.
- **Unchanged (asserted by tests):** `is_emailable_identity`; `verify_site_access`; `Site.user_id`; every inbound endpoint, counter and budget; the inbound Connect-Gmail consent scope; GET `/unsubscribe`.

---

## Blast Radius

Eight phases, roughly 45 new files and 15 narrow modifications across `apps/api`, `apps/web` and
`tests/`. Risk classes present: schema/migration (Phases 1, 2, 4a), auth/tenancy (Phase 1),
secrets/OAuth (Phases 2, 4b), public API + trust boundary (Phases 4a, 4b, 6), billing (Phase 5).
Per-file ownership: `phase-blast-radius-registry.md`.

---

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| `.venv/bin/python -m pytest tests/unit -m unit -q` — guard freeze, gate purity, import tripwires, token whitelist | automated | AC-8, AC-15, AC-12 |
| `DATABASE_URL=<localhost> .venv/bin/python -m pytest tests/ -m integration -q` — workspace tenancy 404 sweep, approval gates, send-time suppression, credit isolation, flag-ON journey | automated | AC-1, AC-2, AC-3, AC-9, AC-13, AC-17, AC-18, AC-19 |
| Live alembic up/down/up on a disposable Postgres from an EMPTY DB | hybrid (needs a disposable container) | AC-2 |
| `cd apps/web && npm run test:e2e` — outbound search + campaign journeys | hybrid (the repo-wide gap is **Playwright DB fixture seeding**, not authentication — `apps/web/e2e/auth.setup.ts` already provides an authed session; see the arbitration log) | AC-1, AC-4, AC-11 |
| Live mailbox send + thread-metadata read from a real Gmail/M365 account | agent-probe (needs-live-provider, founder double opt-in) | AC-12, AC-14 |
| Live Apollo OAuth partner handshake | agent-probe (gated on G-4) | AC-5 |
| `node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs <plan>` and the two phase-program validators | automated | program artifact integrity (not a SPEC AC) |

Per-phase Verification Evidence rows are filled in by each phase's planner and then locked by that
phase's validate-contract.

---

## Test Infra Improvement Notes

(none identified yet — Phase 0 is expected to produce the first entries: the `-m unit` marker
blindness root cause, and mock-parity fixtures for the send path)

---

## Current Execution State

Last updated: 05-09-26
Program stage: **outer PLAN complete 05-09-26** — umbrella + registry + 8 fleshed-out phase plans
written, cross-plan conflicts arbitrated (see `## Pre-PVL Conflict Resolution`). **Outer PVL
pending** — no phase has a validate-contract yet.
Current phase: **Phase 0 of 8** — Prerequisites
Phase 0 name: Prerequisites
Phase 0 status: ⏳ PLANNED
Phase 0 EVL: not run
Phase 0 report: not written
Current loop step: **1a-research** (RESEARCH pending)
Validate-contract status: **not written** (no phase has one yet)
Next phase: Phase 1 — Workspace + prospect store + gate

Orchestrator rule: read "Current loop step" and "Validate-contract status" before spawning any
subagent. Never spawn execute-agent while the loop step is RESEARCH, INNOVATE, PLAN-SUPPLEMENT or
PVL. This section is rewritten (overwritten, not appended) by update-process-agent after each phase.

---

## Pre-PVL Conflict Resolution

Resolved 05-09-26 by the outer-PLAN consistency review (M3), the single writer for this pass.
Input: the eight `## Potential Blast Radius Conflicts` sections plus the shared-file arbitration
table in `phase-blast-radius-registry.md`. **All `Action: update Phase [N] blast-radius claim`
entries below have been applied to the registry** — verified by re-reading it after the edits.

| # | Shared file / claim | Phases involved | Classification | Resolution |
|---|---|---|---|---|
| C1 | `apps/api/models/api_usage.py` (registry said `api_usage_log.py`) | 1 (owner), 0 + 2 flagged | `parallel-safe` | Path typo, not an ownership conflict. Registry Phase 1 corrected to the real path + class. |
| C2 | `tests/unit/test_outbound_identity_gate.py` | 1 (owner) | `parallel-safe` | File exists on disk. Registry moved CREATE → MODIFY, append-only, existing assertions never edited. |
| C3 | `apps/api/routers/sites.py` | 1 only; unclaimed | `parallel-safe` | Assigned to Phase 1 (narrow `get_or_create_default_workspace` call inside `create_site`). No other phase touches it. |
| C4 | `workspaces.icp_definition JSONB NULL` | 3 requests → 1 owns | **`reassign` to Phase 1** | SUPPLEMENT REQUEST granted. Phase 3 has no migration; Phase 1's existing migration absorbs one nullable column. **Time-sensitive — must land before Phase 1 EXECUTE.** Phase 3's Fallback B is retained as contingency only. |
| C5 | `apps/api/services/usage_logger.py` | 2 needs; unclaimed | **`reassign` to Phase 2** | Additive `workspace_id` kwarg on `log_api_call`. Phase 1 owns the column; Phase 2 owns the writer, because Phase 2 is the first phase with anything to write. |
| C6 | `apps/api/services/api_pricing.py` | 2 needs; unclaimed | **`reassign` to Phase 2** | Additive namespaced `prospecting:*` keys only; no existing key changes value. |
| C7 | `apps/api/routers/billing.py` (registry said `routers/webhooks.py`) | 5 (owner) | `parallel-safe` | Registry-accuracy defect. The Gumroad Ping handler is `gumroad_webhook` at `billing.py:545`; `webhooks.py` holds only SendGrid + Leadpipe. Registry Phase 5 claim retargeted; `webhooks.py` claim dropped. Phase 5's BLOCKED-justifying condition removed. |
| C8 | `apps/web/src/app/dashboard/layout.tsx` | 3, 4a, 4b, 5, 6; unclaimed | `parallel-safe` (append-only) | Added to the arbitration table with the `api-types.ts` rule: append-only, Phase 3 first appender, then 4a → 4b → 5 → 6. Phase 3's direct-URL-only fallback is no longer needed. |
| C9 | `apps/api/jobs/scheduler.py` | 4b needs; 6 declined | **`reassign` to Phase 4b** | Phase 4b Step C1 registers the thread-polling job (gated at registration AND runtime). Phase 6 deliberately registers nothing (on-demand `scan_workspace`). One owner, no collision. |
| C10 | `apps/api/services/identity_providers/hunter.py` | 0 (owner) | `parallel-safe` | Mock branch already exists at `hunter.py:42`. Registry moved MODIFY → VERIFY-ONLY, matching Phase 0's own plan. |
| C11 | `apps/api/services/outbound/sender.py` | 4a creates, 4b appends one dispatch key | `parallel-safe` | Already arbitrated at kickoff and confirmed: 4a lands `_PROVIDER_SENDERS` + the raising default; 4b adds the `"microsoft"` key only. 4b is downstream of 4a, so there is no temporal overlap. |
| C12 | `apps/api/services/outbound/ranking.py` | 3 owns; 6 imports | `parallel-safe` | Phase 6 imports read-only and keeps its page/geo affinity helpers private to `company_people.py`. No edit to Phase 3's module. |
| C13 | `apps/api/config.py` | 1 (flag line), 2 (block owner), 3/4a/4b append inside | `parallel-safe` | Unchanged from kickoff; every appender adds inside Phase 2's block and never restructures it. |

No conflict required the BLOCKED re-scope sub-procedure. No phase plan was re-scoped; every
resolution was mechanical.

---

## Pre-PVL Arbitration Log (05-09-26)

Every conflict the eight parallel phase planners raised, and what was decided. Registry and plan
files were made to agree; nothing below is left for a phase to rediscover at RESEARCH.

### Registry corrections (facts checked against the source tree, not inferred)

| # | Raised by | Finding | Decision |
|---|---|---|---|
| A1 | Phases 0, 1, 2 (three independent flags) | Registry Phase 1 named `apps/api/models/api_usage_log.py`; the file is `apps/api/models/api_usage.py`, class `ApiUsageLog`, `__tablename__ = "api_usage_logs"`. | Registry corrected. Phase 1's plan already used the right path. |
| A2 | Phase 1 | `tests/unit/test_outbound_identity_gate.py` already exists (6,249 bytes, marker-less — which is why Phase 0's marker fix matters). Registry listed it under CREATE. | Registry moved to MODIFY, **append-only**; existing assertions are never edited (AC-8 forbids editing the shipped gate test to pass). |
| A3 | Phase 1 | `apps/api/routers/sites.py` is needed for `get_or_create_default_workspace` on the create path, and is claimed by no phase. | Added to Phase 1. Scope fenced: that one call inside `create_site`, nothing else in the router. |
| A4 | Phase 3 | ICP persistence needs a column, but Phase 3 ships no migration and does not own `models/workspace.py`. | **SUPPLEMENT REQUEST granted.** `workspaces.icp_definition JSONB NULL` added to Phase 1's migration + model claim and to Phase 1's checklist, marked time-sensitive (before Phase 1 EXECUTE). Phase 3's Fallback B (request-scoped ICP) is kept in the plan as contingency but is no longer the expected path. |
| A5 | Phase 2 | `log_api_call` has no `workspace_id` parameter, so Phase 1's new column would have no writer and Phase 2 Step E3 was unimplementable. | `apps/api/services/usage_logger.py` assigned to Phase 2 as an additive-kwarg-only modify. Phase 2 Step E3 amended to say so. |
| A6 | Phase 2 | `_DEFAULT_PRICES` has no `millionverifier` key, and `"hunter": 0.0` / `"pdl": 0.28` are the INBOUND prices — every prospecting call would log `cost_usd=0.0` and the spend cap would have no cost basis. | `apps/api/services/api_pricing.py` assigned to Phase 2, additive namespaced keys only (`prospecting:hunter-find`, `prospecting:millionverifier`, `prospecting:pdl-search`, `prospecting:apollo-oauth`). |
| A7 | Phase 5 | Registry gave Phase 5 the Gumroad branch in `apps/api/routers/webhooks.py`; that file holds only SendGrid + Leadpipe. The handler is `gumroad_webhook` at `apps/api/routers/billing.py:545`. Phase 5 declared this a BLOCKED-justifying condition. | Registry retargeted to `apps/api/routers/billing.py`; the `webhooks.py` claim is dropped and that file is out of the program's blast radius. **Phase 5's BLOCKED condition is removed** — Step A is now executable against the file the registry names. |
| A8 | Phase 3 | `apps/web/src/app/dashboard/layout.tsx` is unclaimed, yet five phases add screens under `/dashboard/outbound`. | Added to the shared-file arbitration table, append-only in phase order, Phase 3 first appender. Phase 3's direct-URL-only fallback is retired. |
| A9 | Phase 6 | `apps/api/jobs/scheduler.py` is unclaimed and both 4b and 6 might want it. | Checked: **Phase 4b Step C1 does register a job** ("gated at BOTH registration and runtime on the 4b flag"). Assigned to **Phase 4b, sole owner**. Phase 6's unilateral decision to ship no scheduler registration stands and is recorded in the registry as EXPLICITLY NOT CLAIMED. |
| A10 | Phase 0 | `hunter.py` already has its `mock_external_apis` branch (`hunter.py:42`). | Registry moved from MODIFY to VERIFY-ONLY, matching Phase 0's own plan. |
| A11 | Phase 3 | `services/outbound/icp_inference.py` is an addition beyond the registry's enumerated list, inside Phase 3's exclusive namespace. | Recorded in the registry as a Phase 3 claim. Same for Phase 6's `apps/web/e2e/outbound-warm.spec.ts`. |

### Items deliberately left open for PVL

| # | Item | Why it is not decided here |
|---|---|---|
| B1 | **Phase 4a per-mailbox daily cap value.** SPEC band is 30–50/day; research leg D reports 100–150 as the practical warm-mailbox norm and 2,000 as the Google Workspace hard ceiling. | Three defensible numbers with different risk profiles. This is a product/deliverability decision, not a consistency one. **PVL must pin a single number** and record the rationale; EXECUTE must not choose it. |
| B2 | **Phase 4b Step A0 — "no migration expected".** | Contingent on `outbound_touchpoints.provider_message_id` (a Phase 4a column) actually carrying thread ids, not just message ids. If it cannot, 4b needs its own migration and the registry's conditional claim activates. Confirm at 4b RESEARCH against shipped 4a code. |
| B3 | **Phase 3 `total_matching` / count-only provider call.** | Phase 3's own G1 depends on a Phase 2 API surface that does not exist yet. Confirm at Phase 3 RESEARCH; the plan already carries the drop-G1 fallback. |

### Cross-cutting facts corrected in more than one plan

| # | Item | Correction |
|---|---|---|
| D1 | **`encryption.encrypt_token` is a no-op when `TOKEN_ENCRYPTION_KEY` is unset** — it returns the plaintext (verified: `encryption.py:41-46`). | Phase 2 already caught this and fails closed. **Phase 4b must fail closed identically** for its refresh tokens; a line was added to its plan. Neither phase may rely on the mailbox path's silent passthrough. |
| D2 | **"Clerk auth-harness gap" is a misnomer.** `apps/web/e2e/auth.setup.ts` exists and provides an authed session (legacy JWT login as `demo@getbeam.fyi`, token into localStorage). | The real repo-wide gap is **Playwright DB fixture seeding**. Phases 3 and 6 had already spotted this; Phases 1, 4a, 4b, 5 and the umbrella were re-worded, and all five now point at one shared stub, `playwright-db-fixture-seeding_NOTE_05-09-26.md`, instead of four per-phase auth-harness notes. |
| D3 | **`research-b-explee-competitors_REF_02-09-26.md` §8 row 1 named the wrong module** for URL fetching. | Phase 3 corrected it to `apps/api/services/site_content.py` (exists on disk). Recorded in the registry's Phase 3 READ-ONLY list so no later phase re-derives the wrong module from the research leg. |
| D4 | **`models/team_member.py:4` and `services/team.py:4` docstrings assert "There is deliberately NO workspace entity."** Those sentences go stale the moment Phase 1 lands. | Both files belong to uncommitted work owned by another session — **not edited**. Backlog stub `team-seats-docstring-drift_NOTE_05-09-26.md` records the amendment, to be applied after that feature commits. |
| D5 | **Migration-bearing phases are 1, 2 and 4a.** Phase 6 declares none; Phase 3 and Phase 5 ship none by registry rule; Phase 4b expects none (see B2). | Registry Phase 6 updated to strike its conditional migration. The umbrella's Blast Radius already said "Phases 1, 2, 4a" and is unchanged. |
| D6 | **`validate-plan-artifact.mjs` has a legacy-shape regex defect** (harness, not this program). | Backlog stub `plan-validator-legacy-regex_NOTE_05-09-26.md`, marked "fix in progress 05-09-26" — another agent is applying a regex fix concurrently. Does not gate this program: all nine artifacts validate at 0 failures. |

---

## Resume and Execution Handoff

1. Selected plan file path: `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting-umbrella_PLAN_05-09-26.md`
2. Last completed step: **outer PLAN complete (05-09-26)** — umbrella + registry + 8 fleshed-out phase plans, followed by the consistency review that arbitrated all cross-plan conflicts into `## Pre-PVL Conflict Resolution` and `## Pre-PVL Arbitration Log (05-09-26)`, and created the six backlog stubs in `process/features/outbound-prospecting/backlog/`
3. Validate-contract status: pending for every phase (vc-validate-agent writes per phase)
4. Supporting context loaded: SPEC, INNOVATE decisions, four research legs, `process/context/all-context.md`, `process/context/tests/all-tests.md`
5. Next step for a fresh agent: **outer PVL** — one vc-validate-agent per phase plan. Read `## Pre-PVL Conflict Resolution` first; the three items under "Items deliberately left open for PVL" (the Phase 4a daily-cap number, Phase 4b's no-migration assumption, Phase 3's count-only call) are PVL's to settle. Do **not** enter EXECUTE for any phase before its validate-contract exists.

---

## Next Step

Phase planners fill the stubs → consistency review → **ENTER VALIDATE MODE** (outer PVL, one
validate-agent per phase plan). `ENTER EXECUTE MODE` is legal only per-phase, after that phase's
validate-contract is written.

---

## Validate Contract

(placeholder — vc-validate-agent writes this section before EXECUTE)
