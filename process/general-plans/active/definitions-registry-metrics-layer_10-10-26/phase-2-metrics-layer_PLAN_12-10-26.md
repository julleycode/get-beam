---
name: plan:definitions-registry-metrics-layer-phase-2-metrics-layer
description: "Definitions Registry + Metrics Layer — Phase 2: value-snapshot characterization test first, then shared metric functions (identified-today, conversion summary, pending drafts), one batched Overview query, shared identified predicate across both metric families, tenant-isolation gate. No headline value changes."
date: 12-10-26
metadata:
  node_type: memory
  type: plan
  feature: none
  phase: phase-2
---

# Phase 2 — Metrics Layer

**Date:** 12-10-26
**Complexity:** COMPLEX (phase of a phase program)
**Status:** 🧪 TESTING 24-12-26 (code done; founder check G2-12 and the review decision are open)
**Program:** definitions-registry-metrics-layer
**Umbrella plan:** process/general-plans/active/definitions-registry-metrics-layer_10-10-26/definitions-registry-metrics-layer-umbrella_PLAN_12-10-26.md
**SPEC:** process/general-plans/active/definitions-registry-metrics-layer_10-10-26/definitions-registry-metrics-layer_SPEC_10-10-26.md
**Phase status:** 🧪 TESTING
**Report destination:** process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-2-metrics-layer_REPORT_12-10-26.md (flat in the program task folder)

**TL;DR:** First freeze today's numbers in a test that passes on unmodified code — including the places where today's numbers already disagree with each other. Only then remove the real duplicate calculations and the hand-copied Overview query, and route every "identified" check through one predicate. The frozen test must still pass afterwards with no expected value edited. That is the proof that no number moved.

---

## Overview

Three numbers are computed in two or more places each, and the dashboard Overview hand-copies a six-count query from the per-site stats endpoint with a comment saying the two "MUST stay identical" (`routers/dashboard.py:70-71`). This phase makes "identical" structural: one function per number, one batched query for the Overview family, one predicate for "identified".

**Founder constraint (SPEC OQ-1 = B):** no headline number a user sees today may change value. Two metric families stay, with distinct names:

| Family | Population | Window | Home (unchanged) |
|---|---|---|---|
| A — Overview | Human-only (`human_only_visitor_filter`) | All-time | `routers/visitors_helpers.py:157-239` |
| B — KPI funnel + trend | All rows, including imported contacts and agent-derived rows | Trailing 30 days by `last_seen` | `services/kpi.py:43-98`, `services/timeseries.py:42-74` |

**Three places where today's numbers already disagree. Phase 2 freezes each as it is and fixes none** (a fix would be a value change):

| # | What disagrees today | Evidence | What Phase 2 does | Who owns the fix |
|---|---|---|---|---|
| X-1 | `GET /visitors/{site_id}/stats` always reports `candidates = 0`; the Overview reports the real count | `routers/visitors.py:396-406` builds the response without `candidates`; the schema default is 0 (`schemas/visitors.py:141`). `routers/dashboard.py:217` passes the real value | Snapshot pins `/stats` candidates at 0 and the Overview at the real count. The Overview-vs-stats parity assertion **excludes** `candidates` | Backlog note (Step E4). **No phase of this program fixes it**: the file is Phase 3's, and Phase 3 may not change a flag-OFF value. Founder-visible erratum E8 in the umbrella |
| X-2 | The KPI funnel counts up to 24 hours more history than the trend chart draws | `compute_kpis` counts `last_seen >= now - 30d` (`services/kpi.py:44-48`); `build_series` emits only the 30 calendar dates from `today - 29` (`services/timeseries.py:24`) | Snapshot pins one row in that gap as "counted by the KPI, absent from the series" | Backlog note `metrics-layer-known-exceptions_NOTE_13-10-26.md` (Step E4 — the same note as X-1 and X-3; no separate file) |
| X-3 | Two counts share a name with the Overview family but apply no human-only filter | `routers/sites.py:755-758` (total visitors); `services/segmentation_trigger.py:61-68` (enriched-unsegmented, although `schemas/visitors.py:144` describes the Overview field as "the count feeding the auto-segmentation trigger") | Not touched, not snapshotted. Registered in `metric_names.py` under their own names as **named known exceptions** to "one definition per number" | Backlog note (Step E4); umbrella erratum E9 |

## Purpose

Phase 1 gave the vocabulary one home. Phase 2 gives each number one calculation. Phase 3 then changes what the budget meter counts — which is only safe once the meter has a single calculation with a population seam (see D-2 below).

---

## Entry Gate

- Phase 1 is ✅ VERIFIED and its execution commit exists. Its report's Forward Preview lists the final predicate and constant names.
- PVL has written this plan's validate-contract with `Gate: PASS` (or a CONDITIONAL the user accepted after at least one supplement cycle).
- **The user has committed or parked the other-session work that this phase's files depend on.** On 13-10-26: modified and uncommitted — `apps/api/routers/ai.py`, `apps/api/routers/dashboard.py`, `apps/api/routers/outcomes.py`, `apps/api/routers/costs.py`, `apps/api/agents/workspace_tools.py`, `apps/api/dependencies.py`; untracked — `apps/api/services/team.py` (home of `accessible_sites`, `:80`), `apps/api/models/team_member.py`, `tests/integration/test_team_site_access.py`. `routers/dashboard.py:75` already calls `accessible_sites`, so the team-access work must be **committed**, not merely parked, or this phase cannot run. This is a user action. **No agent may stash, checkout, reset or commit to clear them.**
- **The entry condition is wider than the blast radius: `git status --short -- apps/api tests apps/web/src` shows nothing from other work.** The snapshot measures files this phase never edits — `apps/api/routers/visitors.py` (its `/stats` endpoint and its budget call; modified and uncommitted on 13-10-26), `apps/api/schemas/visitors.py`, `apps/api/services/team.py`, `apps/api/dependencies.py`, `apps/api/routers/costs.py`. "Green on the unmodified tree" means nothing if one of them differs from the commit. Step A1 runs exactly that command and stops the phase (BLOCKED) on any line from other work.
- **No founder sign-off is needed to start EXECUTE.** The reduced evidence pack (Blast Radius) gates marking the phase ✅ VERIFIED, not EXECUTE. No AC-10 exception is left for the founder to accept: all three copies that cycle 1 had left in place are now routed (D-1b).
- RESEARCH re-anchored every `file:line` below against the post-Phase-1, committed tree (Phase 1 inserts import lines into `kpi.py` and `routers/ai.py`). Anchors here were re-verified against the working tree on 13-10-26.
- No dependency on founder decisions D1–D8.

---

## Phase Completion Rules

A phase is NOT complete until:

1. **Integration Test** — the value snapshot, tenant isolation and every touched router lane pass against real Postgres + Redis.
2. **Manual Test** — the founder opens Overview, KPI strip and trend chart for one local site and sees the same numbers as before, with the new family labels.
3. **Data Verification** — the snapshot fixture's expected values are recorded in the baseline REF with a row-by-metric membership matrix that derives each one.
4. **Error Handling** — a foreign or unknown site id returns not-found or an empty map from every shared metric, never another tenant's count; a foreign user id never reaches another user's pending drafts.
5. **User Confirmation** — the founder confirms the family labels read correctly and records the review decision in `harness/phase-2/review-decision.json` (Blast Radius). This gates ✅ VERIFIED. It does not gate EXECUTE.

Status meanings: ⏳ PLANNED · 🔨 CODE DONE · 🧪 TESTING · ✅ VERIFIED (tested AND user confirmed working) · 🚧 BLOCKED.

---

## Design (locked)

### D-1. `apps/api/services/metrics.py` — only the functions with real duplicates

| Function | Scope | Returns | Replaces |
|---|---|---|---|
| `identified_since_by_site(db, site_ids, *, since, population)` | Site | Map of site id → count of `IdentifiedVisitor` rows with `resolved_at >= since` | `services/usage_limits.py:92-101`, `routers/dashboard.py:157-168`, `services/daily_digest.py:277-287`, `services/reengagement.py:323-335` (summed over the user's sites) |
| `conversion_summary_by_site(db, site_ids, *, since)` | Site | Map of site id → conversions, attributed conversions, total value cents, attributed revenue cents | `routers/dashboard.py:177-196`, `routers/outcomes.py:222-236`, `services/outcome_digest.py:263-276`, `agents/campaign_planner.py:203-211` and `services/campaign_benchmark.py:186-192` (the count only) |
| `pending_drafts_count(db, user_id)` | **User** | Integer | `routers/ai.py:105-111`, `routers/ai.py:138-144`, `agents/workspace_tools.py:277-284`, `services/daily_digest.py:314-320` |

Rules for the module:

- **Site-scoped functions** take an explicit list of site ids. An empty list returns an empty map without querying. There is no "all sites" form.
- **`pending_drafts_count` is user-scoped, not site-scoped** (`Draft.user_id == user_id`, no site column in the predicate). It takes exactly one user id and has no "all users" form. Its isolation is by user, and the tenant gate has a user-isolation case for it (E1).
- Together these two rules are the structural half of AC-11: no shared function can be called without naming whose data it wants. **Authorization stays at the callers** (`accessible_sites`, `verify_site_access`, the authenticated `user`); the metrics module never decides who may see a site or a user.
- `metrics.py` does not import `usage_limits.py`, any router, any `agents/*` module, `services/team.py`, `services/reengagement.py` or `services/campaign_benchmark.py` (avoids cycles); callers pass `since`.
- **Result rows are read by position.** The two grouped functions call `(await db.execute(stmt)).all()` and unpack each row positionally (`for site_id, n in rows`), never by attribute name and never through `.mappings()`, `.scalars()` or `.one()`. `pending_drafts_count` reads `.scalar() or 0`, as all four copies do today. Reason: the mocked-session unit tests script plain tuples and bare scalars (`tests/unit/test_reengagement.py:449-472`, `tests/unit/test_candidate_call_sites.py:118-128`).
- The conversion function returns the superset of the three copies' columns (`outcomes.py` needs four, the digest three, the Overview two), so each caller reads only the fields it showed before.
- **Zero-row contract.** Grouped functions **omit** a site that has no rows; every caller defaults a missing site to zero. One consequence is pinned by the snapshot: the Overview's `outcomes` map keeps omitting zero-conversion sites (`dashboard.py:197-203` today), so the response gains no keys.

### D-1b. Every hit of the three query shapes, by `file:function` (closed list, AST census of 13-10-26)

The census is an AST walk over `apps/api/**/*.py` (excluding `migrations/`, `data/`) for three shapes:

- **identified-since:** a `>=` comparison whose left side is `IdentifiedVisitor.resolved_at`;
- **conversions-since:** a `>=` comparison whose left side is `Conversion.occurred_at`;
- **pending-drafts:** an `==` between `Draft.status` and `DraftStatus.pending`.

A hit belongs to its **outermost enclosing function** (`Class.method` for a method; a closure counts under the function that contains it, so `get_pending_drafts_count` counts under `build_ask_tools`). Today: 18 hits. After Step D: 5. The 13 that disappear are the routed copies.

| Shape | `file:function` | Hits today | Hits after Step D | What it is |
|---|---|---|---|---|
| identified-since | `services/usage_limits.py:get_identify_usage` | 1 | 0 | Routed (D-1) |
| identified-since | `routers/dashboard.py:get_overview` | 1 | 0 | Routed (D-1) |
| identified-since | `services/daily_digest.py:_site_day_stats` | 1 | 0 | Routed (D-1) |
| identified-since | `services/reengagement.py:_stage_remind` | 1 | 0 | **Routed in cycle 2** (was a named exception) |
| identified-since | `services/daily_digest.py:_visitor_details` | 1 | 1 | Not a duplicate: a row listing over "identified OR freshly enriched" (`:388-390`) |
| identified-since | `services/outcome_digest.py:_top_visitors_this_week` | 1 | 1 | Not a duplicate: lists the 25 most recent identifications (`:215`) — rows, not a count |
| conversions-since | `routers/dashboard.py:get_overview` | 1 | 0 | Routed (D-1) |
| conversions-since | `routers/outcomes.py:outcomes_report` | **3** | **2** | The totals copy (`:234`) is routed. The per-goal breakdown (`:255`) and the per-campaign distinct converters (`:325`) are different grains and stay |
| conversions-since | `services/outcome_digest.py:_site_week_stats` | 1 | 0 | Routed (D-1) |
| conversions-since | `agents/campaign_planner.py:_measured_stats_note` | 1 | 0 | **Routed in cycle 2** (was a named exception) |
| conversions-since | `services/campaign_benchmark.py:_site_period_stats` | 1 | 0 | **Routed in cycle 2** (was a named exception) |
| pending-drafts | `routers/ai.py:_seed_context` | 1 | 0 | Routed (D-1) |
| pending-drafts | `routers/ai.py:_build_context` | 1 | 0 | Routed (D-1) |
| pending-drafts | `agents/workspace_tools.py:build_ask_tools` | 1 | 0 | Routed (D-1); the closure `get_pending_drafts_count` |
| pending-drafts | `services/daily_digest.py:_site_actions` | 1 | 0 | Routed (D-1) |
| pending-drafts | `routers/drafts.py:_auto_reject_siblings` | 1 | 1 | Not a duplicate: selects sibling draft rows for one post (`:401-406`) |

`services/metrics.py` is excluded from the scan; after Step D it holds the only other hits. The scan in B5(d) compares the **"after Step D" column as an exact map** with what it finds, so the count of 2 in `outcomes_report` is checked (a 3 means the totals copy is back), an entry that matches nothing fails, and a hit in a function not in the table fails. The executor does not edit the map; a mismatch that is not one of the 13 routed copies is a stop and a return to PLAN.

**The three copies cycle 1 left as named exceptions — each was read on 13-10-26 and each is routed.**

| Copy | Path taken | Why the value is identical | How it is proven |
|---|---|---|---|
| `services/reengagement.py:_stage_remind` (`:323-335`) — "identified while you were away", shown to the owner in the reminder email | **Routed.** `identified_count = sum(identified_since_by_site(db, site_ids, since=since, population="all_resolved").values())` | Today's query counts `IdentifiedVisitor` rows with `site_id IN site_ids` and `resolved_at >= since`, with no population filter. The shared function counts the same rows grouped by site; the sum of the groups is the ungrouped count. `site_ids` is never empty here (`:313-314` skips the user first) | Before and after: the reminder test in the snapshot file (A5b) pins the count handed to the email. `tests/unit/test_reengagement.py` (three scripted results re-shaped, assertions unchanged) joins G2-4. Scan (d). An equality case in `test_metrics_shared_functions.py` (D1) |
| `agents/campaign_planner.py:_measured_stats_note` (`:203-211`) — conversion count written into the campaign-planning prompt | **Routed.** The count is `conversion_summary_by_site(db, [site_id], since=cutoff)`'s `conversions` for that site, 0 when the site is missing from the map | Today: `len()` of the `Conversion.id` rows with `site_id == site_id` and `occurred_at >= cutoff`. The shared function's `conversions` is `count(*)` over the same rows. Same integer | Before and after: the snapshot calls the function with `campaign_benchmark_enabled` patched on for that one call and pins the sentence it returns (A3). Scan (d). `tests/integration/test_campaign_create_from_segment.py` joins G2-6 |
| `services/campaign_benchmark.py:_site_period_stats` (`:186-192`) — conversion count in the weekly benchmark job | **Routed.** Same call; the result feeds `summarize(rows, channel="email", conversions=<count>)` unchanged | Same as the row above | Before and after: the snapshot calls `_site_period_stats` with two cutoffs and pins `.conversions` for each (A3). Scan (d). `tests/integration/test_campaign_benchmark_job.py` joins G2-6; `tests/unit/test_campaign_benchmark.py` is already in G2-4 |

No copy was found to differ from the shared definition, and none could not be routed safely, so **no named exception to AC-10 remains** and nothing here needs the founder's acceptance. The reason given earlier in the umbrella for leaving them ("each would move a value") was wrong for all three; the umbrella's erratum E9 is corrected. The two X-3 counts are a different matter: they are different calculations (no human-only filter), not copies, and stay registered under their own names.

Note on the current contract: its execute instruction E-9 ("do not touch `reengagement.py`, `campaign_benchmark.py`, `campaign_planner.py:203-211`") was written before this routing. The contract is BLOCKED and licenses nothing; the next validation rewrites it against this section.

### D-2. Population seam (required by provisional decision D2, but value-neutral here)

`identified_since_by_site` takes a `population` argument with exactly two values in this phase:

| Value | Rows counted | Who passes it in Phase 2 |
|---|---|---|
| `all_resolved` | Every `IdentifiedVisitor` row — including CSV-imported contacts and agent-origin leads | Budget meter (`usage_limits.py`), Overview |
| `exclude_agent_origin` | Rows whose `source_agent_visit_id` is null | Daily digest (its filter today, `daily_digest.py:284`) |

`services/usage_limits.py` gains one small function, `budget_population()`, returning `all_resolved`. It is the single place that says which population the meter uses. **Phase 3 owns its body** (declared extension point) and adds a third population there. Phase 2 must reproduce today's populations exactly; it adds no third value.

### D-3. Overview family — one batched query

`routers/visitors_helpers.py` gains `compute_visitor_stat_counts_by_site(db, sites)` where `sites` is a list of `(site_id, url)` pairs: the six conditional aggregates of `:174-217` grouped by `Visitor.site_id` (the shape already at `dashboard.py:96-141`), plus the grouped `could_enrich_more` query (`dashboard.py:145-155`). It computes the all-US ids and the first-win boost ids itself, once.

- `_compute_visitor_stat_counts(db, site_id)` (`:157-239`) becomes a thin wrapper: it keeps its `Site.url` lookup (`:166-169`), calls the batched function with one pair, and returns the same dict keys. **For an unknown site id** the url lookup returns `None`; the wrapper passes `(site_id, None)` and returns an all-zero dict, as today.
- **Single-site query count stays four** (url, first-win boost, stats, enrich). The first-win boost query is not issued twice.
- `routers/dashboard.py`: the visitor and enrich queries (`:95-155`) are replaced by one call. Lines `:82-85` (`all_us_ids`, `boost_ids`) become duplicates of what the helper computes and are removed. The BYOK map at `:87-92` stays (Phase 3's region reads it). Overview query count stays fixed regardless of the number of sites.

### D-4. Shared "identified" predicate across both families

Both families call `identified_filter()` / `candidate_filter()` / `high_intent_filter()` / `enriched_filter()` from `apps/api/definitions/predicates.py` (created in Phase 1). Phase 1 delivers those definitions; this phase delivers the routing. They keep differing by name, human-only filter and window.

| Site (line numbers as of 13-10-26) | Today | After |
|---|---|---|
| `services/kpi.py:55,60,67-68,76-77` | inline status and score comparisons | the three predicates |
| `services/timeseries.py:50,54,57-58` | inline, inside `case()` | predicates inside the same `case()` (keep `case`-sum; the comment at `:49` explains why) |
| `routers/dashboard.py:102,109` | inline | removed with the query (D-3) |
| `routers/visitors_helpers.py:179,186` | inline | predicates |
| `services/kpi.py:61` | inline `enrichment_status == "enriched"` | `enriched_filter()` |
| `routers/visitors_helpers.py:189,194` | inline, twice; the second sits inside `and_(…, Visitor.segmented == False)` | `enriched_filter()` in both; the `segmented` half is unchanged |
| `routers/dashboard.py:112,117` | inline, twice | removed with the query (D-3) |
| `services/identity_resolver.py:487` | inline, in the fingerprint-origin lookup | `identified_filter()` |
| `agents/campaign_planner.py:146` | `p.get("identity_status") != "identified"` on a dict | `not is_verified_identity(...)` (Python-value helper) |

- `high_intent_filter()` is the score half only. Every current site is `identified AND intent >= HIGH_INTENT` (`kpi.py:66-69`, `:74-78`, `timeseries.py:55-62`) — keep both halves.
- `tests/unit/test_candidate_call_sites.py:91-106` asserts the compiled trend SQL still contains the literals `'candidate'` and `'identified'`; the predicates compile to the same literals.
- Other `identity_status ==` hits (`"anonymous"`, `"merged"`, `"unresolvable"`, `"candidate"` in control flow) are state-machine branches, not the "identified" predicate, and are out of scope. The scan in B5(a) matches the literal `"identified"` only, so it needs no allow-list for them.
- ***enriched*: five of nine inline sites are routed here; four are a named residual.** `enriched_filter()` compiles to the same expression as the inline text, so routing moves no number; the snapshot covers all three surfaces (Overview `enriched` and `enriched_unsegmented`, per-site stats, KPI `enriched` — fixture rows `r10`, `r10b`). The four sites outside this phase's regions stay inline: `routers/segments.py:trigger_segmentation` (`:77`), `tasks/segmentation_tasks.py:_check_triggers` (`:42`) and `:_run_segmentation_for_site` (`:62`), `services/segmentation_trigger.py:check_and_trigger_segmentation` (`:65`). Scan B5(a2) allow-lists exactly those four by `file:function` with a count of 1 each, so a fifth inline copy fails. They go into the known-exceptions backlog note (E4) and are already named in Phase 1's residuals note.

### D-5. Metric names and on-screen family labels (AC-8)

- New zero-import file `apps/api/definitions/metric_names.py` (Phase 2-owned): one entry per headline number per family **per grain** — stable key, display label, family, population, window, grain (`total` or `per_day`), and the `"module:function"` that computes it. Three refinements:
  - **Grain.** The KPI strip and the trend chart show the same Family B numbers at two grains: `compute_kpis` returns one 30-day total, `compute_timeseries` one value per day. They are two entries (different function, different grain) that **share one display label**. B5(c) allows that and nothing wider: two entries may share a label only if they compute the same function, or if family, population, window and predicate are equal and they differ in grain alone.
  - **Nested tools.** The assistant's `get_recent_visitors` (`agents/workspace_tools.py:228`) and `get_pending_drafts_count` (`:277`) are closures inside `build_ask_tools` (`:111`) and cannot be resolved as `"module:function"`. Their entries point at the enclosing builder (`apps.api.agents.workspace_tools:build_ask_tools`) and carry a `tool` field with the closure's name.
  - **Named exceptions.** The two X-3 counts each get an entry with `exception: true` and a one-line reason, so the registry is an honest inventory rather than a list of only the tidy ones. D-1b no longer contributes any: its three former exceptions are routed and read the shared functions.
- Family A labels stay as they are ("Visitors", "Identified", …). Family B labels gain the qualifier, default wording **"Identified (30d, all sources)"** and the same suffix for visitors, candidates, enriched and high-intent. Wording is a design choice the founder may adjust at the Phase 2 manual test; the test asserts distinctness, not exact strings.
- Labels render in `apps/web/src/components/kpi-strip.tsx` and `apps/web/src/components/funnel-trend-chart.tsx`. They import label constants from a `METRIC_LABELS` block appended to `apps/web/src/lib/definitions.ts` (declared extension point on a Phase 1 file; append-only).
- **API response keys do not change** (`identified`, `high_intent`, … stay). Only labels change. SPEC AC-9's "renamed keys" allowance is not used.

### D-6. Items the Decision Summary did not place (resolved here, flagged in the umbrella)

| Item | Resolution |
|---|---|
| **AC-14** owned-vs-paid coverage (`routers/costs.py:86-110`) counts usage-log rows | Take the SPEC's "or is renamed" branch: relabel `apps/web/src/app/dashboard/costs/page.tsx:115-123` to say it counts lookups (calls). No calculation change — a visitor-based ratio would change a displayed value. Response keys are already `owned_calls` / `paid_calls` |
| **Monthly plan usage "read through one definition"** (SPEC behavioural outcome, no AC) | Add a scan test: `monthly_identified_count` appears only in `services/billing.py`, `routers/billing.py` and `models/user.py` (where the column is declared). No code change expected; grep on 13-10-26 found exactly those three files |
| **AC-15** digest vs Overview "identified today" | Cannot hold literally without changing a value — see umbrella erratum E7. Phase 2 delivers: both surfaces call the same function; the registry gives them distinct names because window and population differ; a test asserts equal output for equal `(since, population)` |
| **Assistant recent-visitors total** (`get_recent_visitors`, `agents/workspace_tools.py:228-275`) uses its own two-flag exclusion | Left as is (changing it to the human-only predicate would change a number the LLM sees). Registered under its own name; backlog note written. The earlier name `get_top_visitors` was wrong — no such tool exists |

---

## Blast Radius

**Risk class: billing / credits, by effect.** This phase changes no decision rule and no value, but it rewrites `get_identify_usage` (`services/usage_limits.py:92-101`), the only input to `check_identify_budget`, which decides whether a bulk identification may start (`routers/visitors.py:1394`). A wrong count there lets a site identify past its cap or blocks it wrongly. Consequences:

- Minimum tier for the meter path is Hybrid (G2-1, G2-6), never unit-only.
- The snapshot carries the three budget boundary cases: at cap (S1), below cap (S2), full-BYOK owner (S4).
- **A reduced evidence pack is required before the phase is marked ✅ VERIFIED — not before EXECUTE.** Four files with the standard names — `risk-gate.json`, `context-snippets.json`, `verification.json`, `review-decision.json` — in their own directory, `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/harness/phase-2/`. The standard names let `node .claude/skills/vc-risk-evidence-pack/scripts/validate-risk-artifacts.mjs process/general-plans/active/definitions-registry-metrics-layer_10-10-26/harness/phase-2` check them (it reads fixed filenames from one directory); the sub-directory keeps them apart from Phase 3's five files in `harness/`.
  - `risk-gate.json` is written in Step A, before any product edit (A6b): `riskLevel` `"medium"` (no decision rule and no value changes), risk class billing/credits by effect, approver = the founder.
  - No `adversarial-validation.json`: the path is not attack-sensitive, and the before/after snapshot with unedited expected values (G2-13) is the adversarial evidence. The validator only warns about a missing adversarial file at `riskLevel` `"high"`.
  - The founder's decision goes in `review-decision.json`. **It is a human step between Phase 2's EVL and Phase 3's EXECUTE** (Phase 3 needs Phase 2 ✅ VERIFIED). The umbrella lists it as a hard stop so it is not a hidden one.

No schema, no flag, no API key change.

**Created (9 + evidence pack):**

- `apps/api/services/metrics.py`
- `apps/api/definitions/metric_names.py`
- `tests/integration/test_metrics_value_snapshot.py`
- `tests/integration/test_metrics_tenant_isolation.py`
- `tests/unit/test_metrics_single_definition.py`
- `tests/integration/test_metrics_shared_functions.py` (written at Step D; holds the assertions that need `services/metrics.py` to exist, so the snapshot file is never edited after its checkpoint)
- `process/general-plans/backlog/assistant-recent-visitors-population_NOTE_12-10-26.md`
- `process/general-plans/backlog/metrics-layer-known-exceptions_NOTE_13-10-26.md` (X-1 `/stats` candidates, X-2 window edge, X-3 two unfiltered counts, the four *enriched* call sites no phase routes)
- `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-2-value-snapshot-baseline_REF_12-10-26.md` (recorded pre-change values, membership matrix, `PHASE2_BASE_SHA` for the reader)
- the four `harness/phase-2/*.json` files above

**Modified (17), by region:**

| File | Region owned by Phase 2 |
|---|---|
| `apps/api/services/usage_limits.py` | `:92-101` (`get_identify_usage` body → delegate) + two new functions inserted directly after it (`identify_usage_by_site`, `budget_population`) |
| `apps/api/routers/visitors_helpers.py` | `:157-239` (+ imports) |
| `apps/api/routers/dashboard.py` | `get_overview` from its docstring (`:61`) through `:203`: docstring `:61-72`, `:82-85`, `:93`, and the four queries `:95-203`; + imports `:1-54`. The BYOK map `:87-92` is read-only here. `:205-232` is Phase 3's |
| `apps/api/services/kpi.py` | `:43-98` (includes the *enriched* comparison at `:61`) |
| `apps/api/services/timeseries.py` | `:42-74` (+ imports) |
| `apps/api/services/identity_resolver.py` | `:487` only (+ one import) |
| `apps/api/agents/campaign_planner.py` | `:146` (+ one import) and, in `_measured_stats_note`, the conversion count `:203-211` (the function-local `Conversion` import at `:179` goes if nothing else in the function uses it). Nothing else in the file |
| `apps/api/services/reengagement.py` | `_stage_remind`: the identified count `:323-335` only (+ one import). The `new_visitor_count` query at `:336-348` is not touched |
| `apps/api/services/campaign_benchmark.py` | `_site_period_stats`: the conversion count `:186-193` only (+ imports; the module-level `Conversion` import at `:49` goes if nothing else uses it) |
| `apps/api/agents/workspace_tools.py` | `:277-284` only (+ one import). `:228-275` is not edited |
| `apps/api/routers/ai.py` | `:105-111`, `:138-144` |
| `apps/api/routers/outcomes.py` | `:222-245` (the totals query and the reader that unpacks it) |
| `apps/api/services/outcome_digest.py` | `:263-283` (the conversion query and the reader that unpacks it) |
| `apps/api/services/daily_digest.py` | `:277-287` (identified count) and `:314-320` (pending drafts) |
| `apps/web/src/components/kpi-strip.tsx` | Label strings only |
| `apps/web/src/components/funnel-trend-chart.tsx` | Label strings only |
| `apps/web/src/app/dashboard/costs/page.tsx` | `:115-123` label only |

`dashboard.py:93` (`today = await _today_start()`) has no reader left once `:157-168` is replaced by `identify_usage_by_site`, which computes its own day start. It is removed, together with the `_today_start` import if nothing else in the file uses it.

**Extension point on a Phase 1 file:** `apps/web/src/lib/definitions.ts` — append-only `METRIC_LABELS` block. `tests/unit/test_definitions_frontend_drift.py` gains one test for it (append-only).

**Extended existing tests:**

- `tests/integration/test_costs.py` (Step E3). `tests/integration/test_dashboard_overview.py` and `tests/integration/test_timeseries_endpoint.py` are **run unchanged** in G2-5; earlier text listed them as extended, but no step extends them and none is needed (the snapshot carries the new assertions).
- `tests/unit/test_reengagement.py` — **only** three scripted results, the identified-count entries at `:507`, `:525` and `:551` (`0` → `[]`, `13` → `[("site-1", 13)]`, `5` → `[("site-1", 5)]`). `_ScriptedSession` (`:449-472`) turns a list into `.all()` and a bare number into `.scalar()`, and the shared function reads `.all()`. No assertion changes.
- `tests/unit/test_candidate_call_sites.py` — **only** the mock's result shape in `TestVisitorStatCounts` (`:118-128`). Today it scripts `scalar_one_or_none()` (url), `.one()` (stats row) and `.scalar()` (enrich count); the wrapper over a grouped query reads `.all()`. The two assertions at `:132-133` (`identified == 5`, `candidates == 4`) stay byte-identical. No other test in that file is touched.

**Hard-forbidden in this phase:** `apps/api/services/identity_classification.py`; `apps/api/config.py`; `apps/api/routers/visitors.py` (including the `/stats` candidates bug, X-1); `apps/api/routers/sites.py` and `apps/api/services/segmentation_trigger.py` (X-3, and one of the four *enriched* residual sites); `apps/api/routers/segments.py` and `apps/api/tasks/segmentation_tasks.py` (the other three); `reengagement.py`, `campaign_benchmark.py` and `campaign_planner.py` outside the regions in the table above; `usage_limits.py` outside the region above (in particular `:69-89` and `:116-138`); `visitors_helpers.py:242-313`; `dashboard.py:205-232`; `identity_resolver.py:156-167` and `:634-636`; all migrations.

---

## Touchpoints

- Read-only: `apps/api/definitions/*` (Phase 1), `apps/api/services/agent_visitor_filters.py`, `apps/api/services/contact_importer.py:220-242` (imported contacts are created `identified`, `last_seen=now`, zero pageviews), `apps/api/models/visitor.py:28-29` (`first_seen` / `last_seen` are NOT NULL), `:257` (`resolved_at` defaults to now), `apps/api/services/team.py:80` (`accessible_sites`), `apps/api/dependencies.py:32` (`verify_site_access`), `apps/api/models/outcome.py:38,91-127` (`ConversionGoal`, `Conversion`, unique `dedupe_key`), `apps/api/models/draft.py:27-42` (`type`, `platform`, `ai_content`), `apps/api/services/resolution_eligibility.py`, `tests/conftest.py`.
- Written: the files in Blast Radius.
- Context: `process/context/all-context.md`, `process/context/tests/all-tests.md`.

## Public Contracts

- **Unchanged:** every REST path and response key; every displayed value, including the three known disagreements X-1 to X-3 (proven by G2-1); the Overview `outcomes` key set; tenant scoping; `_compute_visitor_stat_counts` name, signature and return keys (imported by `routers/visitors.py`, `agents/workspace_tools.py:53`, `services/daily_digest.py:313` and tests); `get_identify_usage`, `check_identify_budget` signatures and results; the count in the re-engagement reminder email; the conversion count in the planner note and in the weekly benchmark.
- **Two existing unit tests need their mocks re-shaped** (`tests/unit/test_candidate_call_sites.py:118-128`; `tests/unit/test_reengagement.py:507,525,551`); their assertions do not change. Earlier wording that tests importing the function are unaffected was wrong.
- **Changed (visible):** Family B labels on the KPI strip and trend chart; the costs page coverage label.
- **New internal contract:** `services/metrics.py` functions (D-1); `budget_population()` (D-2).

---

## Implementation Checklist

### Step A — Value snapshot FIRST (no product file may be edited before the Step A checkpoint commit exists)

- [x] A1. Run `git status --short -- apps/api tests apps/web/src`. **If it prints any line from other work, stop and report BLOCKED** — not only for Blast Radius files: the snapshot measures files this phase never edits (Entry Gate). Do not stash, checkout or reset. Re-anchor every edit target by function name. Note `git rev-parse HEAD` in the baseline REF as `PHASE2_BASE_SHA` (for the reader; no gate command reads it).
- [x] A2. Write `tests/integration/test_metrics_value_snapshot.py` (marker `integration`), with the fixture builder as a module-level helper (Phase 3 reuses it). The file holds three test functions. Each runs on a fresh schema (the `test_engine` fixture drops and recreates every table per test, `tests/conftest.py:81-139`): the main snapshot (A2–A4), the statement counts (A5), and the reminder count (A5b).

  **Clock rules — no expected integer may depend on when the test runs.** Neither `freezegun` nor `time-machine` is installed, and adding a dependency is out of scope, so the fixture is clock-independent by construction:

  1. **Midnight guard.** The builder reads the clock once: `now = datetime.now(timezone.utc).replace(tzinfo=None)`. If fewer than 300 seconds remain before the next UTC midnight, it awaits `asyncio.sleep` until one second past midnight and reads `now` again. Worst case the test waits five minutes. It never skips and never fails for this reason.
  2. **Named instants, all derived from that one `now`.** `T0` is 00:00:00 UTC of `now`'s date. Every fixture timestamp is one of these:

     | Name | Value | Why it holds at any time of day |
     |---|---|---|
     | `NOW` | `now` | Always today; inside every trailing window |
     | `YEST`, `YEST2` | `T0 - 1 second`, `T0 - 2 seconds` | Always yesterday; always inside a trailing 24 hours |
     | `D2`, `D3`, `D10`, `D31` | `now` minus 2, 3, 10, 31 days | At least one full day away from every window edge in use (24 hours, 7 days, 30 days) |
     | `EDGE_IN` | `T0 - 29 days + 12 hours` | Noon of the first date the trend chart draws |
     | `EDGE_GAP` | `T0 - 29 days - 1 second` | 23:59:59 of the day before the chart's first date. Inside the KPI's `now - 30 days` window for as long as the KPI is computed on the same UTC day as `now` — which rules 1 and 4 guarantee |

     No row uses any other instant. There is no "midpoint" row and no `now - 1 hour` row.
  3. **Every timestamp a measured query reads is set explicitly on every row,** including the columns that have a database default: `Visitor.first_seen`, `Visitor.last_seen`, `IdentifiedVisitor.resolved_at`, `EnrichmentProfile.enriched_at` (`models/enrichment.py:64`), `Conversion.occurred_at`, `CampaignTouchpoint.sent_at`. A database default is evaluated by the server, on the server's clock and time zone; the fixture never relies on one. `first_seen` equals `last_seen` on every `Visitor` row unless the table says otherwise.
  4. **Collect, check the clock, then assert.** The test calls every measured code path first and stores the results. Functions that take their window as an argument get it from the named instants: `_site_day_stats(db, site_id, NOW - 24 hours, damping_enabled=…)`, `_site_week_stats(db, site_id, NOW - 7 days)`, `_site_period_stats(db, site_id, cutoff)`. Then the test reads the clock again. If the UTC date differs from `now`'s, or more than 150 seconds have passed, it calls `pytest.fail("clock guard: …")`. Only after that does it compare anything with a literal. A clock problem is therefore always reported as a clock problem, never as a wrong number.

  **Other rules for every row:**
  - real columns only: `Site(site_id, user_id, name, url, daily_resolution_budget)` (there is no `domain`); `Visitor(site_id, visitor_id, first_seen, last_seen, total_pageviews, intent_score, identity_status, …)`; `IdentifiedVisitor(site_id, visitor_id, resolution_provider, resolved_at, source_agent_visit_id)` — one row per `(site_id, visitor_id)`, no `first_seen` / `last_seen` / `provider`; `EnrichmentProfile(site_id, visitor_id, enrichment_completeness, enriched_at)` — one per `(site_id, visitor_id)`; `Conversion` needs a `ConversionGoal` row (`site_id`, `name`, `pattern`) and `visitor_id`, a **unique `dedupe_key`**, `occurred_at`, `attribution` (`"campaign"` or `"organic"` — the only two values the code writes, `services/conversion_tracker.py:205,223`), `value_cents`; `Draft` needs `user_id`, `type`, `platform`, `ai_content`, `status`; `User(id, email)`; `AgentHandoffLink(site_id, visitor_id, agent_fetch_event_id, confidence, delta_seconds)` — `agent_fetch_event_id` is a plain unique UUID, not a foreign key (`models/agent_handoff_link.py:52-54`), and `confidence` is `"high"`; `UserApiKey(user_id, provider, encrypted_key, key_hint, is_valid=True)` — a full-BYOK owner needs one valid row for **each** of the six names in `usage_limits.BYOK_REQUIRED_PROVIDERS`; `Campaign(site_id, name, status, plan)` and `CampaignTouchpoint(campaign_id, visitor_id, channel, touchpoint_order, status, content, sent_at, opened_at, clicked_at)` (shape precedent: `tests/integration/test_campaign_benchmark_job.py:60-110`). The import provider string comes from `contact_importer.IMPORT_PROVIDER`;
  - **visitor ids are unique across all fixture sites** (`compute_kpis` matches drafts by visitor id alone, `kpi.py:79-88`);
  - defaults for every `Visitor` row unless the table says otherwise: `enrichment_status` `"pending"`, `segmented` false, `do_not_resolve` false, every flag false, `ai_source` NULL, `country_code` NULL;
  - `monkeypatch` `settings.first_win_boost_count` to `5`, `settings.resolve_all_us_domains` to `"s1-snapshot.example"` and `settings.default_daily_resolution_budget` to `50` inside the test, so a developer's environment cannot change the expected integers. `settings.campaign_benchmark_enabled` is patched to true **only** inside a `with monkeypatch.context()` block around the one `_measured_stats_note` call.

  **Fixture: three users, four sites.**

  | Site | Owner | `url` | `daily_resolution_budget` | Role |
  |---|---|---|---|---|
  | S1 | user 1 | `https://s1-snapshot.example` | 5 | The all-US site. 14 `IdentifiedVisitor` rows, so it is **outside** the first-win boost. At its cap |
  | S2 | user 1 | `https://s2-snapshot.example` | 50 | Not all-US. 2 `IdentifiedVisitor` rows, so it is **inside** the boost. Below its cap. No conversions |
  | S3 | user 2 | `https://s3-snapshot.example` | 50 | The other tenant: non-zero on every metric, never in user 1's numbers |
  | S4 | user 3 (full BYOK: six valid `UserApiKey` rows) | `https://s4-snapshot.example` | 1 | BYOK boundary. The BYOK owner is a third user because BYOK belongs to the owner, not the site |

  **S1 rows** (every id is prefixed `s1-` in the test; "IV" = an `IdentifiedVisitor` row as *provider, resolved_at*):

  | # | `Visitor` row: status, intent, `last_seen`, pageviews, other | IV | Purpose |
  |---|---|---|---|
  | `r1` | anonymous, 10, `D2`, 1, country `DE` | — | Below the floor and not US: not eligible |
  | `r1us` | anonymous, 10, `D2`, 1, country `US` | — | Eligible **only** through the all-US rule (S1 is all-US and outside the boost). A regression in the all-US computation that D-3 moves changes `eligible_for_resolution` |
  | `r2` | anonymous, 25, `D2`, 2, `DE` | — | Eligible by intent |
  | `r3` | identified, 45, `NOW`, 5; **`first_seen` = `D10`** | `rb2b`, `NOW` | Identified, high-intent, identified today, latest trend bucket; not a "new visitor" for the digest |
  | `r4` | identified, 30, `EDGE_IN`, 1 | `rb2b`, `EDGE_IN` | Inside the KPI window and the chart's first bucket |
  | `r4b` | identified, 30, `EDGE_GAP`, 1 | `rb2b`, `EDGE_GAP` | X-2: counted by the KPI, absent from the series |
  | `r5` | identified, 80, `D31`, 1 | `rb2b`, `D31` | Outside the 30-day window; still all-time; still in the unwindowed `hi_vids` set (`kpi.py:74-78`) |
  | `r6` | candidate, 50, `D3`, 3 | `rb2b`, `NOW` | Candidate is its own count; counts in identified-today; X-1 |
  | `r7` | identified, 0, `D3`, 0, `is_agent_derived` true | `rb2b`, `NOW`, `source_agent_visit_id` set | Excluded from Family A, included in Family B; excluded only from the digest population. Has an `EnrichmentProfile` at completeness 0.4, `enriched_at` `D3` (`could_enrich_more` is not human-filtered) |
  | `r8` | anonymous, 60, `D3`, 4, `DE`, `is_abuse_flagged` true | — | Pins today's treatment: counted and eligible |
  | `r8b` | identified, 30, `D3`, 1, `is_abuse_flagged` true | `rb2b`, `NOW`, `is_abuse_flagged` true | The meter counts it |
  | `r9` | identified, 0, `NOW`, **0**, `is_imported_contact` true | `IMPORT_PROVIDER`, `NOW` | Phantom import: excluded from Family A, included in Family B and in identified-today |
  | `r9p` | identified, 0, `D3`, **0**, `is_imported_contact` true | `IMPORT_PROVIDER`, `D3` | Phantom import **with** a merged child: included in Family A (`agent_visitor_filters.py:44-66`) |
  | `r9c` | merged, 30, `D3`, 2, `canonical_visitor_id` = `r9p`'s visitor id | — | The merged child. In totals, in no status bucket |
  | `r10` | identified, 30, `D3`, 2, `enrichment_status` `"enriched"`, `segmented` false | `rb2b`, `D3` | Enriched, enriched-unsegmented. `EnrichmentProfile` at 0.4, `enriched_at` `NOW` (could-enrich-more; digest "enriched") |
  | `r10b` | identified, 30, `D3`, 2, `"enriched"`, `segmented` true | `rb2b`, `D3` | `EnrichmentProfile` at exactly 0.6, `enriched_at` `D3`: both filter boundaries |
  | `r11` | **no `Visitor` row** | `rb2b`, `YEST` | UTC-midnight boundary: not identified-today, inside the digest's 24 hours |
  | `r11b` | **no `Visitor` row** | `rb2b`, `YEST2` | Makes the digest count (6) differ from the meter count (5), so swapping the two is visible |
  | `r15` | anonymous, 50, `D3`, 1, `DE`, `do_not_resolve` **true** | — | The only row exercising `do_not_resolve.is_(False)` |
  | `r16a` | anonymous, 5, `D3`, 1, `DE`, `ai_source` `"chatgpt"` | — | Waiver: AI-referred |
  | `r16b` | anonymous, 5, `D3`, 1, `DE`; one `AgentHandoffLink` row for it | — | Waiver: handoff-linked |
  | `r17u` | unresolvable, 30, `D3`, 1 | — | In totals, in no status bucket |
  | `r17v` | vpn_filtered, 30, `D3`, 1 | — | Same |
  | `r18i` | anonymous, 30, `NOW`, 7, `DE`, `internal_override` `"internal"` | — | The digest's damping branch (`daily_digest.py:258-260`), on and off |
  | `r18f` | anonymous, 30, `D3`, 1, `DE`, `is_bot_suspect`, `is_internal_suspect` and `is_agent_operated` all true | — | Pins that no metric excludes these flags |
  | `r19a` | identified, exactly 40, `D3`, 1 | `rb2b`, `D3` | High-intent boundary |
  | `r19b` | anonymous, exactly 20, `D3`, 1, `DE` | — | Floor boundary |
  | `r20` | anonymous, 30, `NOW`, 3, `DE` | — | A plain new visitor today, so the digest's new-visitor count is non-zero with damping on |

  That is 26 `Visitor` rows and 14 `IdentifiedVisitor` rows on S1. Other S1 rows:

  - **Conversions** (one `ConversionGoal` on S1; `visitor_id` = `r3`; no `campaign_id`): `c1` campaign, `D3`, 5000 cents; `c2` organic, `D3`, 2000; `c3` organic, `D10`, 3000; `c4` campaign, `D31`, 7000. The 7-day, 30-day and all-time windows give 2, 3 and 4.
  - **Campaign:** one `Campaign` on S1 with status `"active"`, and one `CampaignTouchpoint` for `r3` (channel `"email"`, order 1, status `"sent"`, `sent_at` and `opened_at` `D3`, `clicked_at` NULL). It makes the planner note and the outcome digest's send counters non-empty.
  - **Drafts for user 1:** `dA` pending, `visitor_id` = `r3`; `dB` pending, `visitor_id` NULL; `dC` sent, `visitor_id` = `r10`.

  **S2 rows** (prefix `s2-`): `a` anonymous, 5, `D2`, 1, `DE` — eligible **only** through the boost (not US, no AI source, below the floor); `b` identified, 50, `NOW`, 2, IV `rb2b`, `NOW`; `c` candidate, 30, `D3`, 1, IV `rb2b`, `D3`. No conversions, no profiles, no drafts.

  **S3 rows** (prefix `s3-`, user 2): `a` identified, 60, `NOW`, 2, `"enriched"`, `segmented` false, IV `rb2b`, `NOW`, `EnrichmentProfile` at 0.3 with `enriched_at` `NOW`; `b` candidate, 30, `D3`, 1, IV `rb2b`, `D3`; `c` anonymous, 30, `D3`, 1, `DE`. One goal and one campaign-attributed conversion at `D3`, 900 cents. One pending `Draft` for **user 2** with `visitor_id` = `s3-a`.

  **S4 rows** (prefix `s4-`, user 3): `a` identified, 30, `NOW`, 1, IV `rb2b`, `NOW`.
- [x] A3. Before the first run, write the **row-by-metric membership matrix** into the baseline REF and derive each expected integer from it by hand. A value that only matches "whatever the code printed" is not a baseline. Then assert **literal expected integers** for every value on these surfaces, calling the real code paths: `GET /api/v1/dashboard/overview` as user 1 (including the exact `outcomes` key set), `GET /api/v1/visitors/{site_id}/stats`, `compute_kpis`, `compute_timeseries` (every bucket), `_site_day_stats` (damping off and on) and `_site_actions`, `_site_week_stats`, `GET` outcomes report totals for `days=7` and `days=30`, `site_snapshot`, `get_identify_usage`, `check_identify_budget` (S1, S2, S4), the four pending-draft copies, `_measured_stats_note` (S1), and `_site_period_stats` (S1, with `NOW - 7 days` and with `NOW - 30 days`).

  **Planner-derived expected values** — recomputed on 13-10-26 from the real filters after the rows above were fixed (`agent_visitor_filters.py:19-65`, `models/visitor.py:289-318`, `resolution_eligibility.py:45-81,148-170`, `visitors_helpers.py:157-239`, `kpi.py:42-98`, `timeseries.py:20-87`, `daily_digest.py:224-301`, `outcome_digest.py:245-283`, `outcomes.py:220-245`, `usage_limits.py:92-138`). The executor re-derives every one in the matrix. **If the matrix, this table and the G2-0 run do not all agree, stop and return to PLAN — do not pick one.**

  | Surface | Expected |
  |---|---|
  | Overview, S1 | total 24 (26 rows minus `r7`, `r9`); identified 9 (`r3`, `r4`, `r4b`, `r5`, `r8b`, `r9p`, `r10`, `r10b`, `r19a`); candidates 1 (`r6`); enriched 2; enriched-unsegmented 1; could-enrich-more 2 (`r7`, `r10`); eligible-for-resolution 9 (`r1us`, `r2`, `r8`, `r16a`, `r16b`, `r18i`, `r18f`, `r19b`, `r20`; not `r1`, not `r15`); identify-used-today 5; daily limit 5; not BYOK |
  | Overview, S2 | total 3; identified 1; candidates 1; enriched 0; enriched-unsegmented 0; could-enrich-more 0; eligible 1 (`a`, through the boost); used today 1; limit 50 |
  | Overview `outcomes` | key set is exactly {S1}: conversions 3, attributed revenue 5000 cents. S2 has no key. Nothing of S3 or S4 appears anywhere in the response |
  | `/stats`, S1 and S2 | equal to the Overview field for field, **except `candidates`, which is 0** (X-1) |
  | `compute_kpis`, S1 | visitors 25 (26 minus `r5`); identified 10 (Family A's 9, minus `r5`, plus `r7` and `r9`); candidates 1; enriched 2; high-intent 2 (`r3`, `r19a`); acted 2 (`dA`, `dC`); acted-high 1 (`dA`); sent 1 (`dC`); identify rate 0.4; action rate 0.5 |
  | `compute_kpis`, S2 | visitors 3; identified 1; candidates 1; enriched 0; high-intent 1; acted 0; acted-high 0; sent 0 |
  | `compute_timeseries`, S1 (visitors / identified / candidates / high-intent) | today: 4 / 2 / 0 / 1 (`r3`, `r9`, `r18i`, `r20`); today − 2: 3 / 0 / 0 / 0; today − 3: 16 / 6 / 1 / 1; today − 29: 1 / 1 / 0 / 0 (`r4`); the other 26 buckets all zero. Sums: visitors 24, identified 9. `r4b` is in no bucket |
  | Meter | `get_identify_usage`: S1 5 (`r3`, `r6`, `r7`, `r8b`, `r9`), S2 1, S4 1. `check_identify_budget`: S1 not allowed, used 5, limit 5; S2 allowed, used 1, limit 50; S4 (as user 3) allowed, used 1, limit None, BYOK — without the BYOK rows it would be at its cap of 1 |
  | `_site_day_stats`, S1, cutoff `NOW - 24 hours` | damping off: new visitors 2 (`r18i`, `r20`), identified 6 (`r3`, `r6`, `r8b`, `r9`, `r11`, `r11b`; not `r7`), enriched 1 (`r10`), pageviews 15 (5 + 7 + 3). Damping on: new visitors 1, pageviews 8, identified 6, enriched 1 |
  | `_site_week_stats`, S1, cutoff `NOW - 7 days` | sent 1, clicked 0, conversions 2, attributed 1, attributed revenue 5000 |
  | Outcomes report totals, S1 | `days=30`: conversions 3, attributed 1, organic 2, revenue 10000, attributed revenue 5000. `days=7`: 2, 1, 1, 7000, 5000 |
  | `_measured_stats_note`, S1 (flag patched on for the call) | the returned text contains `1 emails sent` and `Conversions recorded in that window: 3.` |
  | `_site_period_stats`, S1 | `.conversions` is 2 with `NOW - 7 days` and 3 with `NOW - 30 days` |
  | Pending drafts | user 1: 2, from each of the four copies. User 2: 1 |
  | `site_snapshot`, S1 | total visitors 24, identified 9, enriched 2, ready to identify 9, enriched-unsegmented 1, segments 0, campaigns: draft 0, active 1, completed 0 |
- [x] A4. Cross-surface assertions inside the same test, each of which is **true on today's code**:
  - Overview per-site numbers equal the per-site stats endpoint for every field **except `candidates`** (X-1): `/stats` candidates is asserted to be literally 0 and the Overview's the real count (AC-7);
  - the trend chart's **latest bucket** `identified` (2) equals the number of fixture rows identified with `last_seen` today (`r3`, `r9`) — SPEC AC-7 says "latest bucket", not the sum;
  - `kpi.identified` (10) equals `sum(trend buckets)` (9) `+ 1`, the `1` being `r4b` (X-2);
  - digest versus meter where window and population coincide: `get_identify_usage(db, S2)` equals `_site_day_stats(db, S2, T0).identified` (both 1 — S2 has no agent-origin row and the cutoff is the meter's own day start). This compares two functions that exist today, and **it is never edited after the checkpoint**. The post-refactor statement — equal `(since, population)` gives equal counts from `identified_since_by_site` — is not added here; it lives in `tests/integration/test_metrics_shared_functions.py`, written at Step D (D1).
- [x] A5. Statement counts, as a **second test function with its own fixture**: user P owns one site, user Q owns three; no team sharing; no BYOK keys. With a `before_cursor_execute` listener on the test engine: (i) `GET /dashboard/overview` as P issues the same number of statements as the same request as Q; (ii) `_compute_visitor_stat_counts` issues exactly four. Both hold on the unmodified tree and must keep holding. Stated limit: `get_overview` runs one BYOK query per **distinct owner** among the accessible sites (`routers/dashboard.py:91-92`), so the count grows by one for each additional owner when sites are shared through a team. That is today's behaviour and this phase does not change it; each request in this test has exactly one owner, so the number is fixed.
- [x] A5b. Reminder count, as a **third test function with its own fixture** — the before/after proof for the copy in `services/reengagement.py:_stage_remind`. It reads no clock: `_stage_remind` takes `now` as an argument, so the test uses one fixed timezone-aware instant `FIXED` (any constant) and derives everything from it. One user: real-looking email, active, not admin, `last_active_at = FIXED - 10 days`, `last_reengagement_sent_at` NULL (both `User` columns are timezone-aware, `models/user.py:73-82`; the visitor tables are naive UTC, so rows there use the naive form of the same instants). Two sites of that user with `pixel_verified` and `tracking_enabled` true. `IdentifiedVisitor` rows resolved at `FIXED - 3 days`: two on the first site, one on the second; plus one at `FIXED - 31 days`. `Visitor` rows on the first site: two with `first_seen = FIXED - 3 days`, one with `first_seen = FIXED - 31 days`. `monkeypatch` `settings.reengagement_remind_after_days` to 7, and wrap `reengagement._reminder_email` so its arguments are recorded while the real function still runs. Call `await reengagement._stage_remind(db, sender, FIXED)` with a fake sender whose `send(**kw)` returns `{"ok": True}` (shape precedent: `_Sender`, `tests/unit/test_reengagement.py:481-496`). Assert: it returns 1, the recorded `identified_count` is **3** and `new_visitor_count` is **2**.
- [x] A6. **Gate G2-0: run the snapshot file on the unmodified tree. All three tests must pass.** Record the expected values, the membership matrix and `PHASE2_BASE_SHA` in `phase-2-value-snapshot-baseline_REF_12-10-26.md`.
- [x] A6b. Write `harness/phase-2/risk-gate.json` (manual-first; schema from `vc-risk-evidence-pack`; `riskLevel` `"medium"`; risk class billing/credits by effect; approver = the founder) — **before any product edit**. It records the risk before the work, not after.
- [x] A7. **Stage boundary — the executor stops here** and reports "Step A green, ready for the checkpoint commit". Sub-agents are read-only on git. The orchestrator spawns `vc-git-manager` for two commits, in this order:
  1. **the checkpoint commit: `tests/integration/test_metrics_value_snapshot.py` and nothing else** (an execution-side commit);
  2. a separate process commit holding the baseline REF and `harness/phase-2/risk-gate.json` (the umbrella keeps process commits apart from execution commits).

  **No hash is recorded anywhere.** G2-11 and G2-13 find the checkpoint from git: it is the commit that added the snapshot file, and its parent is the Phase 2 base. That only works if commit 1 holds that one file. The orchestrator starts the second execute pass (Steps B–E) only after both commits exist.
- [x] A8. If G2-0 cannot be made green because current code disagrees with itself in a way **not** already listed as X-1, X-2 or X-3, or disagrees with the planner-derived table in A3, stop: record the disagreement, return to PLAN. Do not "fix" it inside this phase and do not change an expected value to match.

### Step B — Shared predicate routing

- [x] B1. `services/kpi.py` and `services/timeseries.py` per D-4, including `enriched_filter()` at `kpi.py:61`.
- [x] B2. `routers/visitors_helpers.py:179,186,189,194`, `services/identity_resolver.py:487`, `agents/campaign_planner.py:146` per D-4.
- [x] B3. Run G2-1 (snapshot) and G2-4. Green.
- [x] B4. Write `apps/api/definitions/metric_names.py` per D-5.
- [x] B5. Write `tests/unit/test_metrics_single_definition.py` (marker `unit`; first import `import apps.api.main  # noqa: F401`). Scans (a), (a2) and (d) share one helper: it walks `apps/api/**/*.py` (excluding `migrations/` and `data/`), attributes every hit to its outermost enclosing function as `file:function` (`Class.method` for a method; a closure counts under the function that contains it), and returns a map of `file:function` → hit count. Each scan then asserts that this map **equals** its expected map exactly. So an unlisted hit fails, a wrong count fails, and an expected entry that matches nothing (a stale entry) fails.
  - (a) *identified*: an `==` or `!=` comparison between an `identity_status` attribute and the literal `"identified"`, outside `definitions/` and `services/identity_classification.py`. **Expected map: empty.** Red on the unmodified tree with 8 hits in 5 functions: `routers/dashboard.py:get_overview` 1, `routers/visitors_helpers.py:_compute_visitor_stat_counts` 1, `services/identity_resolver.py:IdentityResolver._check_prior_signals` 1, `services/kpi.py:compute_kpis` 3, `services/timeseries.py:compute_timeseries` 2. Green after C2 (the `get_overview` hit goes with the query). The rule matches the literal `"identified"` only, so the state-machine branches on other status values need no allow-list;
  - (a2) *enriched*: an `==` comparison between an `enrichment_status` attribute and the literal `"enriched"`, outside `definitions/`. **Expected map, exactly:** `routers/segments.py:trigger_segmentation` 1, `tasks/segmentation_tasks.py:_check_triggers` 1, `tasks/segmentation_tasks.py:_run_segmentation_for_site` 1, `services/segmentation_trigger.py:check_and_trigger_segmentation` 1 — the four residual sites (D-4). Red on the unmodified tree with five more hits: `get_overview` 2, `_compute_visitor_stat_counts` 2, `compute_kpis` 1. Green after C2;
  - (b) every `metric_names` entry's `"module:function"` resolves; entries with a `tool` field resolve to the builder and the tool name is found in that builder's source;
  - (c) no two entries share a display label unless they share the computing function, **or** have the same family, population, window and predicate and differ in grain alone (D-5; AC-8). A helper test feeds the rule two fabricated entries that share a label but differ in population and asserts it reports them;
  - (d) **query-shape scan (AC-10)** — the three shapes defined in D-1b, with `services/metrics.py` also excluded. **Expected map = the "Hits after Step D" column of the D-1b table**, five hits: identified-since `services/daily_digest.py:_visitor_details` 1 and `services/outcome_digest.py:_top_visitors_this_week` 1; conversions-since `routers/outcomes.py:outcomes_report` **2**; pending-drafts `routers/drafts.py:_auto_reject_siblings` 1; and nothing else. Red on the unmodified tree, and the difference must be exactly the 13 routed copies: identified-since in `get_identify_usage`, `get_overview`, `_site_day_stats`, `_stage_remind`; conversions-since in `get_overview`, `_site_week_stats`, `_measured_stats_note`, `_site_period_stats`, and a count of 3 instead of 2 in `outcomes_report`; pending-drafts in `_seed_context`, `_build_context`, `build_ask_tools`, `_site_actions`. Green after D5. Keying by function **with a count** is what lets the scan see the totals copy inside `outcomes_report`, which also holds two hits that stay;
  - (e) the monthly-usage reader scan (D-6), allow-list `services/billing.py`, `routers/billing.py`, `models/user.py`.

  Run G2-3 now and record the red output for (a), (a2) and (d). It must match the three red sets above exactly; any other hit is a stop and a return to PLAN. The executor never edits an expected map to make a scan pass.

### Step C — Overview family batched query

- [x] C1. Add `compute_visitor_stat_counts_by_site` to `routers/visitors_helpers.py`; reduce `_compute_visitor_stat_counts` to a wrapper (D-3). Re-shape the mock in `tests/unit/test_candidate_call_sites.py:118-128` (result shape only; assertions unchanged).
- [x] C2. `routers/dashboard.py`: replace `:95-155` with one call; remove `:82-85`; update the docstring (`:61-72`) so the fixed-query-count claim stays true and the "MUST stay identical" sentence says why it now is.
- [x] C3. Run G2-1, G2-4, G2-5. Green, including the A5 query counts. In G2-3, scans (a) and (a2) are now green; (d) is still red until D5.

### Step D — Shared value functions

- [x] D1. Create `services/metrics.py` per D-1 and D-2. Then write `tests/integration/test_metrics_shared_functions.py` (marker `integration`; a **new file**, so the snapshot file is never edited after its checkpoint — G2-13). Explicit timestamps only, by the clock rules of A2. Three cases:
  - (i) **AC-15's proof.** On a site that has one agent-origin `IdentifiedVisitor` row and one ordinary row, both resolved after one fixed `since`: `identified_since_by_site(…, since=since, population="exclude_agent_origin")` gives 1 and `population="all_resolved"` gives 2; and the two callers agree with the shared function when given the same inputs — `_site_day_stats(db, site, since).identified` equals the first, and `get_identify_usage(db, site)` equals the `all_resolved` result for `since` = today's UTC start. Equal `(since, population)` gives equal counts; a swapped population fails;
  - (ii) the sum of the `all_resolved` map over two sites equals a direct `count(*)` with `site_id IN (…)` and the same `since` (the shape `reengagement.py` had);
  - (iii) `conversion_summary_by_site`'s `conversions` for one site equals the number of `Conversion.id` rows selected with the same `site_id` and `since` (the shape the planner note and the benchmark had).
- [x] D2. `usage_limits.py:92-101`: `get_identify_usage` delegates through new `identify_usage_by_site(db, site_ids)`, which calls `identified_since_by_site` with `since` = today's UTC start and `population=budget_population()`, and returns 0 for a site missing from the map. `routers/dashboard.py:157-168` calls `identify_usage_by_site`; remove the now-dead `today` at `:93`.
- [x] D3. `services/daily_digest.py:277-287` calls `identified_since_by_site` with its own `cutoff` and `exclude_agent_origin`.
- [x] D4. Conversion summary: `routers/dashboard.py:177-203`, `routers/outcomes.py:222-245`, `services/outcome_digest.py:263-283` call `conversion_summary_by_site`; each reader defaults a missing site to zeros, and the Overview keeps omitting zero-conversion sites from `outcomes`. Remove the function-local imports at `dashboard.py:173-175` if no longer needed.
- [x] D4b. Before editing either file, read `tests/unit/test_campaign_benchmark.py`: it asserts on the **source text** of `campaign_benchmark.py` (`:221-228`) and of `routers/outcomes.py` (`:181-197`, including that `conv_rows` and `func.count(func.distinct(Conversion.visitor_id))` are still there — both are outside this phase's region of `outcomes.py`). Then: `agents/campaign_planner.py:203-211` and `services/campaign_benchmark.py:186-193` take their conversion count from `conversion_summary_by_site(db, [site_id], since=cutoff)` (a site missing from the map is 0). Remove an import only if nothing else in the file uses it.
- [x] D4c. `services/reengagement.py:323-335`: `identified_count = sum(identified_since_by_site(db, site_ids, since=since, population="all_resolved").values())`. The `new_visitor_count` query below it is not touched. Re-shape the three scripted results in `tests/unit/test_reengagement.py` (`:507`, `:525`, `:551`) as listed in Blast Radius; change no assertion.
- [x] D5. Pending drafts: `routers/ai.py:105-111`, `:138-144`, `agents/workspace_tools.py:277-284`, `services/daily_digest.py:314-320` call `pending_drafts_count`. Do not touch `workspace_tools.py:228-275`.
- [x] D6. Run G2-1, G2-2 (the `test_metrics_shared_functions.py` half; the isolation file does not exist until E1), G2-3, G2-4, G2-6. Green — G2-3 fully, scan (d) included.

### Step E — Tenant isolation, labels, close

- [x] E1. Write `tests/integration/test_metrics_tenant_isolation.py`. **Both tenants hold distinct, non-zero values for every shared metric** (a test where the other tenant is empty passes vacuously). Cases:
  - each site-scoped function called with only site A's id returns A's exact value and no entry for site B; an empty list returns an empty map and issues no statement;
  - **user isolation:** `pending_drafts_count(db, user_A.id)` returns A's count while user B holds a different non-zero count, and the reverse;
  - **HTTP, as user B (an ordinary, non-admin user) asking about user A's site.** Routes as read from the router decorators on 13-10-26 (the inner-loop RESEARCH step re-reads them), with the expected status for each:

    | Request | Foreign site id | Unknown site id |
    |---|---|---|
    | `GET /api/v1/visitors/{site_id}/stats` | 404 | 404 |
    | `GET /api/v1/sites/{site_id}/kpis` | 404 | 404 |
    | `GET /api/v1/sites/{site_id}/timeseries` | 404 | 404 |
    | `GET /api/v1/outcomes/{site_id}/report` | 404 | 404 |
    | `POST /api/v1/ai/ask` with `site_id` in the body | 404 — `verify_site_access` raises before any prompt is built (`routers/ai.py:166`) | 404 |
    | `GET /api/v1/dashboard/overview` | 200, and site A appears in none of `sites`, `stats`, `outcomes` | — |
    | `GET /api/v1/costs/{site_id}/summary` as user B | **403** — the endpoint depends on `require_admin` (`routers/costs.py:41`), which rejects a non-admin before the site check runs. Asserted as 403 with none of site A's numbers in the body. This is the admin gate, not a tenant leak, and it is the one place the "404, never 403" rule does not apply | 403 |
    | The same costs request as user C, **an admin with no access to site A** | 404 — admins get no site-access bypass (`dependencies.py` `verify_site_access`) | 404 |

    In every 404 and 403 case the body contains none of site A's counts.
  - **the assistant's tools** (called directly from `build_ask_tools(db, user_B)`, not through `/ai/ask`): the site-stats tool and `get_recent_visitors` given site A's id return the "site not found" data shape (`agents/workspace_tools.py:90-108`, `:231-233`), never counts;
  - a team-member case (site shared through `accessible_sites`) still sees the shared site.
- [x] E2. Frontend labels: `kpi-strip.tsx`, `funnel-trend-chart.tsx`, `costs/page.tsx`, the `METRIC_LABELS` block in `definitions.ts`, and one appended test in `test_definitions_frontend_drift.py` pairing the labels with `metric_names.py`.
- [x] E3. Extend `tests/integration/test_costs.py`: one visitor with several provider calls; assert the count is of calls and the label source says so (AC-14).
- [x] E4. Write the two backlog notes: the assistant's `get_recent_visitors` population; and `metrics-layer-known-exceptions_NOTE_13-10-26.md` covering X-1 (`/stats` candidates always 0 — the fix is a one-line value change to a user-visible endpoint and needs the founder), X-2 (the KPI window edge), X-3 (the two unfiltered counts), and the four *enriched* call sites no phase routes (`routers/segments.py:77`, `tasks/segmentation_tasks.py:42,62`, `services/segmentation_trigger.py:65`). It no longer lists any D-1b exception: all three are routed.
- [x] E5. Run G2-1 to G2-13. Compare full lanes with the Phase 1 closing baseline.
- [ ] E6. Complete the reduced evidence pack in `harness/phase-2/` (`context-snippets.json`, `verification.json`; `risk-gate.json` exists since A6b). Run `node .claude/skills/vc-risk-evidence-pack/scripts/validate-risk-artifacts.mjs process/general-plans/active/definitions-registry-metrics-layer_10-10-26/harness/phase-2`. Present `review-decision.json` to the founder; an agent never fills it in. **Do not report the phase verified until the founder's decision is recorded; if it is missing, say so explicitly** — the phase is then 🧪 TESTING, not ✅ VERIFIED.
- [x] E7. Phase report with `## Forward Preview` for Phase 3: final names and signatures of `identified_since_by_site`, `identify_usage_by_site`, `budget_population`, the snapshot fixture builder's import path, and the post-Phase-2 line anchors of `usage_limits.py`, `dashboard.py`, `visitors_helpers.py`, `identity_resolver.py`. Report "ready to commit" and stop.

---

## Acceptance Criteria

| SPEC AC | What this phase delivers | proven by | strategy |
|---|---|---|---|
| AC-3 (routing half) | No inline "identified" comparison outside the definition; *enriched* routed at the five sites inside this phase's regions, the other four allow-listed by name as a residual | G2-3 scans (a) and (a2); G2-5 lanes | Fully-Automated |
| AC-7 | Same name → same value across Overview, per-site stats, KPI, trend (latest bucket), assistant snapshot — with X-1 pinned as a known exception | G2-1 cross-surface assertions | Hybrid |
| AC-8 | Two families carry distinct names; no label reused for two calculations | G2-3 (c), G2-8 | Fully-Automated |
| AC-9 | No headline value changes | G2-0 (before) and G2-1 (after) with identical expected integers; G2-13 proves they were not edited | Hybrid |
| AC-10 | One shared definition per headline number per family; all 13 duplicate copies removed — the ten the SPEC and cycle 1 named, plus the three cycle 1 had left as exceptions (D-1b). No named exception remains | G2-3 (d) query-shape scan with exact per-function counts; G2-1 (the three extra copies are in the snapshot: A3, A5b); G2-6 | Fully-Automated |
| AC-11 | Every shared metric is tenant-scoped or user-scoped | G2-2 | Hybrid |
| AC-14 | Coverage label matches its calculation | G2-7 | Hybrid |
| AC-15 (partial) | Digest and Overview share one function; equal for equal window and population | G2-2, `test_metrics_shared_functions.py` case (i) (written at Step D); G2-1's pre-refactor parity on S2 (A4). Literal parity is erratum E7 | Hybrid |
| AC-16 | Outreach guard untouched | G2-11 | Fully-Automated |
| AC-18 | Lanes at or above baseline | G2-9, G2-10 | Fully-Automated / Hybrid |

AC-10 is claimed in full, not "partial": every copy D-1b found was read and found value-identical, so each was routed and none is left as an exception. The X-3 counts are not copies of a shared calculation (they use a different population) and stay registered under their own names. The four *enriched* sites bear on AC-3, not AC-10, and are a named residual with a backlog stub (E4).

Out of this phase: AC-12, AC-13, AC-17's gate half, AC-19 (Phase 3).

---

## Test Gates

Commands run from the repo root. `PIN` stands for this exact inline prefix, written out in full in every Hybrid command an agent runs: `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15"`. This is the throwaway test database; the conftest drops every table in whatever database it is given, so never substitute the dev database (`…/retarget_agent`) or the value in `.env`. Precondition for every Hybrid gate: `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` shows both listeners; no other pytest process is running.

| ID | Command | Tier | What it proves | What it does NOT prove |
|---|---|---|---|---|
| G2-0 | `PIN .venv/bin/python3.11 -m pytest tests/integration/test_metrics_value_snapshot.py -q` on the unmodified tree, before any product edit (Step A) | Hybrid | The fixture's expected values are today's real values, known disagreements included | Nothing about the refactor yet |
| G2-1 | Same command after each of Steps B, C, D | Hybrid | No value moved; same-name parity; query counts unchanged; the reminder, planner-note and benchmark counts unchanged | Populations not in the fixture; production data shapes. A run that trips the clock guard proves nothing and says so ("clock guard"), instead of reporting a wrong number |
| G2-2 | `PIN .venv/bin/python3.11 -m pytest tests/integration/test_metrics_tenant_isolation.py tests/integration/test_metrics_shared_functions.py -q` | Hybrid | Foreign and unknown site ids, and foreign user ids, never leak; the shared functions give equal counts for equal `(since, population)` and match the query shapes they replaced | Authorization bugs in endpoints the test does not call |
| G2-3 | `.venv/bin/python3.11 -m pytest tests/unit/test_metrics_single_definition.py -q` | Fully-Automated | Single definition, distinct names, no inline *identified* predicate, exactly the four listed inline *enriched* sites, per-function hit counts equal to D-1b (no unlisted copy, no stale entry), monthly-usage readers | Runtime equality (G2-1 does); a duplicate written as a raw SQL string, through a model alias, or with `.between()` |
| G2-4 | `.venv/bin/python3.11 -m pytest tests/test_kpi.py tests/unit/test_timeseries.py tests/unit/test_daily_digest.py tests/unit/test_outcome_digest.py tests/unit/test_definitions_registry.py tests/unit/test_candidate_call_sites.py tests/unit/test_agent_company_resolution.py tests/unit/test_fingerprint_fallback.py tests/unit/test_outlier_traffic_damping.py tests/unit/test_campaign_benchmark.py tests/unit/test_reengagement.py -q` | Fully-Automated | Pure-logic and mocked-session lanes that cover the edited lines; Phase 1 registry still green | Real-database paths |
| G2-5 | `PIN .venv/bin/python3.11 -m pytest tests/integration/test_dashboard_overview.py tests/integration/test_timeseries_endpoint.py tests/integration/test_visitor_stats.py tests/integration/test_ai_resolution_priority.py -q` | Hybrid | Overview, per-site stats and trend endpoints unchanged | — |
| G2-6 | `PIN .venv/bin/python3.11 -m pytest tests/integration/test_outcomes_report.py tests/integration/test_outcome_digest.py tests/integration/test_ai_ask.py tests/integration/test_usage_limits.py tests/integration/test_resolution_budget.py tests/integration/test_team_site_access.py tests/integration/test_campaign_benchmark_job.py tests/integration/test_campaign_create_from_segment.py -q` | Hybrid | Callers of the three shared functions unchanged, including the benchmark job and the planner; the attempts gate untouched | The planner note itself (the planner's flag is off in that lane; the snapshot covers the note) |
| G2-7 | `PIN .venv/bin/python3.11 -m pytest tests/integration/test_costs.py -q` | Hybrid | Coverage label and count agree | — |
| G2-8 | `.venv/bin/python3.11 -m pytest tests/unit/test_definitions_frontend_drift.py -q` then `cd apps/web && npm run lint && npm run test && npx tsc --noEmit` | Fully-Automated | Label constants match the registry; web suite, lint and types green | Rendered layout; truncation of the longer Family B labels |
| G2-9 | `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` | Fully-Automated | Unit lane at or above the Phase 1 closing baseline | — |
| G2-10 | `PIN .venv/bin/python3.11 -m pytest tests/ -m integration -q` | Hybrid | Integration lane at or above the Phase 1 closing baseline | Schema is built by `create_all`, not alembic |
| G2-11 | `git diff --exit-code "$(git log --diff-filter=A --format=%H -1 -- tests/integration/test_metrics_value_snapshot.py)~1" -- apps/api/services/identity_classification.py && .venv/bin/python3.11 -m pytest tests/unit/test_agent_origin_exclusion.py tests/unit/test_identity_classification.py -q` | Fully-Automated | Outreach guard file byte-identical and behaving | Semantic changes to the guard made outside that file |
| G2-12 | Founder views Overview, KPI strip, trend chart and costs page on a local site | Agent-Probe / manual | Labels read correctly; numbers look unchanged | Not a substitute for G2-1 |
| G2-13 | `git diff --exit-code "$(git log --diff-filter=A --format=%H -1 -- tests/integration/test_metrics_value_snapshot.py)" -- tests/integration/test_metrics_value_snapshot.py` | Fully-Automated | Nothing in the snapshot file — no expected value, no fixture row, no assertion — changed after the checkpoint commit | That the values were right when first recorded (the membership matrix and the planner-derived table do that) |

G2-11 and G2-13 are self-contained: the checkpoint is the commit that **added** the snapshot file, and its parent is the Phase 2 base. No shell variable has to be set and no hash has to be written down. They rely on A7: the checkpoint commit holds that one file.

**High-risk minimum tier:** the meter path (`get_identify_usage`) is billing/credits by effect; its proof is Hybrid (G2-1, G2-6), and the reduced evidence pack in `harness/phase-2/` is required before ✅ VERIFIED — not before EXECUTE (Blast Radius).

**Known-Gap:** UI render of the new labels under an authenticated Playwright session is blocked by the Clerk auth-harness gap. AC-8 is proven at source level by G2-3 and G2-8, and G2-12 covers the visual check, so no developed behaviour rests on the gap alone.

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| G2-0 value snapshot green on unmodified tree | Hybrid | AC-9 (baseline half) |
| G2-1 value snapshot green after refactor + cross-surface parity + query counts | Hybrid | AC-7, AC-9, AC-15 (partial) |
| G2-2 metric tenant and user isolation; shared-function equality cases | Hybrid | AC-11, AC-15 (partial), AC-10 |
| G2-3 one definition per metric + inline-predicate scans (a), (a2) + query-shape scan with exact counts | Fully-Automated | AC-3, AC-8, AC-10 |
| G2-4 pure-logic and mocked-session lanes | Fully-Automated | AC-18 |
| G2-5 Overview + per-site stats + trend endpoints | Hybrid | AC-3, AC-7 |
| G2-6 callers of shared functions + attempts gate | Hybrid | AC-10, AC-17 |
| G2-7 coverage label vs calculation | Hybrid | AC-14 |
| G2-8 label drift guard + web suite | Fully-Automated | AC-8 |
| G2-9 / G2-10 full lanes | Fully-Automated / Hybrid | AC-18 |
| G2-11 guard file diff + guard tests | Fully-Automated | AC-16 |
| G2-12 founder visual check | Agent-Probe | AC-8 |
| G2-13 expected values unedited since the checkpoint | Fully-Automated | AC-9 (integrity) |

## Test Infra Improvement Notes

- The integration lane builds its schema with `create_all`, never alembic. Irrelevant here (no schema change) but it means the snapshot proves ORM-level behaviour only.
- `ASGITransport` does not run lifespan; nothing in this phase depends on scheduler start-up.
- The snapshot fixture is the natural seed for Phase 3's gate fixtures — keep its builder importable (module-level helper, not inlined in a test function).
- No lane runs on SQLite today; the portability comment at `timeseries.py:49` is historical. Keep the `case()`-sum anyway (`tests/unit/test_candidate_call_sites.py:91-106` depends on the compiled literals).
- Several unit tests script a fixed sequence of `db.execute` results (`test_candidate_call_sites.py:113-133` is one). Any refactor that changes query shape breaks them; grep for `side_effect=[` before changing a query's result accessor.
- No clock-freezing library is installed (`freezegun`, `time-machine`), and this phase adds none. The snapshot is clock-independent by construction instead (A2: midnight guard, named instants, explicit timestamps on every row, collect-then-check-then-assert). If a clock-freezing dependency is ever added, the guard and the up-to-five-minute wait before midnight can go.
- `tests/unit/test_reengagement.py` scripts its session as an ordered queue of results (`_ScriptedSession`, `:449-472`), like `test_candidate_call_sites.py`. Changing a query's result accessor means re-shaping the queue entry.

---

## Exit Gate

```bash
# Value snapshot — identical expected integers before and after
DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_metrics_value_snapshot.py tests/integration/test_metrics_tenant_isolation.py tests/integration/test_metrics_shared_functions.py -q
# Expected: all pass

# Snapshot file unedited since the checkpoint commit (the commit that added it)
git diff --exit-code "$(git log --diff-filter=A --format=%H -1 -- tests/integration/test_metrics_value_snapshot.py)" -- tests/integration/test_metrics_value_snapshot.py
# Expected: exit 0

# Single definition
.venv/bin/python3.11 -m pytest tests/unit/test_metrics_single_definition.py -q
# Expected: all pass
```

- Every checklist item checked; G2-0 to G2-11 and G2-13 green; G2-12 done or scheduled with the founder.
- Reduced evidence pack complete in `harness/phase-2/` and accepted by `validate-risk-artifacts.mjs`; the founder's decision recorded in `review-decision.json`. Until that decision exists the phase is 🧪 TESTING, and Phase 3 may not enter EXECUTE.
- Phase report written with the Forward Preview; execution changes committed by the orchestrator.

**What green proves:** each headline number has one calculation and today's values — including today's three known disagreements — are preserved for the fixture's populations. **What it does not prove:** that the budget gate counts successes (Phase 3), that production data contains no shape the fixture lacks, or that X-1 to X-3 are correct behaviour (they are not; they are frozen, not endorsed).

## Rollback

`git revert` of the Phase 2 execution commit(s). The Step A test-only commit stays — it is valid on the pre-refactor tree by construction. No data, schema or flag involved.

## Blockers That Would Justify BLOCKED Status

- Any file in the blast radius is dirty or untracked from another session at A1 (the expected state on 13-10-26).
- G2-0 cannot go green because current surfaces disagree in a way not listed as X-1 to X-3 (A8).
- A gate goes red because an expected integer is "wrong" after the checkpoint commit. Editing an expected value is a hard stop that returns to PLAN.
- A scan's per-function hit map differs from its expected map in any way other than the red sets listed in B5 (an unlisted hit, a different count, or an expected entry that matches nothing).
- The executor's membership matrix, the planner-derived table in A3 and the G2-0 run do not all agree.
- One of the three copies routed in cycle 2 turns out not to be value-identical when read against the committed tree (D-1b). It is then **not** routed; the plan returns to PLAN-SUPPLEMENT to record it as a named exception, relabel the criterion "AC-10 (partial)" and put the founder's acceptance in the Entry Gate.
- `routers/dashboard.py` importing from `routers/visitors_helpers.py` creates an import cycle that cannot be solved inside this phase's files.
- Phase 1's predicate names differ from what this plan assumes and the difference is not a pure rename.

---

## Execution Record (24-12-26)

Commits: `caec896` snapshot alone, `072be37` baseline REF and risk gate, `5b6af8d` refactor. Expected values unedited.

Deviations:

- **X-4, a fourth disagreement.** After this plan was written, `ddf5f66` made only the budget meter skip `browser_capture` rows. To keep every number, `identified_since_by_site` takes a third population, `exclude_browser_claims`; `budget_population()` returns that one, and the Overview passes `all_resolved`. `identify_usage_by_site` therefore takes `population` as an argument.
- **Labels say "(all sources)", not "(30d, all sources)".** The KPI strip also has a Lifetime period, so a fixed "30d" would be false there. The period switch sits beside the numbers.
- **Scan map re-anchored.** Newer code adds hits that are not copies: `services/account_rollup.py:_rollup` (per company) and three single-draft updates in `services/draft_approval.py` (`_auto_reject_siblings` moved there). The 13 routed copies matched the plan exactly.
- **BYOK needs five keys, not six**, since Proxycurl was removed.

Forward Preview for Phase 3:

- `services/metrics.py`: `identified_since_by_site(db, site_ids, *, since, population) -> dict[str, int]`
- `services/usage_limits.py`: `get_identify_usage` `:93`, `identify_usage_by_site(db, site_ids, *, population)` `:99`, `budget_population()` `:108`, `check_identify_budget` `:141`
- `routers/dashboard.py`: usage map `:92`, per-site loop from `:107`. The Overview does not read `budget_population()` yet (X-4), so Phase 3 has to route it.
- `routers/visitors_helpers.py`: `compute_visitor_stat_counts_by_site` `:174`; `services/identity_resolver.py`: `identified_filter()` `:535`
- Fixture: `tests.integration.test_metrics_value_snapshot` exports `seed_metrics_fixture`, `fixture_instants`, `clock_guard`, `pin_settings`

---

## Phase Loop Progress

Orchestrator reads this before deciding which subagent to spawn next. The canonical 7-step inner loop `R → I → P → PVL → E → EVL → UP` SKIPS SPEC.

- [ ] 1. RESEARCH — research-agent: Phase 1 report read in full; test context loaded; line anchors re-verified; exact route strings for the isolation test recorded
- [ ] 2. INNOVATE — innovate-agent: approach confirmed against the Decision Summary (Axis 2)
- [ ] 3. PLAN-SUPPLEMENT — plan-agent: this plan updated; Inner Loop Refresh Note if sections changed (or "n/a — research clean")
- [ ] 4. PVL — vc-validate-agent: full V1-V7; validate-contract written per `.claude/skills/vc-validate-findings/references/example-validate-output.md`
- [x] 5. EXECUTE — two passes: Step A green, then the orchestrator's test-only commit, then Steps B–E; per-step gates green
- [ ] 6. EVL — vc-tester re-runs the contract gates independently, including G2-13; EVL HANDOFF SUMMARY written
- [ ] 7. UPDATE PROCESS — phase report written, umbrella state updated, commit done

**Validate-contract required before execute.** If step 4 (PVL) is unchecked or `## Validate Contract` reads "(placeholder — vc-validate-agent writes this section before EXECUTE)", the orchestrator must spawn vc-validate-agent first. A partial contract missing Plan updates applied / Execute-agent instructions / Test gates is treated as a placeholder. A contract whose gate is BLOCKED or first-pass CONDITIONAL does not license EXECUTE.

---

## Resume and Execution Handoff

- Selected plan file path: `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-2-metrics-layer_PLAN_12-10-26.md`
- Last completed step: not started. Outer PVL cycle 2 on 13-10-26 returned `Gate: BLOCKED` (3 FAIL N1–N3, 10 CONCERN C1–C10). PVL supplement cycle 2 was applied to the plan body on 13-10-26 (R1–R13 all addressed). The contract below is the cycle-2 contract, left untouched; the next validation rewrites it. Three of its statements are now out of date and must not be followed: execute instruction E-9 (the three copies are routed, D-1b), the "AC-10 (partial)" labels, and the `harness/*-phase2.json` location (now `harness/phase-2/`).
- Validate-contract status: written 13-10-26, BLOCKED (cycle 2); re-validation from V1 pending
- Supporting context loaded at plan time: `process/context/all-context.md`, `process/context/tests/all-tests.md`, the SPEC, the Decision Summary, the Phase 1 plan
- Next step for a fresh agent: wait for Phase 1 ✅ VERIFIED and for the Entry Gate's user action on the dirty and untracked files, then spawn vc-research-agent with the Phase 1 report. EXECUTE starts only after `Gate: PASS` (or an accepted CONDITIONAL) and the user's ENTER EXECUTE MODE with this exact plan path.
- Order rule a resumed executor must not break: **Step A green and committed (by the orchestrator) before any product file is edited; after that commit, `tests/integration/test_metrics_value_snapshot.py` is never edited again — a new assertion goes in another file.**
- Human steps in this phase: none before EXECUTE beyond the Entry Gate's commit/park action; the founder's review decision on `harness/phase-2/` before ✅ VERIFIED.
- Validators: `node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs <this file>` and `node .claude/skills/vc-generate-phase-program/scripts/validate-phase-stub.mjs <this file>`

---

## Validate Contract

Status: PASS
Date: 13-10-26
date: 2026-10-13
generated-by: outer-pvl
supersedes: 2026-10-13 (outer-pvl) — outer PVL cycle 3 has current evidence (re-validation from V1 after supplement cycle 2)
Gate: PASS (no FAILs, no CONCERNs; the three cycle-2 FAILs N1–N3 and the ten concerns C1–C10 are closed in the plan text and against code; eight low-severity notes are carried as execute-agent instructions)

**TL;DR:** The plan is executable. The frozen-numbers test no longer depends on the time of day, the duplicate-copy scan now sees every copy it must prove gone, and nothing edits the frozen test after its checkpoint. Every expected number in the A3 table was recomputed independently from the real filters and the stated fixture rows; all of them agree. The three newly routed copies are value-identical to the shared functions for every input, not only for the fixture. This contract licenses nothing by itself: the Entry Gate (Phase 1 verified, a clean `git status`) and the phase-program inner loop still come first.

This contract replaces the cycle-2 contract. Two notes in the plan body — the last paragraph of D-1b and the "Last completed step" / "Validate-contract status" lines of Resume and Execution Handoff — describe that older contract (BLOCKED, with a stale instruction "E-9"). They do not describe this one. Instructions here are numbered EI-1 to EI-16 so they cannot be confused with it.

Validation method: one agent, sequential — Layer 1 (four dimensions) and Layer 2 (per-step feasibility) were both done by this agent, because no Agent tool exists in this environment. Every finding rests on source read from the working tree on 13-10-26. No test suite, database, alembic, docker or Playwright command was run. Run in this pass: `validate-plan-artifact.mjs` (0 failures, 0 warnings), `validate-phase-stub.mjs` (0 failures), and an independent AST census of the five scan shapes. No feasibility probe was needed: nothing in the plan rests on runtime behaviour that source cannot show, and the first database run (G2-0) has its own stop rule (A8). Loop state read from `results.tsv`: baseline + 2 supplement cycles.

### Parallel strategy
Choice: sequential (two-stage EXECUTE)
Signals: 4/7 — S1 api + web + tests, S4 phase program, S6 meter path (billing/credits by effect), S7 over 30 files; dominant: S6
Agent count: 1 vc-execute-agent (opus) x 2 stages + 1 vc-git-manager (fable) at the Step A checkpoint + 1 vc-tester (opus) for EVL = 4. Cost guard not triggered.
Rationale: Step A must be green and committed before any product edit, and Steps C and D both rewrite `routers/dashboard.py`, so there are no independent slices. Parallel subagents (fire-and-forget, no way to coordinate) and an agent team (named teammates on a shared task list) would both collide on that file; a workflow adds nothing to five ordered steps.

### Plan updates applied
None by this pass (this agent may not edit plan text). The cycle-2 supplement (R1–R13) was verified as applied; no further plan update is required for EXECUTE.

One bookkeeping item for the next plan-agent touch (inner-loop PLAN-SUPPLEMENT), not a validation gap: refresh the two body notes named above so they stop describing the superseded contract.

### Cycle-2 gaps — closed or not (verified in the plan text and in code)

| Gap | Verdict | Evidence |
|---|---|---|
| N1 — snapshot depends on the wall clock | **Closed** | A2 clock rules 1–4. Every fixture instant is one of nine named values derived from one `now`. Checked each against every clock the measured code reads: `kpi.py:44` (`r4b` at `T0 - 29d - 1s` is inside `now' - 30d` for any call made on the same UTC day up to 23:59:59; the 300 s guard plus the 150 s check keep every call at least 150 s before midnight), `timeseries.py:47,85`, `usage_limits.py:34-39`, `dashboard.py:177`, `outcomes.py:220`, `campaign_planner.py:187`. Digest and benchmark functions take their cutoff as an argument and get it from the named instants. Every other row is at least one full day from every window edge. All measured timestamp columns are naive `DateTime` (`models/visitor.py:28-29,257`, `models/enrichment.py:64`, `models/outcome.py`), so `func.date(last_seen)` is not shifted by the session time zone. The two server-default columns a measured query reads (`resolved_at`, `enriched_at`) are set explicitly. Neither `freezegun` nor `time-machine` is importable in `.venv` (checked). The reminder test takes `now` as an argument and reads no clock |
| N2 — copy scan blind to the totals copy in `outcomes_report` | **Closed** | B5(d) compares an exact `file:function → count` map. Census re-run by this pass: 18 hits today (identified-since 6, conversions-since 7, pending-drafts 5), `outcomes_report` 3 at `:234`, `:255`, `:325`; 5 after Step D. Identical to D-1b row for row |
| N3 — A4 edited the snapshot file after the checkpoint | **Closed** | A4's fourth bullet compares two functions that exist today; the post-refactor statement lives in the new `tests/integration/test_metrics_shared_functions.py` (D1). No step after A7 names the snapshot file as an edit target |
| C1 — all-US waiver invisible | **Closed** | S1 is all-US and outside the boost (14 identified rows against a pinned count of 5); `r1us` is eligible only through that rule; S2's `a` is eligible only through the boost |
| C2 — unstated row membership | **Closed** | Every row states status, intent, `last_seen`, pageviews and whether a `Visitor` row exists; `AgentHandoffLink` and `UserApiKey` are in the column rules; the BYOK owner is a third user. No foreign key ties `identified_visitors` or `enrichment_profiles` to `visitors`, so `r11` / `r11b` (no `Visitor` row) can be inserted |
| C3 — two wrong isolation status codes | **Closed** | E1's table matches the routers: non-admin gets 403 from `require_admin` (`dependencies.py:441-453`, `routers/costs.py:41`); an admin with no access gets 404 (`verify_site_access`, `dependencies.py:31-65`, has no admin bypass); `/ai/ask` raises 404 at `routers/ai.py:166` before any prompt is built. Route strings confirmed against `main.py:507-531` and the decorators |
| C4 — AC-10 claimed in full | **Closed** | The three leftover copies are routed and value-identical (table below) |
| C5 — evidence pack vs umbrella | **Closed** | Pack in `harness/phase-2/`, standard filenames, `risk-gate.json` written at A6b. Umbrella `:34`, `:63`, `:132`, `:197`, `:417`, `:480` and erratum E18 say the same: it gates ✅ VERIFIED, not EXECUTE |
| C6 — checkpoint handoff and gate variables | **Closed** | A7: the checkpoint commit holds the snapshot file alone; G2-11 and G2-13 derive the hash from git. If the file is not committed, both commands fail rather than pass |
| C7 — Entry Gate missed measured files | **Closed** | Entry Gate and A1 both use `git status --short -- apps/api tests apps/web/src` |
| C8 — statement count needs one owner | **Closed** | A5 has its own fixture (one owner each) and states the per-owner limit. `accessible_sites` issues two statements regardless of site count (`services/team.py:80-105`) |
| C9 — KPI and trend share a label | **Closed** | `grain` field in D-5; B5(c) allows a shared label across grains only |
| C10 — loose ends | **Closed** | X-2 points at the known-exceptions note; the two "extended" test files are now "run unchanged" |

### The three newly routed copies — value identity for all inputs

| Copy | Today | After | Identical for every input? |
|---|---|---|---|
| `services/reengagement.py:_stage_remind` `:323-335` | `count(*)` of `IdentifiedVisitor` with `site_id IN site_ids` and `resolved_at >= since`; no population filter | sum of the `all_resolved` map over `site_ids` | **Yes.** Sum of per-site groups equals the ungrouped count. `site_ids` cannot be empty (`:313-314`). `resolved_at` is NOT NULL; both sides use `>=`. No flag gate inside the function. The surrounding `try/except` (`:303`, `:378-380`) would swallow an error in the shared function and return 0 — the A5b test asserts 1 and the two counts, so that failure is visible |
| `agents/campaign_planner.py:_measured_stats_note` `:203-211` | `len()` of `Conversion.id` rows with `site_id ==` and `occurred_at >= cutoff` | `conversions` from `conversion_summary_by_site(db, [site_id], since=cutoff)`, 0 when the site is missing | **Yes.** `count(*)` over the same rows. The flag return (`:174-175`) and the zero-sends return (`:201-202`) both sit above the replaced lines and stay |
| `services/campaign_benchmark.py:_site_period_stats` `:186-193` | `len()` of the same row shape | same call, fed to `summarize(..., conversions=<count>)` | **Yes.** `CampaignStats.conversions` is a plain field (`services/campaign_stats.py:96-100`) |

Their tests: `tests/unit/test_reengagement.py` scripts an ordered queue (`:449-472`); a list becomes `.all()`, so `0 → []`, `13 → [("site-1", 13)]`, `5 → [("site-1", 5)]` at `:507`, `:525`, `:551` keep the three assertions true, and the shared function still issues exactly one statement, so the queue order holds. The source-text test at `:192-198` only needs `_owner_email_filters()` in the function. No test calls `_measured_stats_note` or `_site_period_stats` with a mocked session. `tests/unit/test_campaign_benchmark.py` reads source text of `campaign_benchmark.py`, `campaign_planner.py` and `routers/outcomes.py`; none of its assertions is touched by the routing (see EI-10).

### *Enriched* routing
`enriched_filter()` is defined by Phase 1 as `Visitor.enrichment_status == "enriched"` in `apps/api/definitions/predicates.py` (Phase 1 plan D-3, `:99-112`, `:294-297`); name, zero-argument signature and module path match this plan's D-4. The five sites (`kpi.py:61`; `visitors_helpers.py:189,194`; `dashboard.py:112,117`) use the same expression on the unaliased `Visitor`, so the compiled SQL is unchanged; a NULL status is not counted on either side; the `segmented` half and the completeness cut (`< 0.6` on `EnrichmentProfile`, a different table) are not part of the predicate and stay as they are. Census: nine inline comparisons today = these five + the four named residual sites.

### Expected values — independent recomputation
Recomputed by this pass from `agent_visitor_filters.py:19-65`, `models/visitor.py:289-318`, `resolution_eligibility.py:35-81,148-172`, `visitors_helpers.py:157-239`, `dashboard.py:82-203`, `kpi.py:42-98`, `timeseries.py:20-87`, `usage_limits.py:92-138`, `daily_digest.py:224-376`, `outcome_digest.py:245-283`, `outcomes.py:220-245`, `campaign_planner.py:162-217`, `workspace_tools.py:49-87`, against the fixture rows in A2.

| Surface | This pass | Plan A3 | Agree |
|---|---|---|---|
| Overview S1: total / identified / candidates / enriched / enriched-unsegmented / could-enrich-more / eligible | 24 / 9 / 1 / 2 / 1 / 2 / 9 | same | yes |
| Overview S1: used today / limit / BYOK | 5 / 5 / no | same | yes |
| Overview S2: total / identified / candidates / enriched / eligible / used / limit | 3 / 1 / 1 / 0 / 1 / 1 / 50 | same | yes |
| Overview `outcomes` | {S1}: 3 conversions, 5000 cents | same | yes |
| KPI S1: visitors / identified / candidates / enriched / high-intent / acted / acted-high / sent | 25 / 10 / 1 / 2 / 2 / 2 / 1 / 1; rates 0.4 and 0.5 | same | yes |
| KPI S2 | 3 / 1 / 1 / 0 / 1 / 0 / 0 / 0 | same | yes |
| Trend S1, latest bucket | 4 / 2 / 0 / 1 | same | yes |
| Trend S1, other non-zero buckets | today−2: 3/0/0/0; today−3: 16/6/1/1; today−29: 1/1/0/0; sums 24 and 9 | same | yes |
| Identified today (meter) | S1 5, S2 1, S4 1 | same | yes |
| `check_identify_budget` | S1 not allowed 5/5; S2 allowed 1/50; S4 allowed, limit None, BYOK | same | yes |
| `_site_day_stats` S1 | off: 2 / 6 / 1 / 15; on: 1 / 6 / 1 / 8 | same | yes |
| Conversion summary S1 | 7 days: 2 conversions, 1 attributed, 7000, 5000. 30 days: 3, 1, 10000, 5000 | same | yes |
| `_site_week_stats` S1 | sent 1, clicked 0, 2, 1, 5000 | same | yes |
| Planner note / benchmark | `1 emails sent`, `…window: 3.`; `.conversions` 2 and 3 | same | yes |
| Pending drafts | user 1: 2; user 2: 1 | same | yes |
| `site_snapshot` S1 | 24 / 9 / 2 / 9 / 1, segments 0, campaigns 0 / 1 / 0 | same | yes |
| Reminder (A5b) | returns 1; identified 3; new visitors 2 | same | yes |

**No disagreement on any value.** One surface A3 names without listing its values, derived here for the executor's matrix: `_site_actions(db, S1, user 1)` returns four items, in order — `9 visitors ready to identify`, `1 enriched visitor ready to segment`, `2 reply drafts waiting for approval`, `1 campaign ready to send`.

### Anchors
Every `file:line` in the plan body was re-read against the working tree. All resolve to the stated code. Cosmetic slips that move no region boundary: the bulk-identify budget call is at `routers/visitors.py:1393` (plan says `:1394`); `verify_site_access` starts at `dependencies.py:31`; `compute_kpis` and `compute_timeseries` start at `kpi.py:42` and `timeseries.py:41`; the lazy import in `_site_actions` is at `daily_digest.py:311`. `apps/api/definitions/`, `apps/web/src/lib/definitions.ts`, `tests/unit/test_definitions_registry.py` and `tests/unit/test_definitions_frontend_drift.py` do not exist yet (Phase 1 creates them). The other 25 pre-existing test files named in the gate commands exist.

### Dimension findings
- Infra fit: PASS — interpreter, test-database pin and listener precondition match `process/context/tests/all-tests.md`; no pytest timeout is configured, so the up-to-five-minute midnight wait cannot be killed; no import cycle (`visitors_helpers.py` imports services only; `metrics.py` imports models only)
- Test coverage: PASS — the snapshot is clock-independent, non-vacuous and green-by-derivation on today's code; scans (a2) and (d) compare exact non-empty maps; every new file has a step and a gate; every developed behaviour has a Fully-Automated or Hybrid gate
- Breaking changes: PASS — no route, response key, TS type or function signature changes; the Overview `outcomes` key set is pinned; no e2e or web test pins the three label strings that change; no test patches a name this phase removes
- Security surface: PASS — the shared functions require an explicit site list or one user id; authorization stays at the callers; isolation is tested with both tenants non-zero and with the right status codes; the outreach guard file is diff-gated (G2-11); the meter path is Hybrid-gated and carries the reduced evidence pack
- Entry Gate / Blast Radius / registry feasibility: PASS — the registry's cycle-2 section matches the plan; `reengagement.py`, `campaign_benchmark.py`, `test_reengagement.py`, `test_metrics_shared_functions.py` and `harness/phase-2/` are claimed by no other phase; Phase 3 keeps `dashboard.py:205-226`, `usage_limits.py:86-89,128-138`, `identity_resolver.py:156-167`
- Step A (value snapshot) feasibility: PASS — highest-risk item: a hand-derived value that the first run contradicts; mitigated by A8 and by the recomputation above
- Step B (predicate routing + registry + scans) feasibility: PASS — census reproduced: (a) 8 hits in 5 functions, (a2) 9 hits = 4 residual + 5 routed; see EI-6 for the state the tree is in when the scans are first run
- Step C (batched Overview) feasibility: PASS — single-site path stays at four statements, Overview count unchanged; see EI-8 for the variables the untouched loop reads
- Step D (shared value functions) feasibility: PASS — all 13 copies are value-identical to the three shared calculations; populations and windows reproduced exactly
- Step E (isolation, labels, close) feasibility: PASS — routes and status codes verified; see EI-14 and EI-15
- Test Gates section feasibility: PASS — every command is runnable as written once Phase 1 exists; G2-11 and G2-13 are self-contained

Totals: 0 FAILs / 0 CONCERNs / 11 PASSes. Net gate: PASS.

Notes (low severity; none can ship a changed number or make a gate vacuous or unsatisfiable; each is settled by an instruction below):
- n1 — B5 says the first G2-3 run "must match the three red sets above exactly", but those sets are stated for the unmodified tree and B1/B2 have already run by then. The two stop rules (B5 "any other hit", and the Blockers entry) do not fire, because what remains is a subset of the listed sets with the listed counts. EI-6 states the exact output to expect.
- n2 — C2 replaces the queries that define `visitor_map` and `enrich_map`, while the loop that reads them (`dashboard.py:205-226`) is Phase 3's and hard-forbidden. One reading is consistent with both rules; EI-8 states it.
- n3 — "schema from `vc-risk-evidence-pack`" is not what `validate-risk-artifacts.mjs` checks. EI-15 lists the fields the validator requires.
- n4 — `tests/integration/test_outlier_traffic_damping.py` calls `_site_day_stats` directly and is in no step gate (G2-4 has the unit file of the same name). G2-10 and the snapshot cover it; EI-13 adds it to the Step D run.
- n5 — scan (a) expects an empty map, so its proof that the matcher works is the recorded red run plus the shared helper that (a2) and (d) exercise with non-empty maps.
- n6 — the team-member isolation case only passes if the owner's plan has seats (`services/team.py:60-77`). EI-14.
- n7 — D1 case (i) says "one fixed `since`" and also "`since` = today's UTC start"; they are the same value (`T0`), under A2's clock rules.
- n8 — the anchor slips listed under Anchors.

### Execute-agent instructions

| # | Instruction | Trigger |
|---|---|---|
| EI-1 | Run `git status --short -- apps/api tests apps/web/src`. Any line from other work: stop, report BLOCKED. Never stash, checkout, reset, add or commit. On 13-10-26 this command prints more than 50 lines, so the phase cannot start until the user has committed or parked that work and Phase 1 is ✅ VERIFIED | Before A1 |
| EI-2 | Follow A2's four clock rules exactly: one `now`; sleep past midnight when under 300 s remain; only the nine named instants; every measured timestamp set explicitly; collect all results, then the clock check (same UTC date, at most 150 s), then the literals. Add no dependency | Step A2 |
| EI-3 | Real columns only (A2's list). `IdentifiedVisitor` and `EnrichmentProfile` are unique per `(site_id, visitor_id)` and have no foreign key to `visitors`, so `r11` and `r11b` need no `Visitor` row. Visitor ids unique across all four sites | Step A2 |
| EI-4 | Write the membership matrix and derive every integer by hand before the first run. The A3 table and the table in this contract agree on every value; `_site_actions` for S1 is the four strings given above. If the matrix, A3 and the G2-0 run do not all agree: stop, return to PLAN. Never change a number to match a run | Step A3, A8 |
| EI-5 | Stop at A7 and report "Step A green, ready for the checkpoint commit". Edit no product file until both commits exist. After the checkpoint, never edit `tests/integration/test_metrics_value_snapshot.py`; a new assertion goes in another file | Steps A7, B–E |
| EI-6 | When G2-3 is first run (B5), B1 and B2 are already applied. The output to expect and record is: scan (a) — `routers/dashboard.py:get_overview` 1 and nothing else; scan (a2) — the four residual sites plus `routers/dashboard.py:get_overview` 2; scan (d) — the full 13-copy difference listed in B5. That is the expected state, not a stop. A hit in any function not listed in B5, or a listed function with a higher count, is a stop | Step B5 |
| EI-7 | `high_intent_filter()` is the score half only; keep `identified AND intent >= HIGH_INTENT` at `kpi.py:66-69`, `:74-78`, `timeseries.py:55-62`. Keep the `case()`-sum in `timeseries.py` | Step B1 |
| EI-8 | Do not edit `dashboard.py:205-232`. That loop reads `visitor_map.get(site_id)` by attribute (`total`, `identified`, `candidates`, `enriched`, `enriched_unsegmented`, `eligible_for_resolution`), `enrich_map.get(site_id, 0)`, `usage_map.get(site_id, 0)` and `outcomes`. Whatever `compute_visitor_stat_counts_by_site` returns, leave those four names bound to objects with exactly those shapes. Issue the first-win boost query once; the single-site path stays at four statements | Steps C1, C2, D2, D4 |
| EI-9 | `metrics.py` imports no router, no `agents/*`, not `usage_limits.py`, `services/team.py`, `reengagement.py` or `campaign_benchmark.py`. Grouped results are read by position from `.all()`; `pending_drafts_count` reads `.scalar() or 0`. In the three newly routed copies replace only the counting lines: keep the flag return and the `if sent == 0` return above the planner's count; do not touch `new_visitor_count` (`reengagement.py:336-348`) or `workspace_tools.py:228-275` | Step D |
| EI-10 | Read `tests/unit/test_campaign_benchmark.py` before editing. After the edit `routers/outcomes.py` must still contain `conv_rows`, `func.count(func.distinct(Conversion.visitor_id))` and `group_by(Campaign.id, Campaign.name)`; `campaign_planner.py` must not mention `campaign_sender`; `campaign_benchmark.py` must not mention `Site.contribution_enabled`. Remove an import only when nothing else in the file uses it | Step D4, D4b |
| EI-11 | If a gate goes red because an expected integer or an expected scan map looks wrong, stop and return to PLAN. Never edit an expected value or map | Any step |
| EI-12 | Never run alembic or any migration command (the repo `.env` points at production). Every Hybrid command carries the full inline pin. One pytest process at a time; check `lsof -nP -iTCP -sTCP:LISTEN \| grep -E '5433\|6379'` first. Use `.venv/bin/python3.11 -m pytest`, never `.venv/bin/pytest` | Any step |
| EI-13 | At D6 also run `tests/integration/test_outlier_traffic_damping.py` (gate G2-6b below) | Step D6 |
| EI-14 | Isolation test: user B is a non-admin, user C an admin with no access to site A. For the team-member case give the owner a plan with seats and an `active` membership (precedent: `tests/integration/test_team_site_access.py`), or the shared site will not appear and the case fails for the wrong reason | Step E1 |
| EI-15 | `risk-gate.json` must carry the fields the validator requires: `task`, `planPath`, `riskLevel` (`"medium"`), `riskClasses` (an array), `mustStopBeforeFinalize`, `humanApprovalRequired`, `why`. `context-snippets.json` needs `task`; `verification.json` needs `task`, `commands` (array), `manualChecks` (array), `result`. `review-decision.json` (`task`, `decision` = `approved` / `approved-with-concerns` / `rejected`, `blockingFindings`, `nonBlockingFindings`, `notes`) is the founder's; an agent never writes the decision. Until it exists the validator reports that one file missing: report the phase as 🧪 TESTING and say so explicitly | Steps A6b, E6 |
| EI-16 | Change no headline value, no response key and no route. Do not touch `apps/api/services/identity_classification.py`, `apps/api/config.py`, `apps/api/routers/visitors.py`, any migration, or any file or region the Blast Radius lists as hard-forbidden | Any step |

### Test gates

Hybrid precondition for every Hybrid row: `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` shows both listeners and no other pytest process is running. The database in the pin is the throwaway test database; the conftest drops every table in whatever database it is given, so never substitute the dev database or the value in `.env`. VALIDATE developed this scenario set; EXECUTE and EVL run it.

| criterion id | behavior | strategy | proving test | gap-resolution |
|---|---|---|---|---|
| AC-9 (baseline) | Fixture expectations equal today's values, X-1 and X-2 included; reminder count pinned | Hybrid | G2-0: `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_metrics_value_snapshot.py -q` on the unmodified tree | B |
| AC-7, AC-9, AC-10 | No value moved; same-name parity; statement counts unchanged; reminder, planner-note and benchmark counts unchanged | Hybrid | G2-1: the G2-0 command after each of Steps B, C, D | B |
| AC-11, AC-15 (partial), AC-10 | Foreign and unknown site ids and foreign user ids never leak; equal `(since, population)` gives equal counts; the shared functions match the query shapes they replaced | Hybrid | G2-2: `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_metrics_tenant_isolation.py tests/integration/test_metrics_shared_functions.py -q` (at D6 run the second file only; the first is written at E1) | B |
| AC-3, AC-8, AC-10 | No inline *identified* comparison; exactly four inline *enriched* sites; distinct names; per-function hit counts equal to D-1b; monthly-usage readers | Fully-Automated | G2-3: `.venv/bin/python3.11 -m pytest tests/unit/test_metrics_single_definition.py -q` | B |
| AC-18 (step) | Pure-logic and mocked-session lanes over the edited lines unchanged | Fully-Automated | G2-4: `.venv/bin/python3.11 -m pytest tests/test_kpi.py tests/unit/test_timeseries.py tests/unit/test_daily_digest.py tests/unit/test_outcome_digest.py tests/unit/test_definitions_registry.py tests/unit/test_candidate_call_sites.py tests/unit/test_agent_company_resolution.py tests/unit/test_fingerprint_fallback.py tests/unit/test_outlier_traffic_damping.py tests/unit/test_campaign_benchmark.py tests/unit/test_reengagement.py -q` | A |
| AC-3, AC-7 | Overview, per-site stats and trend endpoints unchanged | Hybrid | G2-5: `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_dashboard_overview.py tests/integration/test_timeseries_endpoint.py tests/integration/test_visitor_stats.py tests/integration/test_ai_resolution_priority.py -q` | A |
| AC-10, AC-17 | Callers of the three shared functions unchanged, benchmark job and planner included; attempts gate untouched | Hybrid | G2-6: `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_outcomes_report.py tests/integration/test_outcome_digest.py tests/integration/test_ai_ask.py tests/integration/test_usage_limits.py tests/integration/test_resolution_budget.py tests/integration/test_team_site_access.py tests/integration/test_campaign_benchmark_job.py tests/integration/test_campaign_create_from_segment.py -q` | A |
| AC-9 | The digest's day stats (damping off and on) unchanged on its own lane | Hybrid | G2-6b (added by this contract, EI-13): `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_outlier_traffic_damping.py -q` | A |
| AC-14 | Coverage label matches its calculation | Hybrid | G2-7: `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_costs.py -q` | B |
| AC-8 | Label constants match the registry; web lint, tests and types green | Fully-Automated | G2-8: `.venv/bin/python3.11 -m pytest tests/unit/test_definitions_frontend_drift.py -q` then `cd apps/web && npm run lint && npm run test && npx tsc --noEmit` | B |
| AC-18 | Unit lane at or above the Phase 1 closing baseline | Fully-Automated | G2-9: `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` | A |
| AC-18 | Integration lane at or above the Phase 1 closing baseline | Hybrid | G2-10: `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/ -m integration -q` | A |
| AC-16 | Outreach guard file byte-identical and behaving | Fully-Automated | G2-11: `git diff --exit-code "$(git log --diff-filter=A --format=%H -1 -- tests/integration/test_metrics_value_snapshot.py)~1" -- apps/api/services/identity_classification.py && .venv/bin/python3.11 -m pytest tests/unit/test_agent_origin_exclusion.py tests/unit/test_identity_classification.py -q` | A |
| AC-9 (integrity) | Snapshot file unedited since the checkpoint commit | Fully-Automated | G2-13: `git diff --exit-code "$(git log --diff-filter=A --format=%H -1 -- tests/integration/test_metrics_value_snapshot.py)" -- tests/integration/test_metrics_value_snapshot.py` | B |
| AC-8 | Labels read correctly on a local site | Agent-Probe | G2-12: the founder opens Overview, KPI strip, trend chart and costs page; confirms the family labels and that the numbers look unchanged | A |
| AC-8 (residual) | Authenticated browser render of the new labels | Agent-Probe | Named residual, carried by G2-12 until the Clerk auth harness exists (existing stub `process/features/visitors-identity/backlog/privacy-hold-clear-e2e-auth-harness_NOTE_09-08-26.md`) | D |
| AC-3 (residual) | Four inline *enriched* comparisons in files no phase edits | Fully-Automated | Named residual, held at exactly four by G2-3 scan (a2); backlog note written at E4 | D |

gap-resolution legend: A — proven now; B — gate added by this plan's checklist; C — deferred to a named later phase; D — backlog stub, named residual.

Failing stubs (Fully-Automated rows whose test files this phase creates; red-first starting points for the executor, not files on disk):

```
# G2-3 / AC-3 — scan (a)
def test_should_have_no_inline_identified_comparison_outside_the_definition():
    raise NotImplementedError("TDD stub: the file:function hit map for identity_status ==/!= 'identified' is empty outside definitions/ and identity_classification.py")

# G2-3 / AC-3 — scan (a2)
def test_should_have_exactly_the_four_residual_inline_enriched_comparisons():
    raise NotImplementedError("TDD stub: the hit map for enrichment_status == 'enriched' equals the four named residual sites, one hit each")

# G2-3 / AC-8 — (b), (c)
def test_should_resolve_every_metric_name_and_not_reuse_a_label_for_two_calculations():
    raise NotImplementedError("TDD stub: every module:function resolves; two entries share a label only for one function or for grain alone; the fabricated-pair helper case is reported")

# G2-3 / AC-10 — scan (d)
def test_should_match_the_exact_per_function_hit_map_for_the_three_query_shapes():
    raise NotImplementedError("TDD stub: hit map equals D-1b 'after Step D' (five hits; outcomes_report exactly 2); an unlisted hit, a wrong count or a stale entry fails")

# G2-3 / monthly usage — (e)
def test_should_read_monthly_usage_in_three_files_only():
    raise NotImplementedError("TDD stub: monthly_identified_count appears only in services/billing.py, routers/billing.py, models/user.py")

# G2-8 / AC-8
def test_should_pair_metric_labels_in_definitions_ts_with_metric_names_py():
    raise NotImplementedError("TDD stub: METRIC_LABELS in definitions.ts equals the registry labels")
```

G2-4, G2-9, G2-11 and G2-13 are existing lanes or shell checks and take no stub. Hybrid and Agent-Probe rows take none.

Legacy line form:
- value snapshot: hybrid: G2-0 / G2-1 command above + PG :5433 and Redis :6379 listening
- tenant and user isolation, shared-function equality: hybrid: G2-2 command above + same precondition
- single definition: Fully-automated: `.venv/bin/python3.11 -m pytest tests/unit/test_metrics_single_definition.py -q`
- pure-logic lanes: Fully-automated: G2-4 command above
- endpoints and callers: hybrid: G2-5, G2-6, G2-6b, G2-7 commands above + same precondition
- labels: Fully-automated: G2-8 commands above | agent-probe: G2-12 founder visual check
- full lanes: Fully-automated: G2-9 | hybrid: G2-10
- outreach guard and snapshot integrity: Fully-automated: G2-11, G2-13
- authenticated UI render of the new labels: known-gap: documented (Clerk auth-harness stub named above)

Step order: G2-0 at A6 · G2-1 + G2-4 at B3 · G2-3 red run at B5 (EI-6) · G2-1 + G2-4 + G2-5 at C3 · G2-1 + G2-2 (second file) + G2-3 + G2-4 + G2-6 + G2-6b at D6 · all of G2-1 to G2-13 at E5.

Regression suite after all steps: G2-9, G2-10, G2-11, G2-13, then `cd apps/web && npm run lint && npm run test && npx tsc --noEmit`.

High-risk class table:

| Area | High-risk class | Minimum tier | Gap rationale if known-gap accepted |
|---|---|---|---|
| `get_identify_usage` → `check_identify_budget` (meter path) | billing/credits, by effect | Hybrid (G2-1 with the three boundary sites S1, S2, S4; G2-6) | — |
| Shared metric functions (site and user scoping) | permission / trust boundary | Hybrid (G2-2) | — |

Missing test areas (no coverage possible inside this plan's scope):

| Area | Why untestable here | Resolution |
|---|---|---|
| Browser render of the new labels under a signed-in session | Clerk auth-harness gap | Existing backlog stub; G2-12 founder check |
| Production data shapes absent from the fixture | No production access by design | Named in "does NOT prove"; flag-free refactor, snapshot is the proof |

### What This Coverage Does NOT Prove

- G2-0 / G2-1: any population absent from the fixture; production data shapes; values under settings other than the three pinned ones; the Overview statement count when sites belong to more than one owner (it grows by one per owner today, unchanged); anything at all in a run that trips the clock guard.
- G2-2: authorization defects in endpoints the test does not call; a future caller that passes unvalidated site ids into `metrics.py`.
- G2-3: runtime equality (G2-1 does); a duplicate written as a raw SQL string, through a model alias, with `.between()`, or with the operands of `>=` reversed; that scan (a)'s matcher still works after the recorded red run, beyond what the shared helper proves through (a2) and (d).
- G2-4: any real-database path — these lanes mock the session. `test_reengagement.py` would pass even with the old scalar entries left in place (the new-visitor count alone triggers the send), so it does not prove the re-shape; A5b does.
- G2-5 / G2-6 / G2-6b / G2-7: more than the cases already in those files; the planner note itself (its flag is off in that lane; the snapshot covers it); the shared functions' behaviour for windows no caller passes.
- G2-8: rendered layout; truncation of the longer Family B labels in the chart legend.
- G2-9 / G2-10: anything beyond "no regression against the Phase 1 closing baseline"; the integration lane builds its schema with `create_all`, not alembic.
- G2-11: semantic changes to the outreach guard made outside `identity_classification.py`.
- G2-12: nothing mechanical — a human judgment, not a substitute for G2-1.
- G2-13: that the expected values were right when first recorded (the membership matrix, the A3 table and this contract's recomputation do that); edits to the fixture builder if it is ever moved out of the snapshot file.
- Nothing here proves the budget gate counts successes (Phase 3), or that X-1, X-2 and X-3 are correct behaviour — they are frozen, not endorsed.
- This validation itself ran no test. The expected integers are derived twice by hand and agree; the first database run is G2-0.

### High-risk pack
Required: yes, reduced (four files with the standard names) in `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/harness/phase-2/`, before the phase is marked ✅ VERIFIED — **not before EXECUTE**. `risk-gate.json` is written at A6b, before any product edit. Reviewer: the founder. Risk class: billing/credits by effect (the meter path); `riskLevel` `"medium"`. No adversarial file: the path is not attack-sensitive, the validator only warns about one at `"high"`, and the unedited before/after snapshot (G2-13) is the adversarial evidence. Validator: `node .claude/skills/vc-risk-evidence-pack/scripts/validate-risk-artifacts.mjs process/general-plans/active/definitions-registry-metrics-layer_10-10-26/harness/phase-2`. Consistent with the umbrella (`:34`, `:63`, `:132`, `:197`, `:417`, `:480`, erratum E18).

### Backlog artifacts to create during durable capture
- `process/general-plans/backlog/assistant-recent-visitors-population_NOTE_12-10-26.md` (Step E4)
- `process/general-plans/backlog/metrics-layer-known-exceptions_NOTE_13-10-26.md` (Step E4) — X-1, X-2, X-3 and the four residual inline *enriched* sites

### Known gaps on record
- Authenticated Playwright render of the new labels — existing Clerk auth-harness stub. AC-8 is proven at source level by G2-3 and G2-8; G2-12 covers the visual check. No developed behaviour rests on this gap alone.
- X-1 (`/stats` candidates always 0), X-2 (KPI window edge), X-3 (two unfiltered counts) — existing behaviour, frozen by the snapshot, owned by the known-exceptions note and umbrella errata E8, E9, E12. Not gaps of this plan.
- Four inline *enriched* comparisons in files no phase edits — named residual, held at four by scan (a2), backlog stub at E4; AC-3's routing half stays conditional for those four sites only, as the umbrella records.
- AC-15 is delivered as "one shared function, equal for equal window and population"; literal digest-versus-Overview parity is impossible without changing a value (umbrella erratum E7).

Open gaps: none. No gap was deferred to backlog as NEW PLAN REQUIRED in this cycle.

Accepted by: n/a — Gate is PASS; no CONCERN and no known-gap needed acceptance in this run, and none was accepted by this agent.

### User actions before EXECUTE
1. Phase 1 must be ✅ VERIFIED and committed first.
2. Commit or park the other-session work so that `git status --short -- apps/api tests apps/web/src` prints nothing from it. The team-access work (`services/team.py`, `models/team_member.py` and its callers) must be committed, not parked: `routers/dashboard.py` already calls it. No agent does this.
3. No founder sign-off is needed to start. The founder's review decision in `harness/phase-2/review-decision.json` is needed before the phase is marked ✅ VERIFIED and before Phase 3 enters EXECUTE.
