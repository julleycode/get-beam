---
name: plan:definitions-registry-metrics-layer-umbrella
description: "Beam Definitions Registry + Metrics Layer — umbrella/orchestration plan for the 3-phase program (registry → metrics layer → daily gate counts successes behind a flag)"
date: 12-10-26
metadata:
  node_type: memory
  type: plan
  feature: none
  phase: umbrella
---

# Beam Definitions Registry + Metrics Layer — Umbrella Plan

**Date:** 12-10-26
**Complexity:** COMPLEX
**Status:** Phase 1 🔨 CODE DONE 24-12-26 (retired-vocabulary edits held); Phase 2 🧪 TESTING 24-12-26 (founder check open); Phase 3 ⏳ PLANNED

- Program type: PHASE PROGRAM (3 phases, strictly sequential, not parallel-safe)
- Scope: cross-cutting — no feature folder; lives in `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/`
- SPEC (locked 10-10-26): `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/definitions-registry-metrics-layer_SPEC_10-10-26.md`
- Blast-radius registry: `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-blast-radius-registry.md`

**TL;DR:** Three phases. Phase 1 gives thresholds and vocabulary one home (no behaviour change). Phase 2 gives each headline number one calculation, proven by a value snapshot taken before any refactor (no value change). Phase 3 makes the daily budget meter and gate count the same thing — successes — behind a default-OFF flag; it is high-risk and **may not execute until the founder explicitly confirms seven decisions that are only provisional today** (D1, D2, D3, D5, D6, D7, D8 — none confirmed as of 13-10-26).

---

## Overview

Beam's vocabulary and headline numbers are defined in several places that disagree: the assistant and the dashboard state a resolution rule that is false (40 instead of 20), the daily budget meter and the gate that enforces it count different things, and three numbers are each computed two or three times. This program writes each meaning down once and makes every surface read it.

| Phase | Delivers | Behaviour change? | Risk |
|---|---|---|---|
| 1 — Definitions Registry | `apps/api/definitions/` package, frontend mirror, copy fixes, drift guards | No (one broken filter option fixed) | Low |
| 2 — Metrics Layer | `services/metrics.py`, one batched Overview query, shared "identified" predicate, family labels | No value changes | Medium — billing/credits **by effect** (it rewrites the calculation the daily meter reads). Reduced evidence pack before ✅ VERIFIED, not before EXECUTE |
| 3 — Daily Gate Counts Successes | `daily_budget_state`, default-OFF flag, per-site daily lookup rail, changelog entry | Yes, only when an operator turns the flag ON | HIGH — billing/credits |

---

## Program Goal Charter

```
Beam Definitions Registry + Metrics Layer — Program Goal Charter

North star:
- Every threshold, named visitor state and headline number in Beam is defined once and read
  everywhere, so a disagreement is a failed test, not something a user discovers.

Definition of done (an unattended agent must be able to do all of these):
1. Change an intent threshold in one file and have backend, dashboard and assistant follow, with a
   test failing if the dashboard copy is not updated.
2. Add a new screen or digest and get "identified", "identified today", conversions and pending
   drafts from a shared function instead of writing a new query.
3. Answer "may this site identify another visitor today?" from one function used by the meter,
   the resolver gate and the skip reason.
4. Prove, from a recorded fixture, that no headline number moved because of this work.

What "verified" means (program level):
- Every gate in the phase's validate-contract is green in an independent vc-tester run, the full
  unit and integration lanes are at or above the baseline re-measured at Phase 1 entry, and the
  outreach-guard function hash is unchanged.
- Phase 2 additionally requires the value-snapshot test to have been green on the unmodified tree
  and to be green after, with no edit to the snapshot file. It also requires the reduced four-file
  evidence pack in harness/phase-2/ and the founder's review decision. That gates VERIFIED only:
  Phase 2 needs no founder sign-off to EXECUTE.
- Phase 3 additionally requires flag-ON evidence against real Postgres + Redis, the five-file
  evidence pack, and the founder's signed review decision. Flag-OFF-only evidence does not count.
- validate-contract gates must be recorded alongside phase gates and regression evidence for a
  phase to reach VERIFIED. A phase without a validate-contract (or documented skip reason)
  cannot be marked VERIFIED.

Scope tiers → phase mapping:
- Tier 1 Vocabulary and thresholds → Phase 1
- Tier 2 Shared numbers → Phase 2
- Tier 3 Budget meter and gate agree → Phase 3
- This program retires Tiers 1-3 (SPEC roadmap steps 1-2).

Explicitly out of scope (deferred tier):
- Page taxonomy unification; contributing-factors explainability; LLM grounding beyond corrected
  rules; sensitive-category guard; embeddings / semantic ICP fit.
- Changing any threshold value, any daily cap value, who is emailable, or monthly plan billing.
- Adding the human-only filter to the KPI funnel or trend chart.
- Turning the Phase 3 flag ON in production (operator step after the program).
- Any schema change or migration. If one proves necessary it returns to SPEC as a gap.

Hard safety constraints (non-negotiable, per phase):
- is_emailable_identity semantics untouched; services/identity_classification.py is read-only.
- Tenant scoping preserved on every shared metric; foreign or unknown site ids never leak counts.
- No threshold or cap value changes. No schema change. No alembic command, ever: the repo .env
  DATABASE_URL points at production.
- Every test command pins DATABASE_URL and REDIS_URL to local or disposable infrastructure.
- Never auto-send. Every external call keeps its mock path. No PII in logs.
- Phase 3 does not EXECUTE until the founder explicitly confirms decisions D1-D3 and D5-D8.
- The Phase 3 flag ships OFF; no agent sets it in any deployed environment.
- Commit each phase's execution changes before starting the next phase.
  Keep process/plan/context commits separate from execution commits.
```

---

## Stable Program Goal

Copy-paste this to start autonomous execution.

```
SESSION GOAL: Beam Definitions Registry + Metrics Layer
Ref: process/general-plans/active/definitions-registry-metrics-layer_10-10-26/definitions-registry-metrics-layer-umbrella_PLAN_12-10-26.md

TARGET: Complete Phases 1-2, and Phase 3 only after its Step 0, until:
- every phase validate-contract gate is green in an independent vc-tester run
- unit + integration lanes are at or above the re-measured baseline
- Phase 2 value snapshot green before AND after, expected values unedited
- Test tiers: automated (iterate-until-green) / hybrid (fix-if-in-blast-radius) / agent-probe (record-judgment)

AUTONOMY: Before ANY subagent spawn, read:
1. Umbrella ## Current Execution State -> loop step + validate-contract status
2. Phase plan ## Phase Loop Progress -> first unchecked box = next subagent

PER-PHASE LOOP (7 steps R > I > P > PVL > E > EVL > UP; never skip or reorder; SKIPS SPEC):
1 RESEARCH > 2 INNOVATE > 3 PLAN-SUPPLEMENT > 4 PVL > 5 EXECUTE > 6 EVL > 7 UPDATE-PROCESS
- PLAN-SUPPLEMENT: plan-agent writes gaps into the phase plan, or marks "n/a - clean"
- PVL NEVER skipped; placeholder or partial contract = blocked
- Every subagent FIRST ACTION: vc-context-discovery (incl. process/context/tests/all-tests.md
  chain) AND vc-plan-discovery
- Every phase-END: invoke vc-agent-strategy-compare for the next step
- Phases are sequential; never run two at once (shared files)

Report via phase reports. No approval between Phases 1 and 2 unless a hard stop is hit.

HARD STOPS (pause, wait for user):
- Phase 3 Step 0: founder must explicitly confirm D1-D3 and D5-D8. No agent may tick it.
- Phase 1 EXECUTE: operator runs the read-only prod legacy-status count first (never an agent)
- Phase 2 VERIFIED: founder review decision in harness/phase-2/ (does NOT gate Phase 2 EXECUTE)
- Any alembic or DB command not pinned to localhost / disposable
- Setting DAILY_BUDGET_COUNTS_SUCCESSES_ENABLED in any deployed env
- Running scripts/seed_changelog.py
- Phase 2 snapshot not green on the unmodified tree
- Program files dirty from another session (user commits/parks; agents never stash)
- Net gate BLOCKED with no backlog path; agent count > 100

SAFETY (never override):
- services/identity_classification.py read-only; guard hash unchanged
- No threshold/cap value change, no schema change, no migration
- Tenant scoping on every shared metric; owner's BYOK, never caller's
- get_resolution_attempts_today and the attempts path are never deleted
- Flag-OFF-only evidence is vacuous; Phase 3 needs flag-ON on real PG + Redis
- One pytest process and one Playwright fleet at a time on this machine
- Commit each phase before advancing; process and execution commits separate

TEST GATES (every phase exit; PIN = DATABASE_URL + REDIS_URL set inline to localhost):
  .venv/bin/python3.11 -m pytest tests/unit -m unit -q
  PIN .venv/bin/python3.11 -m pytest tests/ -m integration -q
  .venv/bin/python3.11 -m pytest tests/unit/test_agent_origin_exclusion.py tests/unit/test_identity_classification.py -q
  PIN .venv/bin/python3.11 -m pytest tests/integration/test_metrics_value_snapshot.py -q   (Phase 2+)
  ./scripts/e2e-disposable.sh budget-gate -- .venv/bin/python3.11 -m pytest tests/integration/test_daily_budget_gate.py -q   (Phase 3)
  cd apps/web && npm run lint && npm run test
  Infra check: lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'  (never `which docker`)

VALIDATE CONTRACT: Per-phase contracts written by vc-validate-agent into each phase plan before EXECUTE.

START: Phase 1, loop step PVL. Outer PVL cycle 2 (13-10-26): Phase 1 CONDITIONAL, Phase 2
BLOCKED; supplement cycle 2 applied to both. Phase 3 on hold (Step 0). Re-spawn
vc-validate-agent from V1 on Phases 1 and 2. No EXECUTE.
```

---

## Phase Ordering

| Phase | Plan file | Scope summary | Depends on |
|---|---|---|---|
| 0 (pre-program) | this file | SPEC locked, INNOVATE decided, plans and registry written | — |
| 1 — Definitions Registry | `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-1-definitions-registry_PLAN_12-10-26.md` | Registry package, call-site switch, copy fixes, rename, drift guards | Phase 0 |
| 2 — Metrics Layer | `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-2-metrics-layer_PLAN_12-10-26.md` | Value snapshot first; shared metric functions; batched Overview; shared predicate; tenant isolation | Phase 1 |
| 3 — Daily Gate Counts Successes | `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-3-daily-gate-successes_PLAN_12-10-26.md` | `daily_budget_state`, default-OFF flag, lookup rail, evidence pack, changelog | Phase 2 **and** founder confirmation of D1–D3 and D5–D8 |

### Join Conditions

- Phase 1 MUST NOT start until its validate-contract is written.
- Phase 2 MUST NOT start until Phase 1 is ✅ VERIFIED and committed. (Shared files: `kpi.py`, `routers/ai.py`, `visitors_helpers.py`.)
- Phase 3 MUST NOT enter EXECUTE until Phase 2 is ✅ VERIFIED and committed **and** Step 0 is recorded below. (Shared files: `usage_limits.py`, `visitors_helpers.py`, `dashboard.py`, `identity_resolver.py`.)
- Phase 3's RESEARCH, INNOVATE, PLAN-SUPPLEMENT and PVL steps may run while Step 0 is open.

### Ordering rationale (verified step by step)

1. Phase 2's predicates and metric names import Phase 1's constants → Phase 1 first.
2. Phase 3 changes the population the meter counts. That is only a one-line change if the meter has a single calculation with a seam → Phase 2 first.
3. Phase 2 may not change any value, and decisions D2 and D8 (which identifications count toward the meter) *are* value changes → they live in Phase 3 behind the flag, and Phase 2 only builds the seam. For the same reason Phase 2 freezes, and does not fix, the three existing disagreements in errata E8, E9 and E12.
4. No phase depends on a later phase's output. Phases 1 and 2 depend on no provisional decision.

---

## Per-Phase Entry / Exit Gates

| Phase | Entry | Exit gate — what green proves |
|---|---|---|
| 1 | Contract passed; other-session edits committed or parked by the user; **the operator's read-only production legacy-status count is zero** (non-zero: the retired-vocabulary edits are held back and the founder decides); lines re-anchored; baseline lanes recorded | Registry and drift tests green; no circular import; lanes ≥ baseline; guard file unchanged. **Proves:** thresholds and vocabulary have one home and the dashboard cannot drift unnoticed |
| 2 | Phase 1 verified + committed; team-access work committed by the user; `git status --short -- apps/api tests apps/web/src` shows nothing from other work. **No founder sign-off is needed to start EXECUTE** | Snapshot green before and after with the snapshot file unedited; tenant-isolation, shared-function and single-definition tests green; reduced evidence pack in `harness/phase-2/` complete **and the founder's review decision recorded** (this gates ✅ VERIFIED, and therefore Phase 3's EXECUTE; it does not gate Phase 2's EXECUTE). **Proves:** one calculation per number, today's values preserved for the fixture's populations |
| 3 | Phase 2 verified + committed; Step 0 recorded | Flag-ON and flag-OFF scenarios green on disposable Postgres + Redis; evidence pack complete and signed; flag default OFF. **Proves:** the gate behaves as specified in both flag states on real infrastructure. **Does not prove:** production behaviour (flag is OFF there) |

---

## Per-Phase Loop

Each phase runs the canonical 7-step inner loop `R → I → P → PVL → E → EVL → UP` defined in `process/development-protocols/phase-programs.md`. The inner loop SKIPS SPEC — the SPEC above governs all three phases.

1. **RESEARCH** — re-anchor lines, read the prior phase report in full, check `git status` for the phase's files.
2. **INNOVATE** — confirm the approach against the Decision Summary; for Phases 1 and 2 this is expected to be "n/a — mechanical".
3. **PLAN-SUPPLEMENT** — update the existing phase plan (never a new one) or mark "n/a — research clean".
4. **PVL** — vc-validate-agent writes the validate-contract.
5. **EXECUTE** — vc-execute-agent, one phase plan path, per-step gates.
6. **EVL** — vc-tester re-runs the contract gates independently.
7. **UPDATE-PROCESS** — phase report, this file's Current Execution State, commit.

**PVL is NEVER skipped.** A placeholder `## Validate Contract` = blocked.

---

## SPEC Errata (found by INNOVATE and PLAN; verified in code 12-10-26)

The SPEC is locked and is not edited. These corrections govern the phase plans.

| # | SPEC says | Code says | Effect |
|---|---|---|---|
| E1 | AC-13 / AC-17: "the 30-day no-retry rule still applies" | `resolution_retry_cooldown_days` defaults to **0** (`apps/api/config.py:1500-1505`); `was_recently_attempted` returns False at 0 (`services/identity_resolver.py:169-172`). `tests/conftest.py` sets 30 with `setdefault`, which an exported value overrides | Phase 3 fixtures set the cooldown explicitly inside each test. Restoring 30 in production is a separate operator step (D1) |
| E2 | AC-13 / AC-17: "per-provider budget caps still apply" | No per-provider cap exists for the identity waterfall (rb2b, leadpipe, capturify, pdl, ipinfo, hunter, apollo). Only OSINT scans and job-change rechecks have per-site daily caps. The attempts gate is the only per-site daily spend bound; `routers/visitors.py:1408-1414` records it was relied on to stop reset-and-resolve credit re-burn | Phase 3 keeps a spend rail (D1) that counts lookups (D6). Nothing to assert for "per-provider caps" |
| E3 | AC-2: extend the `test_site_limit` drift-guard pattern | `tests/unit/test_site_limit.py` does not read TypeScript. The real precedent is `tests/unit/test_outlier_traffic_damping.py:432-442` (`read_text` on `.tsx`) | Phase 1 follows the latter |
| E4 | AC-15: digest "identified today" equals the Overview's | `get_identify_usage` (`services/usage_limits.py:92-101`) counts **all** `IdentifiedVisitor` rows resolved today, including CSV-imported contacts (`services/contact_importer.py:233-241`), agent-origin leads (`services/identity_resolver.py:1195-1206`) and candidate-tier matches (`:1217-1218`). The digest excludes agent-origin (`services/daily_digest.py:277-287`) | A population rule is needed (D2, D5). Phase 2 builds the seam; Phase 3 applies the rule |
| E5 | AC-5 scope: `routers/ai.py:66-73` | Also `routers/ai.py:84` ("ready to identify (intent>=40)") | Phase 1 fixes both |
| E6 | AC-18 baseline: unit 3028 / integration 537 | Unverified; the context router records different, older figures | Re-measured at Phase 1 Step A0.2; that number is the baseline |
| E7 (new, PLAN) | AC-15 implies the two figures can be equal | The digest uses a rolling 24-hour window (`services/daily_digest.py:44`, `:491`); the meter uses UTC midnight (`usage_limits.py:34-39`). Equal values are impossible in general without changing one window | AC-15 is delivered as: one shared function, distinct registry names, and a test that equal `(window, population)` gives equal values. Literal parity would be a value change and returns to the founder if wanted |

### Errata added by the first validation pass (13-10-26)

These were found by the outer PVL pass and its parallel adversarial verifiers, and checked against the working tree on 13-10-26. Each is visible to the founder here because each changes what a number or a promise means.

| # | What was believed | What the code does | Effect |
|---|---|---|---|
| E8 | The per-site stats endpoint and the Overview report the same numbers | `GET /visitors/{site_id}/stats` always reports `candidates = 0`: `routers/visitors.py:396-406` builds the response without the field and the schema default is 0 (`schemas/visitors.py:141`). The Overview passes the real count (`routers/dashboard.py:217`) | A live bug in a user-visible endpoint. Phase 2 freezes it (snapshot pins 0) and excludes `candidates` from its parity assertion. **No phase of this program fixes it** — the file is Phase 3's and Phase 3 may not change a flag-OFF value. Owner: backlog note `metrics-layer-known-exceptions_NOTE_13-10-26.md`; needs a founder decision because the fix changes a displayed value |
| E9 | Each headline number has one calculation once Phase 2 is done | Two counts share a name with the Overview family but apply no human-only filter: `routers/sites.py:755-758` (total visitors) and `services/segmentation_trigger.py:61-68` (enriched-unsegmented, although `schemas/visitors.py:144` describes the Overview field as that same trigger count). Three further copies of shared calculations sat in `services/reengagement.py:325-335`, `agents/campaign_planner.py:203-211` and `services/campaign_benchmark.py:186-192` | **Corrected 13-10-26 (cycle 2).** The first two counts are **named known exceptions** to "one definition per number": they use a different population, so routing them would move a value. Registered in `metric_names.py` with `exception: true`; same backlog note. The three further copies are **not** exceptions any more: each was read and found value-identical to the shared function, so Phase 2 routes all three. The earlier reason for leaving them ("each would move a value") was wrong. SPEC AC-10 is therefore claimed in full |
| E10 | D1: "attempt ceiling = 3 × the daily cap … worst-case provider spend 3× today's" | The attempt count is of DISTINCT visitors (`services/usage_limits.py:69-83`), so a repeat lookup on the same visitor does not move it. Per-row Retry (`routers/visitors.py:923-926`, `:972`), bulk reset + resolve (`:1407-1419`, with the cooldown at 0, `config.py:1505`) and the agent sweep (`services/agent_company_resolution.py:110-116`) all repeat lookups. Neither resolve endpoint has a rate limit | The "3×" bound was false: the ceiling as first designed bounded visitors, not lookups, and today's baseline is not a lookup bound either. D1 is restated in lookups per site per day and a new decision D6 asks what the rail should bound. Phase 3's design now counts lookups (default D6 b) |
| E11 | `resolution_logs` are immutable (comment at `routers/visitors.py:1408-1414`; repeated in the Phase 3 security table) | Three paths delete rows: IP-change revive (`services/visitor_aggregator.py:427-432`), per-visitor erasure (`routers/visitors.py:452-474`), proxy PTR sweep (`services/proxy_ptr_sweep.py:241`) | Any count derived from that table can fall during the day. Phase 3's lookup rail is kept in a Redis day counter seeded from the table, not derived from it |
| E12 | KPI "identified" equals the sum of the trend chart's buckets | `compute_kpis` counts `last_seen >= now - 30d` (`services/kpi.py:44-48`); the chart draws only the 30 calendar dates from `today - 29` (`services/timeseries.py:24`). The KPI counts up to 24 hours more history | Existing behaviour. Phase 2's snapshot pins it; SPEC AC-7 asks only for latest-bucket parity. Changing it is a value change |
| E13 | Five concurrent writers reach the resolver gate (F-4) | A sixth exists: the promotion sweep (`services/promotion_sweep_runner.py:112-117`), flag-gated OFF (`config.py:713`). The Celery beat writer is probably dormant (`celery_worker_enabled` defaults False, `config.py:114`; `services/celery_app.py:46-54` calls it dead) but that is **not verified on Railway** | Phase 3 lists six and treats Celery as live for the bound |
| E14 | Budget counts only what the resolver produces | Three writers create an identification without passing the resolver gate: the Leadpipe webhook (`services/leadpipe_webhook.py:288`), manual identify (`routers/visitors.py:1150`) and contact import. A paid success on an **existing** row never moves `resolved_at` (`models/visitor.py:257-264`), so it is never counted | New decision D8 (do free and manual identifications count?). The upsert and email-merge undercounts are accepted and documented in Phase 3, not changed |

### Errata added by the second validation pass (13-10-26)

| # | What was believed | What the code does | Effect |
|---|---|---|---|
| E15 | The Playwright visitors spec would show identified and candidate rows once the auth harness exists | `apps/web/e2e/visitors.spec.ts` has no leg that renders an identified or a candidate row (its legs: page load, list-or-empty, filter controls, bad visitor id, privacy hold) | Phase 1's gate G1-9 proves nothing for AC-4. AC-4 is proven at source level by a scan that asserts the exact locked strings, plus an Agent-Probe source review. The missing leg is a named residual with a backlog stub |
| E16 | No stored row carries a retired status name | `main` wrote `verified` and `provider_candidate` for four days (commit `0ff8c9a`, 02-08-26, to commit `074be9f`, 06-08-26). No migration or script ever rewrote stored values. Whether production holds such rows is **unknown** | The production count moves from Phase 1's Exit Gate to its Entry Gate, as an operator action. Zero rows: proceed. Any row: the retired-vocabulary edits (including the `provider_candidate` filter-option fix) are held back and the founder decides |
| E17 | *enriched* gets a definition and no caller | Nine inline `enrichment_status == "enriched"` comparisons exist. Five sit inside regions Phase 2 already rewrites | Phase 1 delivers the definition; Phase 2 routes those five (same expression, covered by the value snapshot). Four sites in files no phase edits stay inline as a named residual, allow-listed by name in a Phase 2 scan |
| E18 | Phase 2 carries no risk class | It rewrites `get_identify_usage`, the only input to the check that starts paid lookups (`routers/visitors.py:1394`) | Phase 2 is billing/credits **by effect**: Hybrid minimum on the meter path, and a reduced four-file evidence pack in `harness/phase-2/`. The pack and the founder's review decision gate ✅ VERIFIED, not EXECUTE |

### Decision Summary corrections (verified in code; not silently deviated)

| # | Decision Summary says | Finding | Plan's resolution |
|---|---|---|---|
| F-1 | `apps/api/definitions/` is a zero-import leaf **and** predicates are re-exported from it | Both cannot hold in one `__init__`: `models/visitor.py` must import the floor, and a package `__init__` that re-exports `services/*` predicates would import `services` → `models` → circular | `__init__`, `intent_bands`, `vocabulary` stay import-free. Re-exports live in `definitions/predicates.py`, which `__init__` and `models/*` never import. Enforced by an AST test |
| F-2 | "Both families call the same identified predicate" | No SQL predicate for "identified" exists; `is_verified_identity` is a Python-value check | Phase 1 adds three SQL predicate builders to `definitions/predicates.py`; Phase 2 routes callers |
| F-3 | One `daily_budget_state(db, site_id, owner_id)`; basis switched by the flag | With the flag OFF the meter and gate count different things *and* treat BYOK differently (the gate ignores BYOK). One function needs to know which surface is asking to reproduce both exactly | Keyword argument `surface` ("meter" / "gate"); `owner_id` optional and resolved from the site when omitted. Three additive keys in the returned dict |
| F-4 | Four concurrent writers | A fifth exists: the agent company-resolution sweep shares the resolver gate (`services/agent_company_resolution.py:101-103`, scheduled in `jobs/scheduler.py:222`). A sixth was found by validation (E13) | Phase 3 lists six. Under D2 the agent sweep's successes never count toward the budget, so with the flag ON it is held only by the lookup rail |
| F-5 | Line citations | `services/enricher.py:780` → the comparison is at **:788**; `services/timeseries.py:52` → **:50**; `agents/campaign_planner.py:146` is a dict-value check, not SQL; `_SKIP_REASON_MESSAGES` starts at **:293** (comment at :289) | Phase plans use the corrected lines |
| F-6 | "hot contact" rename — scout the surface | No user-visible label says "hot contact" today; no response key contains "hot" | Keys and the `/contacts/hot` URL do **not** change. Class names, TS type and method names, docstrings and local names change. A URL alias is a backlog note |
| F-7 | Retired-vocabulary sites at `visitors/page.tsx:402,501-504` | Also `:571`, a status-filter option with value `provider_candidate`; the backend filter is an exact match, so the option matches nothing today | Phase 1 fixes it — the one observable change in Phase 1 |
| F-8 | (not covered) AC-14; monthly-usage "one definition"; `components/intent-score-info.tsx:45` | SPEC items with no placement in the Decision Summary | AC-14 and the monthly-usage scan → Phase 2; the component → Phase 1 |
| F-9 | (not covered) BYOK under the new gate | The resolver gate ignores BYOK today, and validation confirmed the identity waterfall reads only Beam's keys (`services/identity_resolver.py:824-826`) | Decision D7, which replaces the earlier D4 |

---

## Provisional Founder Decisions — NOT YET CONFIRMED

**Status: PROVISIONAL. The founder has confirmed none of these.** The founder said "go" without answering. The orchestrator applied recommended defaults for D1–D3 so that planning could proceed; D5 was surfaced during PLAN; D6, D7 and D8 were raised by the first validation pass on 13-10-26. D4 no longer exists as a separate row — it is merged into D7.

- Phases 1 and 2 depend on none of them.
- **Phase 3's Step 0 is a hard entry gate.** No EXECUTE until every row of the confirmation table at the end of this section carries a dated, explicit founder answer in the founder's own words. **"go" does not count.** No agent or orchestrator may fill that column, under /goal, Autopilot or any other mode.
- If an answer differs from the provisional default, the Phase 3 plan returns to PLAN-SUPPLEMENT before any code is written.

`C` below is the site's daily cap (`Site.daily_resolution_budget`, default 50). A **lookup** is one run of the paid provider waterfall for one visitor; each lookup makes between 2 and 8 provider calls (`services/usage_limits.py:72-74`). "Today" means the current UTC day.

**Where things stand today (flag OFF), for comparison.** One counter — the number of *distinct visitors* looked up today — is both the gate and the only per-site daily bound on provider spend. It stops at `C` distinct visitors. It does **not** bound lookups: looking up the same visitor again does not move it, so the per-row Retry button, bulk reset-and-resolve and the agent sweep can each repeat lookups on already-attempted visitors without limit until the `C`-th distinct visitor has been tried. The retry cooldown that would stop this ships at 0 days (`config.py:1505`). In ordinary operation a sweep reaches `C` distinct visitors quickly and the gate then closes for everyone, which is what has kept this hole small.

**D1 — Keep a spend rail once failed lookups stop using up the budget?** (SPEC risk R-1)

With the flag ON the gate counts successes. Without a second bound, a site whose lookups mostly find nobody would keep looking up all day.

| Option | Lookups per site per day, worst case | Plain effect |
|---|---|---|
| (a) No rail | No bound. Stops only when `C` successes are reached | Cheapest to build; Beam's provider bill for a low-match site is open-ended |
| (b) Rail at 3 × `C` | 150 at the default cap, if D6 = (b) or (c). What exactly the rail counts is D6 | A site can spend up to three times its cap in lookups to find its `C` identifications |
| (c) Rail at 1 × `C` | 50 at the default cap, if D6 = (b) or (c) | A low-match site stops after 50 lookups, much as today; the flag then mostly changes what the meter says |

Provisional default: **(b)**. The multiplier is a setting (`DAILY_BUDGET_ATTEMPT_CEILING_MULTIPLIER`, default 3).

Correction: earlier text asked the founder to accept "worst case = 3× today's". That was false twice over. Today's worst case in lookups is not `C` (see the paragraph above), and the rail as first designed counted distinct visitors, so it did not bound lookups at all. The numbers in this table are lookups and hold only together with D6.

Separate operator step, whatever is chosen: set `RESOLUTION_RETRY_COOLDOWN_DAYS=30` in production before the flag is turned ON (runbook step 1).

**D2 — Do imported contacts and agent-origin leads count toward "budget used"?**

| Option | Plain effect |
|---|---|
| (a) No | With the flag ON, importing a contact list no longer fills the day's meter. The agent sweep's successes never fill the budget either, so that sweep is held only by the rail |
| (b) Yes, as the meter does today | With the flag ON, importing 50 contacts would use the whole day's budget **and close the gate** for paid identification that day. Today the import only fills the meter; the gate does not look at it |

Provisional default: **(a)**.

**D3 — When the rail (not the budget) blocks, tell the user so?**

| Option | Plain effect |
|---|---|
| (a) Yes — a new message | The Identify button says lookups are paused until tomorrow because too many found no match |
| (b) No — reuse the "daily budget used up" message | The user is told the budget is used up while the meter shows room |

Provisional default: **(a)**.

**D5 — Do candidate-tier matches (unconfirmed graph guesses) count as successful identifications?**

| Option | Plain effect |
|---|---|
| (a) Yes, as today | Every paid match uses one unit of the budget, confirmed or not |
| (b) No — only confirmed identities count | Every paid person-graph match (rb2b, leadpipe, capturify) lands as a candidate (`services/identity_classification.py:55-60`), so almost no paid success would ever fill the budget. The rail would become the only real limit |

Provisional default: **(a)**.

**D6 — What does the rail bound?** (new, raised by validation)

| Option | Lookups per site per day, worst case (with D1 = b) | Plain effect |
|---|---|---|
| (a) Distinct visitors only; accept the repeat-lookup loops as a documented, pre-existing hole | No bound. Up to 150 distinct visitors, each of which can be looked up again and again | Nothing new to build. The hole is wider than today, because the gate now stays open until `C` successes or 150 distinct visitors instead of closing at 50 distinct visitors |
| (b) Count every lookup, in a counter that does not go down when log rows are deleted | **150, hard.** Every repeat counts; concurrent writers cannot overshoot it | Retry, reset-and-resolve and the agent sweep all stop at the same number. Needs Redis for the counter; if Redis is unreachable the gate falls back to the distinct-visitor count and logs it |
| (c) (b) plus a per-user request limit on the two resolve endpoints | 150, hard; and a single user cannot fire the endpoints faster than the limit | Also protects against a script hammering the Identify button. Adds two rate-limit decorators and their tests |

Provisional default: **(b)**.

**D7 — Bring-your-own-keys (BYOK) owners under the flag** (new; replaces the earlier D4)

Fact found in validation: the identity waterfall never reads a customer's own keys. It uses Beam's keys for every provider, including rb2b, which is on the BYOK list (`services/identity_resolver.py:824-826`). So a BYOK owner's identity lookups are paid for by Beam, and "unlimited" on their meter has never been true of the gate.

| Option | Plain effect on a BYOK owner's site, flag ON | Beam's spend |
|---|---|---|
| (a) The gate ignores BYOK, as it does today | Stops at `C` successes and at the rail, like any other site. The meter still shows "unlimited" — a mismatch that exists today and is not fixed here | Same bound as a non-BYOK site |
| (b) BYOK lifts the success cap but not the rail (the earlier D4 default) | No success cap; up to 150 lookups a day | Up to 150 lookups a day on Beam's keys with no success cap (today: 50 distinct visitors) |
| (c) BYOK lifts both | No limit of any kind | Open-ended, on Beam's keys |

Provisional default: **(a)**.

**D8 — Do free and manual identifications use up the paid-lookup budget?** (new, raised by validation)

Some identifications cost Beam nothing: a visitor typing their email into a form, a fingerprint or server-cookie match, a hit in Beam's own identity network, an owner typing an identity in by hand. Today none of these touches the gate, because the gate counts lookups. With the flag ON the gate counts identifications, so the question is new.

| Option | Plain effect |
|---|---|
| (a) No — only identifications that are not known to be free count | A busy sign-up form cannot close the gate for paid lookups. Leadpipe webhook pushes are stored under the same provider name as Leadpipe's paid pulls and cannot be told apart without a schema change, so they **do** count |
| (b) Yes — every new identification counts (except those excluded by D2) | A visitor who fills in a form uses one unit of the paid-lookup budget. Simplest rule to explain; a site with a popular form may never get a paid lookup |

Provisional default: **(a)**.

Exact rule either way (`resolution_provider` can be empty, `models/visitor.py:214`; an empty provider is counted in both, because an unknown origin must not be treated as free):

- (a): count rows where `source_agent_visit_id IS NULL` **and** (`resolution_provider IS NULL` **or** `resolution_provider NOT IN` the free set). Free set = `OWNED_FREE_PROVIDERS` (`form_capture`, `fingerprint_match`, `beam_identity_network`, `svid_reconcile`; `services/identity_classification.py:74-79`) plus `manual` plus the import provider.
- (b): count rows where `source_agent_visit_id IS NULL` **and** `resolution_provider IS DISTINCT FROM` the import provider.

Accepted undercount under both options: a paid success that updates an **existing** identification row does not move `resolved_at` (the column is set once, at insert, on purpose — `models/visitor.py:258-264`), and an email-merge success writes no new row. Neither is counted as "used". Both are still held by the rail (D6).

### Confirmation table (the only place answers are recorded)

| # | Question in one line | Provisional default | Confirmed (founder, date) |
|---|---|---|---|
| D1 | Keep a spend rail once failed lookups stop using up the budget? | (b) rail at 3 × the daily cap | — |
| D2 | Do imported contacts and agent-origin leads count toward budget used? | (a) no | — |
| D3 | Tell the user when the rail, not the budget, blocks? | (a) yes, a new message | — |
| D5 | Do candidate-tier matches count as successful identifications? | (a) yes, as today | — |
| D6 | What does the rail bound? | (b) every lookup, in a counter that survives log deletion | — |
| D7 | BYOK owners under the flag (replaces D4) | (a) the gate ignores BYOK, as today | — |
| D8 | Do free and manual identifications use up the paid-lookup budget? | (a) no | — |

**Operator pre-flip measurements** (production, read-only; not an agent task; needed before the flag is turned ON, not before EXECUTE):

- How often any site reaches the attempts cap per day.
- The per-site no-match rate, and the average number of lookups per attempted visitor per day.
- `SHOW timezone;` on the production database (the day boundary is only correct if it is UTC).
- `RESOLUTION_RETRY_COOLDOWN_DAYS` must be 30 before the flip; the runbook refuses the flip while it is 0.

---

## Known Residuals (recorded, not built)

| Residual | Where it goes |
|---|---|
| `/contacts/hot` URL keeps the word "hot" | Backlog note written in Phase 1 |
| Assistant `get_recent_visitors` total uses its own exclusion (`agents/workspace_tools.py:228-275`; earlier text named a non-existent `get_top_visitors`) | Registered under its own metric name; backlog note in Phase 2 |
| Literal digest ↔ Overview parity (E7) | Returns to the founder if wanted |
| Multi-replica / Celery-vs-scheduler interleaving of the gate is not reproduced by any test | Backlog stub in Phase 3; that scenario stays CONDITIONAL |
| Authenticated Playwright legs (Clerk auth-harness gap) | Existing stub `process/features/visitors-identity/backlog/privacy-hold-clear-e2e-auth-harness_NOTE_09-08-26.md`; UI legs are Hybrid / CONDITIONAL |
| Turning the flag ON in production | Operator runbook written in Phase 3 |
| `/visitors/{site_id}/stats` reports `candidates = 0` (E8) | Backlog note written in Phase 2; needs a founder decision; not fixed by this program |
| Two named exceptions to "one definition per number" (E9: the unfiltered total-visitors and enriched-unsegmented counts). The three duplicate copies once listed here are routed by Phase 2 | Registered with `exception: true`; backlog note written in Phase 2 |
| KPI counts up to 24 h more history than the trend chart (E12) | Pinned by the Phase 2 snapshot; backlog note |
| Four of the nine inline *enriched* call sites stay inline (`routers/segments.py:77`, `tasks/segmentation_tasks.py:42,62`, `services/segmentation_trigger.py:65`). Phase 1 defines `enriched_filter()`; Phase 2 routes the other five (E17) | Backlog notes written in Phases 1 and 2; a Phase 2 scan allow-lists exactly these four; SPEC AC-3's routing half stays CONDITIONAL for these four sites only |
| No Playwright leg renders an identified or a candidate row (E15) | Named in the Phase 1 residuals backlog note; AC-4's render half is an Agent-Probe source review, not a browser observation |
| Stale comments in files the program may not edit (`services/agent_company_resolution.py:48`, `models/site.py:42-43`, `routers/visitors.py:1408-1414`), and two docstrings that hand-copy the 60 band outside Phase 1's regions (`services/social_intelligence.py:3`, `services/enricher.py:780`) | Backlog notes in Phases 1 and 3 |
| Legacy `verified` / `provider_candidate` status rows may exist in production (no migration ever rewrote them) | Production count is an **operator action in the Phase 1 Entry Gate** (before EXECUTE; agents never run it), with a second look at the Exit Gate; local count in Step A0.7. Any row found: the retired-vocabulary edits are held back and the founder decides (E16) |
| Paid calls outside the daily gate: ipinfo in the hourly aggregator, tier-1 enrichment after each success | Explicit non-goals in Phase 3 (D-7); named in the runbook |
| Flag-conditional frontend copy (`site-settings-dialog.tsx:472` "lookups/day") | Not edited; runbook step and Phase 3 backlog note |
| With Redis down the lookup rail falls back to the distinct-visitor count; request rate on the resolve endpoints is unlimited unless D6 = (c) | Stated in Phase 3 Security Notes |
| UTC day-boundary assumption (Python UTC midnight vs database `now()` on naive columns) | Operator `SHOW timezone` check; Phase 3 backlog note |

---

## Autonomous Execution Rules (During /goal)

- The agent self-decides at V5 gates for Phases 1 and 2.
- CONDITIONAL net gate on a first pass is never terminal: it routes to a plan-supplement cycle.
- BLOCKED: write a backlog note and continue with unblocked work that does not cross a phase boundary.
- Hard stops are those in the Stable Program Goal. **Phase 3 Step 0 is never auto-granted**, under /goal or Autopilot.
- Two human steps sit inside Phases 1 and 2 and are never done by an agent: the operator's production legacy-status count before Phase 1 EXECUTE, and the founder's review decision on `harness/phase-2/` before Phase 2 is marked ✅ VERIFIED. The second does not pause Phase 2's EXECUTE or EVL; it pauses the move to Phase 3's EXECUTE.
- The phase report is the channel for conflicts, errors and learnings.

---

## Global Constraints

- `is_emailable_identity` and `apps/api/services/identity_classification.py` are untouched in every phase. Each phase gates this with `git diff --exit-code <phase base SHA> -- apps/api/services/identity_classification.py` plus `tests/unit/test_agent_origin_exclusion.py` (the earlier function-body hash used a wrong line range and was not a runnable command).
- Tenant scoping is preserved on every shared metric; unknown or foreign site ids return 404 or an empty result, never 403 and never counts.
- No threshold value, cap value or schema changes; no migration; no alembic command.
- Never auto-send. Every external call keeps its mock path. No PII in logs.
- Use `.venv/bin/python3.11 -m pytest` (the `pytest` shebang is broken). Integration and e2e commands pin `DATABASE_URL` and `REDIS_URL` inline.
- Detect local infrastructure with `lsof` on ports 5433 and 6379; `which docker` is not a valid check. One pytest process and one Playwright fleet at a time.
- `grep -r` must exclude `node_modules`, `.venv`, `apps/api/data`, `.claude/worktrees`.
- Sub-agents use read-only git only (no stash, rebase, checkout or commit). Where a phase needs a commit mid-way (Phase 2 Step A, Phase 3 Step E), the executor stops and the orchestrator spawns `vc-git-manager`.
- Other-session edits in a phase's files are cleared by the **user** (commit or park) before that phase executes. No agent clears them.
- Commit each phase's execution changes before the next phase. Commit directly on `main` (repo policy); process commits separate from execution commits.

---

## Durable Report Destinations

| Phase | Report path (flat in the task folder) |
|---|---|
| 1 — Definitions Registry | `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-1-definitions-registry_REPORT_12-10-26.md` |
| 2 — Metrics Layer | `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-2-metrics-layer_REPORT_12-10-26.md` |
| 3 — Daily Gate Counts Successes | `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-3-daily-gate-successes_REPORT_12-10-26.md` |

PVL/EVL loop bookkeeping (`results.tsv`, iteration reports) also lives flat in this folder.

---

## Program Status Table

| Phase | Status |
|---|---|
| 0 — Pre-program (SPEC, INNOVATE, plans) | ✅ COMPLETE |
| 1 — Definitions Registry | 🔨 CODE DONE 24-12-26 — five retired-vocabulary edits held until the operator's production legacy-status count |
| 2 — Metrics Layer | 🧪 TESTING 24-12-26 — founder check and review decision open |
| 3 — Daily Gate Counts Successes | ⏳ PLANNED — entry-gated on Step 0 (founder) |

Status values: ⏳ PLANNED | 🔨 CODE DONE | 🧪 TESTING | ✅ VERIFIED (tested AND user confirmed working) | 🚧 BLOCKED | ✅ COMPLETE

---

## Touchpoints

- Phase 1: `apps/api/definitions/` (new), `apps/web/src/lib/definitions.ts` (new), threshold declarations in `models/visitor.py`, `services/{kpi,hot_alert,conviction,social_intelligence,enricher}.py`, `tasks/resolution_tasks.py`; copy in `routers/ai.py`, `routers/visitors_helpers.py`; rename in `routers/hot_contacts.py`, `services/hot_contacts.py`; seven web files (incl. `components/page-help.tsx`); `apps/web/src/lib/definitions.test.ts` (new).
- Phase 2: `apps/api/services/metrics.py` (new), `apps/api/definitions/metric_names.py` (new), `services/{usage_limits,kpi,timeseries,identity_resolver,daily_digest,outcome_digest,reengagement,campaign_benchmark}.py`, `routers/{visitors_helpers,dashboard,ai,outcomes}.py`, `agents/{campaign_planner,workspace_tools}.py`, three web files; reduced evidence pack in `harness/phase-2/`.
- Phase 3: `apps/api/config.py`, `services/{usage_limits,metrics,identity_resolver}.py`, `routers/{visitors,visitors_helpers,dashboard}.py`, `scripts/seed_changelog.py`; one Redis day key per site (lookup rail).
- Exact regions per phase: the blast-radius registry.
- Context read: `process/context/all-context.md`, `process/context/tests/all-tests.md`, `process/context/planning/all-planning.md`.

## Public Contracts

- Unchanged across the program: every REST path; every response JSON key; the DB schema; threshold and cap values; `is_emailable_identity`; tenant scoping; the monthly plan counter.
- Changed in Phase 1: two OpenAPI component names; corrected copy; one fixed filter option.
- Changed in Phase 2: on-screen labels for the 30-day family and the costs coverage card.
- Changed in Phase 3, **only with the flag ON**: what the daily meter counts; when the gate blocks; one new `skip_reason` value; two limit messages lose their "add your own API keys" sentence (D7 a).

## Blast Radius

- About 14 new source/test files and about 38 modified files across `apps/api` and `apps/web`; no migration.
- Risk classes: Phase 1 = none. Phase 2 = billing/credits **by effect** — it changes no rule and no value, but it rewrites `get_identify_usage`, which the daily meter and the bulk-identify check read. It carries a Hybrid minimum on the meter path, the value snapshot, and a reduced four-file evidence pack in `harness/phase-2/` (standard filenames) that gates ✅ VERIFIED, not EXECUTE. Phase 3 = billing/credits (HIGH) + trust boundary (owner vs caller), with the full five-file pack in `harness/`.
- Seven files are edited by more than one phase; the registry partitions each by function or line region.

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| Phase 1 G1-1 threshold single-source | Fully-Automated | AC-1, AC-3 (definitions), AC-17 |
| Phase 1 G1-3 backend↔frontend drift guard | Fully-Automated | AC-2, AC-4, AC-5, AC-6 |
| Phase 2 G2-0 / G2-1 value snapshot before and after | Hybrid | AC-7, AC-9 |
| Phase 2 G2-2 metric tenant isolation | Hybrid | AC-11 |
| Phase 2 G2-3 one definition per metric | Fully-Automated | AC-3, AC-8, AC-10 |
| Phase 2 G2-7 coverage label | Hybrid | AC-14 |
| Phase 3 G3-4 flag-ON gate scenarios on disposable infra | Hybrid | AC-12, AC-13, AC-15 |
| Phase 3 G3-10 lookup rail: Retry, reset + resolve and agent-sweep loops stop at the bound | Hybrid | SPEC risk R-1 |
| Phase 3 G3-2 flag-OFF equivalence | Hybrid | AC-17 |
| Every phase: guard file diff + guard tests | Fully-Automated | AC-16 |
| Every phase: full lanes vs re-measured baseline | Fully-Automated / Hybrid | AC-18 |
| Phase 3 G3-8 changelog review | Agent-Probe | AC-19 |

All 19 SPEC criteria are mapped to a named gate in a phase plan. AC-15's literal reading is limited by erratum E7.

Post-phase testing and verification commands are listed per phase under "Test Gates".

## Test Infra Improvement Notes

- No shared Python↔TypeScript constant mechanism; guards read source text.
- Four test files at `tests/` root carry no `unit` marker and are skipped by `-m unit`.
- The integration lane builds schema with `create_all` and shares one test database; concurrent pytest processes collide.
- No test drives two concurrent resolver sessions today (Phase 3 adds the first).

## Implementation Checklist (program level)

1. PVL for Phase 1 → operator's production legacy-status count (Entry Gate, user action) → EXECUTE Phase 1 → EVL → UPDATE PROCESS → commit.
2. PVL for Phase 2 → EXECUTE Phase 2 (snapshot first) → EVL → founder's review decision on `harness/phase-2/` → UPDATE PROCESS → commit.
3. Present the seven open decisions (D1, D2, D3, D5, D6, D7, D8) to the founder; the founder records dated answers in the confirmation table.
4. Phase 3 RESEARCH → INNOVATE → PLAN-SUPPLEMENT → PVL (may run before step 3 completes).
5. After Step 0: EXECUTE Phase 3 → EVL → evidence pack sign-off → UPDATE PROCESS → commit.
6. Hand the flag-flip runbook to the operator. Program complete with the flag OFF.

Never hand an executor "the whole program". EXECUTE always receives exactly one phase plan path.

---

## Resume and Execution Handoff

- Selected plan file path: `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/definitions-registry-metrics-layer-umbrella_PLAN_12-10-26.md`
- Last completed phase: Phase 0 (SPEC locked 10-10-26; INNOVATE Decision Summary; plans written 12-10-26)
- Validate-contract status: outer PVL cycle 2 (13-10-26) — Phase 1 `Gate: CONDITIONAL` (0 FAIL, 9 CONCERN), Phase 2 `Gate: BLOCKED` (3 FAIL, 10 CONCERN). PVL supplement cycle 2 applied to the Phase 1 and Phase 2 plan bodies on 13-10-26; their contracts are the cycle-2 contracts and are rewritten by the next validation. Phase 3 is on hold pending founder decisions; its plan body was not edited in cycle 2
- Supporting context loaded: `process/context/all-context.md`, `process/context/tests/all-tests.md`, `process/context/planning/all-planning.md`, `process/development-protocols/phase-programs.md`, `process/development-protocols/plan-lifecycle.md`
- Current phase: Phase 1 — Definitions Registry
- Next action: re-spawn vc-validate-agent from V1 on the Phase 1 and Phase 2 plans (PVL cycle 3 validation). Not EXECUTE.
- Execute-agent start instruction: read this file, then the Phase 1 plan. EXECUTE needs the user's explicit ENTER EXECUTE MODE with the Phase 1 plan path after its contract is written.
- Each later phase re-runs RESEARCH before execution.
- Validators: `node .claude/skills/vc-generate-phase-program/scripts/validate-umbrella-artifact.mjs <this file>`; `node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs <plan>`; `node .claude/skills/vc-generate-phase-program/scripts/validate-phase-stub.mjs <phase plan>`

---

## Current Execution State

24-12-26: Phase 1 executed with user approval, retired-vocabulary edits held back (`process/general-plans/backlog/definitions-registry-phase-1-residuals_NOTE_24-12-26.md`). Next: the operator's production count. The state below predates this.

24-12-26: Phase 2 executed. Open before it is VERIFIED: the founder's look at the labels (G2-12) and the decision in `harness/phase-2/review-decision.json`. Phase 3 stays on hold.

Last updated: 13-10-26 (after PVL supplement cycle 2)
Completed phases: Phase 0 (Planning)
Current phase: Phase 1 — Definitions Registry
Current loop step: PVL
Validate-contract status: outer PVL cycle 2 (13-10-26) — Phase 1 `Gate: CONDITIONAL` (0 FAIL / 9 CONCERN, K1–K9); Phase 2 `Gate: BLOCKED` (3 FAIL N1–N3 / 10 CONCERN C1–C10). PVL supplement cycle 2 applied to the Phase 1 and Phase 2 plan bodies on 13-10-26: Phase 1 Gaps 1–9 and Phase 2 R1–R13 all addressed. The contracts in those two plan files are still the cycle-2 contracts. Re-validation from V1 pending. Phase 3: contract from the earlier pass; **on hold** pending founder decisions; plan body not edited in cycle 2.
Program Net Gate: BLOCKED (pending re-validation). No phase is licensed for EXECUTE.
Latest validator run: 13-10-26 — plan-artifact and phase-stub validators on both phase plans and plan-artifact and umbrella-artifact on this file, re-run after supplement cycle 2 (results in the supplement closeout message)
Phase 3 Step 0 (founder decisions): OPEN — seven decisions (D1, D2, D3, D5, D6, D7, D8), provisional defaults only, **none confirmed by the founder**.
Founder decisions needed for Phases 1 and 2: **none to start either.** Cycle 2 removed the two that were pending — *enriched* (Phase 2 now routes the in-region sites; four named residual sites) and AC-10 (all three leftover copies are routed; no exception to accept). Two conditional ones remain: (a) only if the Phase 1 production count is non-zero, the founder decides what to do with the legacy rows; (b) the founder's review decision on the Phase 2 evidence pack, which gates Phase 2 ✅ VERIFIED and not its EXECUTE.
User actions outstanding before any EXECUTE: (1) commit or park other-session edits in the Phase 1 files (`routers/ai.py`, `routers/hot_contacts.py`, `contacts/page.tsx`, `visitors/page.tsx`, `lib/api-types.ts`, `lib/api.ts`); (2) **operator: run the read-only legacy-status count on production and state the result** (Phase 1 Entry Gate; agents never touch production); (3) for Phase 2, commit the team-access work (`services/team.py`, `models/team_member.py`, `tests/integration/test_team_site_access.py` are untracked) and the edits in `routers/dashboard.py`, `routers/outcomes.py`, `routers/costs.py`, `routers/visitors.py`, `agents/workspace_tools.py`, `dependencies.py`, so that `git status --short -- apps/api tests apps/web/src` shows nothing from other work. Agents never stash.
Errata: E8–E14 from the first validation pass; E9 corrected and E15–E18 added by the second (see "Errata added by the second validation pass").

Loop step values: RESEARCH | INNOVATE | PLAN-SUPPLEMENT | PVL | EXECUTE | EVL | UPDATE-PROCESS
Orchestrator rule: read "Current loop step" and "Validate-contract status" before spawning any subagent. Never spawn execute-agent when the loop step is RESEARCH, INNOVATE, PLAN-SUPPLEMENT or PVL.

Note: the Stable Program Goal above is fixed. This section is the only part that changes — update-process-agent rewrites it after every phase closeout (overwrite, not append).

---

## Pre-PVL Conflict Resolution

(placeholder — the orchestrator fills this before outer PVL.) Planner's input: all three phases share files, so none is parallel-safe; the registry assigns every shared region to exactly one phase, and no region is claimed twice. External risk: several program files were dirty from other work on 12-10-26.

---

## Phase Loop Progress

| Phase | 1 R | 2 I | 3 P | 4 PVL | 5 E | 6 EVL | 7 UP |
|---|---|---|---|---|---|---|---|
| 1 — Definitions Registry | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ |
| 2 — Metrics Layer | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ |
| 3 — Daily Gate Counts Successes (Step 0 open) | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ |

Per-phase checkboxes in each phase plan are authoritative; this table is a summary.

---

## Validate Contract

(placeholder — vc-validate-agent writes per-phase contracts into each phase plan before EXECUTE; this umbrella carries no contract of its own)
