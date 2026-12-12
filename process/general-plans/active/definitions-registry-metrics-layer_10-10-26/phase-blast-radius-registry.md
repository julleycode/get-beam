---
name: plan:definitions-registry-metrics-layer-blast-radius-registry
description: "Definitions Registry + Metrics Layer — cross-phase blast-radius claim registry (append-only), including the by-region partition of the seven files more than one phase edits"
date: 12-10-26
metadata:
  node_type: memory
  type: plan
  feature: none
  phase: registry
---

# Definitions Registry + Metrics Layer — Phase Blast-Radius Registry

**TL;DR:** The three phases run strictly in order and are **not parallel-safe**. Seven files are edited by more than one phase; each is split below by function or line region so that no two phases own the same lines.

Append-only. All three sections were written on 12-10-26 by one author in one sequential pass, so the claims are disjoint by construction. Later agents append; they never overwrite a section.

**Line numbers are as read from the working tree on 12-10-26, which had 95 uncommitted files.** Each phase's RESEARCH step re-anchors them. When numbers drift, the *function or anchor name* in the "Anchor" column is authoritative, not the number.

---

## Shared-File Partition (the files more than one phase edits)

| File | Phase 1 owns | Phase 2 owns | Phase 3 owns |
|---|---|---|---|
| `apps/api/services/usage_limits.py` | nothing | `get_identify_usage` body (`:92-101`) + two new functions inserted directly after it: `identify_usage_by_site`, `budget_population` | `check_resolution_attempt_budget` (`:86-89`), `_budget_result` and `check_identify_budget` (`:116-138`), new `assemble_budget_state` + `daily_budget_state` appended after `check_identify_budget`, module docstring (`:1-6`). **Extension point:** the body of Phase 2's `budget_population` |
| `apps/api/routers/visitors_helpers.py` | The string value of the `recently_attempted` entry (`:299`) | `_compute_visitor_stat_counts` (`:157-239`) + new `compute_visitor_stat_counts_by_site` beside it + imports | Import at `:37`; `_resolution_skip_reason` budget check (`:282-283`); one new entry in `_SKIP_REASON_MESSAGES` (`:293-304`) and one in `_SKIP_REASON_LIMIT_KIND` (`:310-313`) |
| `apps/api/routers/dashboard.py` | nothing | Query block of `get_overview` (`:95-203`) + imports | Budget-field assembly in the per-site loop (`:205-226`) + one import |
| `apps/api/services/identity_resolver.py` | nothing | The fingerprint-origin status predicate (`:487`) + one import | `check_daily_budget` (`:156-167`) |
| `apps/api/routers/ai.py` | `_RULES` (`:66-73`); the "ready to identify" label in `_site_line` (`:84`); one import | The two pending-draft queries in `_seed_context` (`:105-111`) and `_build_context` (`:138-144`) | nothing |
| `apps/api/services/kpi.py` | Comment + `HIGH_INTENT` declaration (`:24-25`) | `compute_kpis` (`:43-98`) | nothing |
| `apps/web/src/lib/definitions.ts` | Creates the file (bands, status names, retired names, contact label) | **Extension point:** append-only `METRIC_LABELS` block | nothing |

Two further cross-phase extension points on files a later phase did not create:

- `apps/api/services/metrics.py` (created by Phase 2) — Phase 3 adds one branch to the `population` handling in `identified_since_by_site`. No other line.
- `tests/unit/test_definitions_frontend_drift.py` (created by Phase 1) — Phase 2 appends one test for `METRIC_LABELS`. Append-only.

**Rule for every phase:** a file not listed in that phase's section is read-only for that phase.

---

## Phase 1 — Definitions Registry

**Owns (creates):**

- `apps/api/definitions/__init__.py`
- `apps/api/definitions/intent_bands.py`
- `apps/api/definitions/vocabulary.py`
- `apps/api/definitions/predicates.py`
- `apps/web/src/lib/definitions.ts`
- `tests/unit/test_definitions_registry.py`
- `tests/unit/test_definitions_frontend_drift.py`

**Owns (edits, whole-file for this program unless partitioned above):**

- `apps/api/models/visitor.py` — floor declaration only (`:284-286`)
- `apps/api/services/hot_alert.py` — `:25-26`
- `apps/api/services/conviction.py` — `:22`
- `apps/api/services/social_intelligence.py` — `:23-24`
- `apps/api/tasks/resolution_tasks.py` — `:142` + one import
- `apps/api/services/enricher.py` — `:787-788` + one import
- `apps/api/routers/hot_contacts.py` — docstring, class names and their uses
- `apps/api/services/hot_contacts.py` — docstring and comments
- `apps/web/src/app/dashboard/visitors/page.tsx`
- `apps/web/src/app/dashboard/visitors/[visitorId]/page.tsx`
- `apps/web/src/components/intent-score-info.tsx`
- `apps/web/src/app/dashboard/contacts/page.tsx`
- `apps/web/src/lib/api-types.ts` — `:46-60`
- `apps/web/src/lib/api.ts` — `:6`, `:1831-1833`, `:1887-1888`
- Partitioned regions of `services/kpi.py`, `routers/ai.py`, `routers/visitors_helpers.py` (table above)

**Test files it may adjust for wording/names only:** `tests/test_resolve_skip_messages.py`, `tests/unit/test_hot_contacts_query.py`, `tests/integration/test_ai_ask.py`.

**Classification:** must complete first. Not parallel-safe with Phase 2 (shares `kpi.py`, `ai.py`, `visitors_helpers.py`).

---

## Phase 2 — Metrics Layer

**Owns (creates):**

- `apps/api/services/metrics.py`
- `apps/api/definitions/metric_names.py`
- `tests/integration/test_metrics_value_snapshot.py`
- `tests/integration/test_metrics_tenant_isolation.py`
- `tests/unit/test_metrics_single_definition.py`

**Owns (edits):**

- `apps/api/services/timeseries.py` — `compute_timeseries` (`:42-74`) + imports
- `apps/api/agents/campaign_planner.py` — `:146` + one import
- `apps/api/agents/workspace_tools.py` — `get_pending_drafts_count` (`:277-284`) + one import
- `apps/api/routers/outcomes.py` — totals query (`:222-236`)
- `apps/api/services/outcome_digest.py` — conversion query (`:263-276`)
- `apps/api/services/daily_digest.py` — identified count (`:277-287`)
- `apps/web/src/components/kpi-strip.tsx` — labels
- `apps/web/src/components/funnel-trend-chart.tsx` — labels
- `apps/web/src/app/dashboard/costs/page.tsx` — coverage label (`:115-123`)
- Partitioned regions of `usage_limits.py`, `visitors_helpers.py`, `dashboard.py`, `identity_resolver.py`, `ai.py`, `kpi.py` (table above)
- Extension points: `definitions.ts` (`METRIC_LABELS`), `test_definitions_frontend_drift.py` (one appended test)

**Existing tests it extends:** `tests/integration/test_dashboard_overview.py`, `tests/integration/test_timeseries_endpoint.py`, `tests/integration/test_costs.py`.

**Classification:** depends on Phase 1. Not parallel-safe with Phase 3 (shares `usage_limits.py`, `visitors_helpers.py`, `dashboard.py`, `identity_resolver.py`).

---

## Phase 3 — Daily Gate Counts Successes

**Owns (creates):**

- `tests/integration/test_daily_budget_gate.py`
- `tests/unit/test_daily_budget_state.py`
- `phase-3-flag-flip_RUNBOOK_12-10-26.md` and the `harness/` evidence pack (in this task folder)

**Owns (edits):**

- `apps/api/config.py` — two appended settings after `default_daily_resolution_budget` (`:1499`); no other phase edits `config.py`
- `apps/api/routers/visitors.py` — `:59`, `:391-394`, `:1391-1405`; no other phase edits this file
- `scripts/seed_changelog.py` — one appended entry
- Partitioned regions of `usage_limits.py`, `visitors_helpers.py`, `dashboard.py`, `identity_resolver.py` (table above)
- Extension points: `budget_population` body in `usage_limits.py`; `population` branch in `metrics.py`

**Classification:** depends on Phase 2. Additionally entry-gated on founder confirmation of decisions D1–D5 (umbrella). HIGH-RISK (billing/credits).

---

## Hard-Forbidden For All Phases

- `apps/api/services/identity_classification.py` — the outreach-safety guard (`is_emailable_identity`) is a frozen surface (SPEC AC-16). Read and re-export only.
- `apps/api/migrations/**` and every alembic command — no schema change in this program; the repo `.env` points at production.
- `apps/api/services/billing.py` — the monthly plan counter is not redesigned.
- `apps/api/services/resolution_runner.py`, `apps/api/services/agent_company_resolution.py`, and the writer loop in `apps/api/tasks/resolution_tasks.py` (Phase 1's single-line threshold edit at `:142` is the only permitted touch).
- `apps/api/main.py` — router registration order is load-bearing (`:513-519`).
- Deleting or renaming `get_resolution_attempts_today`, `check_resolution_attempt_budget`, `get_identify_usage`, `check_identify_budget`, or `_compute_visitor_stat_counts`.

## Potential Blast Radius Conflicts

None between phases of this program (single author, sequential, partitioned above).

**External conflict risk (not resolvable inside this registry):** on 12-10-26 these program files had uncommitted edits from other work: `apps/api/routers/ai.py`, `apps/api/routers/dashboard.py`, `apps/api/routers/visitors.py`, `apps/api/agents/workspace_tools.py`, `apps/api/routers/outcomes.py`, `apps/api/routers/hot_contacts.py`, `apps/web/src/app/dashboard/visitors/page.tsx`, `apps/web/src/app/dashboard/contacts/page.tsx`, `apps/web/src/lib/api.ts`, `apps/web/src/lib/api-types.ts`. Each phase's RESEARCH must check `git status` for its own files and stop if they are dirty from another session. Other active programs that touch the same areas: `process/features/visitors-identity/active/` (identity resolver), `process/features/campaigns-outreach/active/` (digests).

---

## PVL Supplement Cycle 1 (13-10-26) — amendments to the claims above

Appended by the single plan author after the first outer-PVL pass (all three plans `Gate: BLOCKED`). Nothing above is overwritten. **Where this section and an earlier section disagree, this section wins.** Line numbers were re-verified against the working tree on 13-10-26; the function or anchor name stays authoritative when numbers drift.

No region is claimed by two phases after these amendments.

### Phase 1 — amendments

| Change | File / region |
|---|---|
| Added (creates) | `apps/web/src/lib/definitions.test.ts` (vitest half of the drift guard) |
| Added (edits) | `apps/web/src/components/page-help.tsx` — `:35` + one import (a fourth hand-written copy of the resolution floor) |
| Widened | `apps/web/src/components/intent-score-info.tsx` — `:44-46` (was `:45`): three hard-coded numbers in prose |
| Widened | `apps/web/src/app/dashboard/visitors/page.tsx` — the retired-vocabulary regions are `:402-407` and `:500-504` (were `:402-406`, `:501-504`) |
| Widened | `apps/web/src/app/dashboard/visitors/[visitorId]/page.tsx` — `:505-509` (was `:505-507`) |
| Corrected | `apps/web/src/lib/api-types.ts` — `:46-61` (was `:46-60`; the closing brace is at `:61`) |
| New predicate | `apps/api/definitions/predicates.py` also defines `enriched_filter()` (definition only; no call site is routed in this program) |
| Read-only, newly named | `apps/web/src/components/ui/status-badge.tsx` (read to prove the dashboard edits are render-neutral; never edited); `apps/api/models/site.py` (stale comment recorded, not edited) |

### Phase 2 — amendments

| Change | File / region |
|---|---|
| Widened | `apps/api/routers/dashboard.py` — `get_overview` from its docstring (`:61`) through `:203`: docstring `:61-72`, `:82-85`, `:93`, queries `:95-203`, + imports. The BYOK map `:87-92` is read-only for Phase 2. Phase 3 still owns `:205-226` |
| Widened | `apps/api/routers/outcomes.py` — `:222-245` (was `:222-236`; includes the reader that unpacks the totals row) |
| Widened | `apps/api/services/outcome_digest.py` — `:263-283` (was `:263-276`; includes the reader) |
| Added region | `apps/api/services/daily_digest.py` — `:314-320` (`_site_actions` pending-drafts count, a fourth copy), in addition to `:277-287` |
| Added (test, mock shape only) | `tests/unit/test_candidate_call_sites.py` — `TestVisitorStatCounts` mock results at `:118-128`; the assertions at `:132-133` are not changed |
| Added (creates) | Four reduced evidence-pack files `harness/*-phase2.json` in this task folder |
| Named exceptions — **not edited by any phase** | `apps/api/services/reengagement.py` (`_stage_remind`, `:325-335`); `apps/api/agents/campaign_planner.py` `:203-211` (`_measured_stats_note`; Phase 2 still owns `:146` in the same file); `apps/api/services/campaign_benchmark.py` (`_site_period_stats`, `:186-192`); `apps/api/routers/sites.py` `:755-758`; `apps/api/services/segmentation_trigger.py` `:61-68` |
| Frozen bug — **not edited by any phase** | `apps/api/routers/visitors.py` `:396-406` (`/stats` never sets `candidates`). Phase 3 owns other regions of this file and must not fix this one |
| Corrected path | `accessible_sites` lives in `apps/api/services/team.py:80` (untracked on 13-10-26), not in `dependencies.py` |

### Phase 3 — amendments

| Change | File / region |
|---|---|
| **Released** | `apps/api/routers/visitors.py` `:59` (import) and `:391-394` — no longer edited. The two calls stay on `check_identify_budget` |
| Narrowed | `apps/api/routers/visitors.py` — Phase 3 now owns `:1395-1405` only (the `not budget["allowed"]` branch); the call at `:1394` is unchanged |
| Corrected | `apps/api/services/usage_limits.py` — delegation regions are `:86-89` and `:128-138`. `_budget_result` (`:116-125`) is **not** changed by any phase (three other meters use it) |
| Added functions | `apps/api/services/usage_limits.py` — `lookups_today`, `reserve_lookup` appended with `assemble_budget_state` and `daily_budget_state` |
| Widened | `apps/api/routers/visitors_helpers.py` — two new entries in `_SKIP_REASON_MESSAGES` (was one): `attempt_ceiling_reached` and the flag-ON message key `daily_budget_exhausted_successes` |
| Unchanged, restated | `apps/api/services/identity_resolver.py` — `:156-167` only. The new gate log is emitted inside `check_daily_budget`; `:634-636` is not edited |
| New runtime surface | One Redis key per site per UTC day, `beam:budget:lookups:{site_id}:{YYYY-MM-DD}`, written only with the flag ON |
| Added (creates) | `process/general-plans/backlog/daily-budget-gate-residuals_NOTE_13-10-26.md` |
| Flag-conditional copy — **not edited** | `apps/web/src/components/site-settings-dialog.tsx:472`, `apps/web/src/lib/api.ts:1171-1172`, `apps/api/routers/visitors.py:1408-1414` (runbook + backlog) |

### Hard-Forbidden For All Phases — additions

- `apps/api/services/promotion_sweep_runner.py` and `apps/api/services/leadpipe_webhook.py` (a sixth writer through the gate, and a success writer that bypasses it; neither is changed).
- `apps/api/services/visitor_aggregator.py`, `apps/api/services/company_resolver.py` and the tier-1 block of `apps/api/services/enricher.py` (`:206-260`) — paid calls outside the daily gate; explicit non-goals. Phase 1's two-line threshold edit at `enricher.py:787-788` is the only permitted touch in that file.
- `apps/web/src/components/ui/status-badge.tsx`.

### External conflict risk — state on 13-10-26

Modified and uncommitted: `apps/api/agents/workspace_tools.py`, `apps/api/dependencies.py`, `apps/api/routers/ai.py`, `apps/api/routers/costs.py`, `apps/api/routers/dashboard.py`, `apps/api/routers/hot_contacts.py`, `apps/api/routers/outcomes.py`, `apps/api/routers/visitors.py`, `apps/web/src/app/dashboard/contacts/page.tsx`, `apps/web/src/app/dashboard/visitors/page.tsx`, `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts`. Untracked: `apps/api/models/team_member.py`, `apps/api/services/team.py`, `tests/integration/test_team_site_access.py`.

Each phase's Entry Gate now makes "the user has committed or parked these" an explicit condition. Agents never stash, checkout, reset or commit to clear them.

---

## PVL Supplement Cycle 2 (13-10-26) — amendments to the claims above

Appended by the single plan author after outer-PVL cycle 2 (Phase 1 `Gate: CONDITIONAL`, Phase 2 `Gate: BLOCKED`). Nothing above is overwritten. **Where this section and an earlier section disagree, this section wins.** Line numbers were re-verified against the working tree on 13-10-26; the function name stays authoritative when numbers drift. Phase 3 is on hold and its claims are unchanged.

No region is claimed by two phases after these amendments. Every file newly claimed below was checked against the Phase 1 and Phase 3 sections: neither names `services/reengagement.py`, `services/campaign_benchmark.py`, `tests/unit/test_reengagement.py`, `tests/integration/test_metrics_shared_functions.py` or `harness/phase-2/`, and Phase 2 already owned the only other region of `agents/campaign_planner.py` any phase touches.

### Phase 1 — amendments

| Change | File / region |
|---|---|
| Region list completed (no new file) | `apps/web/src/app/dashboard/contacts/page.tsx` — the rename also covers `:63` and `:72` (`setHot(null)`). The file was already Phase 1's as a whole |
| Scope note | `apps/api/definitions/predicates.py` — `enriched_filter()` is still defined here. Supersedes the cycle-1 line "definition only; no call site is routed in this program": **Phase 2 routes five call sites through it** (below) |
| Read-only, newly named | `apps/web/e2e/visitors.spec.ts` (read to record which legs exist; no leg is added); `services/social_intelligence.py:3` and `services/enricher.py:780` (docstrings recorded as residuals, not edited — Phase 1's regions in those files stay `:23-24` and `:787-788`) |
| Backlog note, wider content | `process/general-plans/backlog/definitions-registry-phase-1-residuals_NOTE_13-10-26.md` now also names the missing identified/candidate render leg and the two docstrings |
| Entry condition (no file) | The production legacy-status count is an operator action before EXECUTE. No agent runs it |

### Phase 2 — amendments

| Change | File / region |
|---|---|
| **Added (edits) — was "named exception, not edited by any phase"** | `apps/api/services/reengagement.py` — `_stage_remind`, the identified count `:323-335` only (+ one import). The `new_visitor_count` query `:336-348` and every other function stay untouched |
| **Added (edits) — was "named exception, not edited by any phase"** | `apps/api/services/campaign_benchmark.py` — `_site_period_stats`, the conversion count `:186-193` only (+ imports) |
| **Widened — was "named exception, not edited by any phase"** | `apps/api/agents/campaign_planner.py` — `_measured_stats_note`, the conversion count `:203-211` (and the function-local import at `:179` if unused), in addition to `:146` |
| Routing added inside regions Phase 2 already owned | *enriched* comparisons at `apps/api/services/kpi.py:61` (inside `compute_kpis`) and `apps/api/routers/visitors_helpers.py:189,194` (inside `_compute_visitor_stat_counts`); `apps/api/routers/dashboard.py:112,117` goes with the query Phase 2 already removes |
| Added (creates) | `tests/integration/test_metrics_shared_functions.py` |
| Added (test, scripted results only) | `tests/unit/test_reengagement.py` — the three identified-count queue entries at `:507`, `:525`, `:551`; no assertion changes |
| **Moved** | Reduced evidence pack: four files with the standard names (`risk-gate.json`, `context-snippets.json`, `verification.json`, `review-decision.json`) in `harness/phase-2/` in this task folder. Supersedes the cycle-1 line "`harness/*-phase2.json`". Phase 3's five files stay directly in `harness/`; the two packs share no path |
| Corrected | "Existing tests it extends": only `tests/integration/test_costs.py`. `test_dashboard_overview.py` and `test_timeseries_endpoint.py` are run unchanged |
| Corrected | The snapshot checkpoint commit holds `tests/integration/test_metrics_value_snapshot.py` alone; the baseline REF and `harness/phase-2/risk-gate.json` go in a separate process commit. After the checkpoint that test file is edited by nobody, in any phase |
| Named residual — **not edited by any phase** | The four remaining inline *enriched* comparisons: `apps/api/routers/segments.py:77` (`trigger_segmentation`), `apps/api/tasks/segmentation_tasks.py:42` (`_check_triggers`) and `:62` (`_run_segmentation_for_site`), `apps/api/services/segmentation_trigger.py:65` (`check_and_trigger_segmentation`) |
| Still named exceptions — **not edited by any phase** | `apps/api/routers/sites.py:755-758` and `apps/api/services/segmentation_trigger.py:61-68` (X-3: a different population, not a copy) |

### Hard-Forbidden For All Phases — clarification

- `apps/api/tasks/segmentation_tasks.py`, `apps/api/routers/segments.py`, `apps/api/services/segmentation_trigger.py`, `apps/api/routers/sites.py` — no phase edits them.
- `apps/api/services/reengagement.py`, `apps/api/services/campaign_benchmark.py` and `apps/api/agents/campaign_planner.py` outside the Phase 2 regions named above.
