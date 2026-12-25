---
name: spec:definitions-registry-metrics-layer
description: "Product-discovery SPEC for Beam's definitions registry (one home for intent thresholds + named predicates, with a backend/frontend drift guard) and metrics layer (one shared definition per headline number used by dashboard, KPI, timeseries, digests and the assistant). Roadmap steps 1–2 only. Founder decisions OQ-1..4 locked 10-10-26; includes one deliberate quota-gating behaviour change (billing/credits high-risk class)."
date: 10-10-26
feature: none — cross-cutting (visitors-identity, campaigns-outreach, billing surfaces)
status: locked — Open Questions resolved by founder 10-10-26
risk_class: billing/credits (daily-budget gate changes counting basis — see OQ-2)
metadata:
  node_type: memory
  type: spec
  phase: SPEC
---

# Beam Definitions Registry + Metrics Layer — SPEC

**TL;DR:** Beam's vocabulary ("qualified", "hot", "human visitor") and its headline numbers (visitors, identified, budget used, revenue…) are defined in several places that disagree. This SPEC asks for two things: (1) one written home for every named rule and threshold, guarded so backend and frontend cannot drift apart, and (2) one shared calculation per headline number that every screen, email digest and the AI assistant reads from. Founder decisions are locked: existing dashboard numbers keep their values and get distinct names; the daily budget meter means **successful identifications**, and the gate that blocks resolution moves to that same meaning — a deliberate behaviour change on the quota/billing surface, flagged high-risk for later phases. Outreach-safety guards and tenant isolation do not change.

---

## Summary

Today Beam tells users and its own AI assistant things that are not true ("identity is resolved only at intent 40+" — the real floor is 20), shows two different "budget used" numbers for the same daily limit, and counts "identified visitors" at least six different ways depending on which screen you look at. None of this is a bug in one place; it is the same meaning written down many times with no single owner. This work writes each meaning down **once** — thresholds, named visitor states, and each headline number — and makes every surface read from that one place. The payoff: any label or number on the dashboard, in a digest email, or in the assistant's answer can be traced back to one definition, and when two definitions genuinely differ, they get different names instead of sharing a word. Nothing about who Beam is allowed to email changes. One thing about quotas does change, on purpose: the daily budget will count successes, not attempts, in both the meter the user sees and the gate that blocks resolution.

## User Stories / Jobs To Be Done

1. **As the founder**, I want every threshold and named rule (what makes a visitor "qualified", "hot", "human", "eligible for resolution") to live in one place, so that when I change a rule I change it once and it is true everywhere.
2. **As the founder**, I want a loud failure when the backend and the dashboard disagree about a threshold or a vocabulary term, so that drift is caught before a user sees it.
3. **As a site owner reading the dashboard**, I want the "visitors / identified / qualified" numbers on the Overview, the KPI funnel, the trend chart and my daily digest email to carry names that tell me which population and window they count, so that two numbers with the same name are always the same number.
4. **As a site owner**, I want the budget meter to mean one thing — how many visitors Beam successfully identified today — and I want Beam to stop identifying exactly when that meter is full, so that I am never told "you have budget left" while Beam is actually refusing to identify anyone.
5. **As a site owner asking the AI assistant a question**, I want its stated product rules and the numbers it quotes to be the same rules and numbers the dashboard shows, so that the assistant does not contradict the product.
6. **As a site owner**, I want the words "hot" and "qualified" to mean one thing each, so that a "hot contact" and a "hot visitor" are not two unrelated ideas wearing the same label.
7. **As an engineer adding a new screen, digest or AI tool**, I want to pull "identified visitors for this site" from a shared definition rather than re-deriving it, so that new surfaces cannot silently invent a seventh meaning.

## What The User Wants (Behavioral Outcomes)

**Definitions registry**

- Every named visitor state Beam uses (at minimum: *human visitor*, *identified*, *candidate*, *enriched*, *qualified*, *high intent*, *resolution-eligible*, *recently active contact*) has exactly one written definition, with its threshold value and a one-line plain-English meaning.
- The four intent bands are named in the registry (locked by OQ-3): **resolution floor = 20**, **high intent = 40** (the "qualified"/"hot visitor" bar), **deep-signal = 60** (social/content gate), **display: strong = 70** (the strongest dashboard colour band). No threshold number appears "loose" in product logic without a name. No band's *value* changes.
- "Hot contact" (an imported contact active in the last 7 days) is renamed **"recently active contact"** everywhere it is shown; "hot" is reserved for the intent-based visitor meaning.
- Where the dashboard needs the same threshold or vocabulary as the backend, the two are checked against each other automatically; a mismatch fails the build/test run loudly rather than shipping.
- Retired vocabulary (`verified`, `provider_candidate`) no longer drives any visible dashboard behaviour.
- The assistant's stated product rules and the visitor page's explanatory copy match the registry (specifically: the false "intent 40+ unlocks resolution" statement is replaced with the true rule — floor 20, with the documented waivers).

**Metrics layer**

- Each headline number below is computed by **one** shared definition, and every surface that shows that number uses it:
  visitors · identified · candidates · enriched · qualified / high-intent · identified today and daily budget used · conversions · attributed revenue · pending drafts.
- Surfaces covered: dashboard Overview, KPI funnel, trend chart (timeseries), daily digest email, outcome digest, AI assistant site summary and tools.
- **Two metric families, distinct names, no value change (locked by OQ-1 = B).** The Overview family keeps counting human visitors only, all-time. The KPI-funnel and trend-chart family keeps counting as it does today: all rows including imported contacts, 30-day window. Each family gets its own name on screen and in the registry (for example "Identified" vs "Identified (30d, all sources)" — exact wording is a design choice for later phases). The same label is never used for two different calculations, and **no number a user sees today changes value** because of this work's naming.
- Every shared number is always scoped to the requesting user's own sites; a shared definition cannot return another tenant's rows.
- **Budget meter and gate mean successes (locked by OQ-2 = B).** "Budget used today" = number of visitors successfully identified today. The gate that decides whether Beam may try to identify the next visitor uses that same count. This is a **deliberate behaviour change**: today the gate counts distinct visitors *attempted*, so a site can be blocked while the meter shows room. After this work, a site is blocked exactly when the meter is full — and not before.
  - Plain-language consequence: **failed attempts no longer consume the daily budget.** A day with many lookups that find no one will not hit the daily limit, so paid provider calls on no-match are no longer capped by this meter. The existing per-provider budget caps and the 30-day no-retry rule still apply; whether an additional attempt/spend ceiling is needed is an **open risk** flagged below, not decided here.
- The monthly plan-usage counter is read through one definition (its meaning is not redesigned here).

**Unchanged**

- Who Beam may email or reach out to does not change. The outreach-safety guard keeps its exact meaning.
- Tenant isolation does not change.
- No threshold value changes; no new thresholds are introduced.
- The daily cap *value* per site does not change — only what is counted against it.

## Flow / State Diagram

**Today — many writers, no owner**

```
  kpi.py ──"HIGH_INTENT=40"──┐
  hot_alert.py ──"40"────────┤        dashboard Overview ── all-time, human-only
  conviction.py ──"40"───────┼──?──   KPI funnel ────────── 30-day, all sources
  social gate ──"60"─────────┤        trend chart ───────── 30-day, all sources
  visitors UI ──"70 = high"──┤        daily digest ──────── human-only, by resolved_at
  assistant prompt ─"40 to   ┘        assistant snapshot ── own exclusion list
    resolve" (false; floor 20)
  budget GATE = attempts   ≠   budget METER = successes   → blocked while "room left"
```

**Target — one registry, one metric per name**

```
            ┌──────────────────────────────────┐
            │  DEFINITIONS REGISTRY            │
            │  bands: resolution floor 20,     │
            │   high intent 40, deep-signal 60,│
            │   display: strong 70             │
            │  predicates: human, identified,  │
            │   candidate, enriched, qualified,│
            │   resolution-eligible,           │
            │   recently active contact        │
            └────────┬───────────────┬─────────┘
                     │               │ drift guard
                     │               ▼
                     │        dashboard constants  ── mismatch? ──> BUILD/TEST FAILS LOUDLY
                     ▼
            ┌──────────────────────────────────────────────┐
            │  METRICS LAYER (per site, tenant-scoped)     │
            │  Family A (human-only, all-time):            │
            │    visitors, identified, candidates, enriched│
            │  Family B (all sources, 30d):                │
            │    funnel + trend counts  (values unchanged) │
            │  Shared: identified-today = budget-used,     │
            │    qualified, conversions, revenue, drafts   │
            └──┬──────┬──────┬──────┬──────┬───────────────┘
               ▼      ▼      ▼      ▼      ▼
           Overview  KPI   Trend  Digests  Assistant
            (A)    (B)    (B)    (A)      (rules + A)
```

**User journey — a number on screen**

```
[user sees "Identified: 42" on Overview]
        │
        ▼
{open KPI funnel / trend / digest / ask assistant for the same site}
        │
        ├─ same NAME  ──> same number (42)                       ← required
        │
        └─ Family-B number ──> different NAME, today's value kept
                                 (e.g. "Identified (30d, all sources)")  ← required
```

**Budget meter and gate (after OQ-2)**

```
[visitor eligible for resolution]
        │
        ▼
{successes today < daily cap?} ──no──> [blocked; meter shows "full"]
        │ yes
        ▼
[attempt lookup] ──match──> [identified; successes +1; meter +1]
        │
        └──no match──> [not counted against daily budget]  ← behaviour change
                        (per-provider caps + 30-day no-retry still apply)
```

## Acceptance Criteria (Testable Outcomes)

Each criterion names the gate that proves it and the strategy (Fully-Automated / Hybrid / Agent-Probe). Scenario names come from the existing unit and integration lanes recorded in the test context router (unit lane: `tests/unit`; integration lane: `tests/integration`, needs local Postgres + Redis; Playwright for the dashboard).

**Registry**

- **AC-1** Every intent threshold used by product logic (20, 40, 60, 70) is defined once in the registry under its locked name (resolution floor / high intent / deep-signal / display: strong); no other place in backend product logic declares its own copy; no band value changes.
  - proven by: new unit gate "threshold single-source" — scans product modules for loose intent-threshold declarations outside the registry and fails on any hit (same shape as the existing drift-guard test for plan site limits); asserts the four registry values equal 20/40/60/70.
  - strategy: Fully-Automated

- **AC-2** Backend and dashboard agree on every shared threshold and vocabulary term; a deliberate mismatch fails the automated check.
  - proven by: new unit gate "backend↔frontend drift guard" pairing the registry values with the dashboard constants (extends the `test_site_limit` drift-guard pattern); negative case: temporarily perturbed value must fail.
  - strategy: Fully-Automated

- **AC-3** The named predicates *human visitor*, *identified*, *candidate*, *enriched*, *resolution-eligible* each have exactly one definition, and every surface that classifies visitors uses it — no inline string comparison against identity status outside the definition.
  - proven by: existing `test_identity_classification` unit lane extended with a "no inline identity_status comparison" scan over the known bypass sites; `test_dashboard_overview` + `test_timeseries_endpoint` integration lanes assert the shared predicate is applied where that family uses it.
  - strategy: Fully-Automated

- **AC-4** The dashboard no longer branches on retired vocabulary (`verified`, `provider_candidate`); visitor list and visitor detail render identified/candidate states correctly.
  - proven by: web lint + a unit-level string scan for retired vocabulary in dashboard sources (Fully-Automated); Playwright `visitors.spec` render leg for identified vs candidate rows (Hybrid — currently CONDITIONAL on the Clerk auth-harness known-gap).
  - strategy: Hybrid

- **AC-5** The assistant's stated product rules say that resolution needs intent at or above the real floor (20, with the documented waivers), not 40; the visitor-detail "anonymous" explanation says the same.
  - proven by: `test_ai_ask` integration lane asserts the prompt rules text contains the registry's floor and not "40" for resolution; unit string gate on the visitor page copy against the registry value.
  - strategy: Fully-Automated

- **AC-6** "Hot contact" is renamed "recently active contact" on every surface (contacts list, alerts, digests, assistant); "hot" appears only for the intent-based visitor meaning.
  - proven by: unit gate over the contacts and hot-alert label sources against the registry names; string scan asserts no remaining "hot contact" label; `test_daily_digest` / `test_outcome_digest` snapshots updated and green.
  - strategy: Fully-Automated

**Metrics layer**

- **AC-7** For a given site and moment, any metric that carries the **same** name reports the **same** value on Overview, KPI funnel, trend chart (latest bucket), daily digest and assistant site summary.
  - proven by: integration gate "cross-surface metric parity" — seeds one site with a mixed population (human, agent-derived, abuse-flagged, imported contact, candidate, identified, 30d-old and older rows) and asserts equal values per name across `test_dashboard_overview`, `test_timeseries_endpoint`, `test_daily_digest`, and the assistant snapshot.
  - strategy: Fully-Automated

- **AC-8** The Overview family (human-only, all-time) and the funnel/trend family (all sources, 30-day) carry distinct names; no label is reused for two calculations.
  - proven by: same parity fixture — for the identified / visitors / qualified pairs, assert distinct registry names and that each name resolves to exactly one definition.
  - strategy: Fully-Automated

- **AC-9** No headline number a user sees today changes value because of naming/unification: with the mixed-population fixture, Overview, KPI funnel, trend chart and digest values after the change equal the values the current code produces.
  - proven by: integration regression gate "value snapshot" — captures the pre-change values from the same fixture (recorded before EXECUTE) and asserts equality after; `test_timeseries` unit lane and `test_dashboard_overview` unchanged except for renamed keys.
  - strategy: Fully-Automated

- **AC-10** Each of the nine headline numbers (visitors, identified, candidates, enriched, qualified/high-intent, identified-today / budget-used, conversions, attributed revenue, pending drafts) is produced by exactly one shared definition per family; the former duplicate copies (Overview vs dashboard router, three conversion copies, three pending-draft copies) are gone.
  - proven by: unit gate "one definition per metric" — each surface's metric call resolves to the shared definition (import-level assertion), plus existing `test_outcomes_report`, `test_outcome_digest`, `test_daily_digest` lanes still green.
  - strategy: Fully-Automated

- **AC-11** Every shared metric is tenant-scoped: a request for site A by user B (who does not own A) returns nothing / not-found, never A's counts; no shared definition can be called without a site scope.
  - proven by: integration gate "metric tenant isolation" — two users, two sites, cross-call every shared metric; extends `test_dashboard_overview` and `test_usage_limits` isolation cases.
  - strategy: Fully-Automated

- **AC-12** The budget meter and the resolution gate both count **successful identifications today**: with a site seeded at exactly the daily cap of successes, the meter shows "full" and the gate blocks; with a site seeded at the cap of *attempts* but fewer successes, the meter shows room **and the gate allows** the next attempt.
  - proven by: `test_usage_limits` integration lane extended with both boundary fixtures (successes-at-cap → blocked; attempts-at-cap-but-successes-below → allowed); asserts meter value == gate count in both.
  - strategy: Fully-Automated

- **AC-13** (Behaviour-change gate) A no-match lookup does not increase the daily budget used; the per-provider budget caps and the 30-day no-retry rule still apply to that visitor exactly as today.
  - proven by: `test_usage_limits` + resolution-eligibility integration fixtures — N no-match attempts leave budget-used at 0 while the provider-cap and no-retry assertions stay green unchanged. Must run with real Postgres + Redis (flag-ON path, not mock-only).
  - strategy: Fully-Automated

- **AC-14** The "owned vs paid coverage" ratio counts visitors, not usage-log rows (or is renamed to say it counts calls) — the label and the calculation match.
  - proven by: `test_costs` integration lane with a fixture where one visitor incurs several provider calls; assert the label/definition agree.
  - strategy: Fully-Automated

- **AC-15** The daily digest's "identified today" figure equals the Overview's "identified today" / budget-used figure for the same site and day.
  - proven by: `test_daily_digest` unit lane + `test_dashboard_overview` integration lane sharing one fixture.
  - strategy: Fully-Automated

**Safety / no-regression**

- **AC-16** The outreach-safety guard (who may be emailed) keeps its exact current behaviour: agent-derived, abuse-flagged, and non-emailable identity sources remain excluded; no shared metric or registry change alters its inputs or outputs.
  - proven by: existing `test_agent_origin_exclusion` and `test_identity_classification` unit lanes unchanged and green; a diff gate asserts the guard's definition is byte-identical to before.
  - strategy: Fully-Automated

- **AC-17** Daily cap *values*, the resolution waivers (first-win boost, owner-domain US-wide), per-provider budget caps and the 30-day no-retry rule keep their values and behaviour; only the daily gate's counting basis (AC-12/13) and where values are read from change.
  - proven by: existing resolution-eligibility lanes green with no fixture edits; `test_usage_limits` cap-value cases unchanged.
  - strategy: Fully-Automated

- **AC-18** Full unit and integration lanes stay green at or above the current baseline (unit 3028 passed / 2 skipped; integration 537 passed as last measured) with no newly skipped tests.
  - proven by: full-lane runs per the test context router commands.
  - strategy: Fully-Automated

- **AC-19** The quota-gate behaviour change (AC-13) and the renames are recorded as a changelog entry; no in-product note is shown (locked by OQ-4).
  - proven by: changelog entry present and reviewed at closeout (documentation gate; no runtime surface, so no automated gate — not vacuous because there is nothing to execute).
  - strategy: Agent-Probe (review-only)

## Out Of Scope

Later roadmap steps — listed so no one expands into them here:

- **Page taxonomy unification** — one shared classification of page types (pricing, docs, blog…) across intent scoring, roster ranking and agent signals.
- **Contributing factors / explainability** — storing *why* a visitor got its intent or ICP-fit score.
- **LLM grounding beyond this SPEC** — code-enforced refusal when data is absent, structured segment rules; here the assistant only gets corrected stated rules and reads the shared numbers.
- **Sensitive-category guard (GDPR Art. 9)** — refusing to infer or store special-category data.
- **Embeddings / semantic ICP fit** — tracked separately in the icp-fit-semantic plan.

Also not in scope:

- Changing any threshold **value** (20/40/60/70) — naming and unifying only.
- Changing who is emailable or any outreach-safety rule.
- Adding the Overview's human-only filter to the KPI funnel or trend chart (founder chose to keep both families as they are, with distinct names).
- Designing a separate attempt/spend ceiling to replace what the attempts-based gate used to provide — flagged as an open risk below for INNOVATE/PLAN and the founder; not decided or built here.
- Redesigning monthly plan usage or billing.
- Backfilling or migrating historical data; no schema change is required by this SPEC (if INNOVATE finds one necessary, it must come back as a SPEC gap).
- Measuring divergence 4 on real production data (moot for value changes now that OQ-1 keeps both families; still useful context).

## Constraints

**User-stated (locked 10-10-26)**

- Meaning written once, read everywhere; failures must be loud (a drift is a failed check, not a log line).
- Any number or label must be traceable to one definition.
- Cover only roadmap steps 1 and 2.
- OQ-1 = B: KPI/trend keep today's population and window; Overview keeps human-only all-time; distinct names; no headline value changes.
- OQ-2 = B: budget meter = successful identifications; gate moves to the same count (behaviour change, accepted).
- OQ-3 = A: four bands named; "hot contact" → "recently active contact".
- OQ-4 = changelog entry only; no in-product note.

**Risk class — downstream phases must treat this as high-risk**

- **billing / credits:** the daily-budget gate changes what it counts. INNOVATE/PLAN/VALIDATE must apply the high-risk execution handoff (manual-first evidence pack) and prove the gate change with the flag-ON / real-infra path, not mock-only evidence.

**System / process**

- Outreach safety: AI drafts, human approves and sends; never auto-send. The emailability guard is a frozen surface.
- Multi-tenancy: every user-facing query filters to the user's own sites; unknown/foreign ids return not-found, never a leak.
- No PII in logs; registry notes and metric names must not embed visitor data.
- Repo environment points at production for database commands — all verification runs against local/disposable infrastructure only; no migrations are expected from this work.
- Flag-OFF-only evidence is vacuous: any flag-gated change must be proven with the flag ON (lesson from marketing-claims-gap and ip-org).

**Technical boundaries from research**

- Existing good homes already exist for identified/candidate/emailable, the human-only predicate, the daily cap value, and the resolution floor — the registry should absorb or point to them, not create a second copy.
- A Python↔TypeScript drift-guard test pattern already exists (plan site limits) and should be the model for the threshold guard.
- The assistant's site snapshot is already shared between a prompt and a tool — the metrics layer extends that pattern rather than replacing it.
- Imported contacts are created as "identified" with zero pageviews and a fresh last-seen, so they enter KPI/trend counts today — and, per OQ-1, continue to.
- Monthly plan usage is a bare counter incremented at three places; this SPEC requires it to be read through one definition but does not redesign plan billing.

## Open Questions

None — all four resolved by the founder on 10-10-26 (answers recorded under Constraints and Background).

**Open risk (flagged, not blocking — for INNOVATE/PLAN and the founder):**

| # | Risk | Why it matters | Owner |
|---|---|---|---|
| R-1 | With the daily gate counting successes (OQ-2), failed lookups no longer consume daily budget. Is a separate **attempt or spend ceiling** needed so that a run of no-match lookups cannot drive uncapped paid provider calls on one site? | Today the attempts-based gate incidentally capped provider spend per site per day. Per-provider budget caps and the 30-day no-retry rule remain, but they are not per-site-per-day. | INNOVATE to surface options; founder to decide; PLAN to record the decision. Not built under this SPEC. |

## Background / Research Findings

Key facts from RESEARCH (file:line verified by the research agent; spot-checked here) that shaped the requirements. Engineer-facing detail lives here deliberately.

**Founder decisions (10-10-26)**

| # | Decision | Effect on this SPEC |
|---|---|---|
| OQ-1 | **B** — keep KPI/trend as today (all sources, 30-day); Overview human-only all-time; distinct names; no value change | AC-7/8/9 shaped as naming + value-snapshot gates; no human-only filter added to funnel/trend |
| OQ-2 | **B** — meter = successes; gate moves to successes | AC-12/13 gate change; billing/credits high-risk class; risk R-1 flagged |
| OQ-3 | **A** — name all four bands; "hot contact" → "recently active contact" | AC-1, AC-6 |
| OQ-4 | changelog only, no in-product note | AC-19 |

**Good existing homes (absorb, don't duplicate)**

- `apps/api/services/identity_classification.py:15-60,92-154` — identified / candidate / emailable; single source, 6 call sites.
- `apps/api/services/agent_visitor_filters.py:19-65` — shared human-only SQL predicate, used by only 8 modules.
- `apps/api/services/usage_limits.py:55-66` — `get_site_daily_budget` is already the single cap value for both meters.
- `apps/api/models/visitor.py:286-305` — `RESOLUTION_MIN_INTENT = 20` + waivers (`resolution_intent_filter`); its own comment says the 40 display bar is deliberately decoupled.
- `apps/api/services/billing.py:22-25` — the Python↔TS drift-guard pattern (`tests/unit/test_site_limit.py`).
- `apps/api/agents/workspace_tools.py:49-55` — `site_snapshot` already shared by a prompt and a tool.

**Divergence 1 — wrong stated rule.** `routers/ai.py:66-73,84` tells the model resolution needs intent ≥ 40; the real floor is 20. `apps/web/src/app/dashboard/visitors/[visitorId]/page.tsx:804` tells users "Intent 40+ unlocks resolution". `kpi.py:24` and `hot_alert.py:25` comments claim 40 is "the same bar as the resolution sweep" — false.

**Divergence 2 — thresholds declared many times.** 40 in `kpi.py:25`, `hot_alert.py:26`, `conviction.py:22`; 60 in `social_intelligence.py:24` and `tasks/resolution_tasks.py:142`; UI "high" colour at 70 in `visitors/page.tsx:52`. "Hot contact" (`routers/hot_contacts.py:37,79-94` — imported contact active in 7 days) vs "hot visitor" (`hot_alert.py:34-46` — US + intent ≥ 40). "Qualified" exists only in comments (`kpi.py:24,31,63-77`).

**Divergence 3 — predicate bypasses.** Inline `identity_status == "identified"` at `kpi.py:55,67,76`; `timeseries.py:52,57`; `routers/dashboard.py:102`; `visitors_helpers.py:179`; `identity_resolver.py:487`; `agents/campaign_planner.py:146`. Frontend still branches on retired `verified` / `provider_candidate`: `visitors/page.tsx:402,501-504`; `visitors/[visitorId]/page.tsx:505-507`.

**Divergence 4 — different populations and windows.** KPI funnel (`kpi.py:43-98`) and timeseries (`timeseries.py:49-74`) have no human-only filter and use a 30-day last-seen window; Overview stats (`visitors_helpers.py:160-240`, hand-copied at `routers/dashboard.py:95-141` with a comment at :70-71 saying it must stay identical) apply human-only, all-time. Imported contacts are created `identified` with `last_seen=now` and zero pageviews (`contact_importer.py:227-229`), so they enter KPI counts. Read from code; not measured on data. **Resolved by OQ-1 = B: both families stay, distinctly named.**

**Divergence 5 — two budget meters.** Gate counts distinct visitors attempted (`usage_limits.py:69-89`); dashboard shows successes by `IdentifiedVisitor.resolved_at` (`usage_limits.py:92-101,128-138`; `dashboard.py:156-166,220-224`). **Resolved by OQ-2 = B: gate moves to successes — behaviour change on the quota surface.** Monthly plan usage is a bare integer incremented at `billing.py:163-170`, `visitors.py:975`, `resolution_tasks.py:135`, `resolution_runner.py:178`. `routers/costs.py:62-105` counts `api_usage_logs` rows, so "owned vs paid coverage" is a row ratio, not a visitor ratio.

**Other duplicated counts.** `daily_digest.py:258-296` (identified = resolved_at, human-only); `workspace_tools.py:250-269` (hand-rolled exclusion: abuse-flagged + agent-derived only); conversions / attributed revenue in three copies (`dashboard.py:176-196`, `routers/outcomes.py:222-234`, `outcome_digest.py:264-274`); pending drafts in three copies (`ai.py:105-111`, `ai.py:138-144`, `workspace_tools.py:278-284`).

**Neighbouring plans (no overlap in scope).** `process/features/visitors-identity/active/identity-vocab-reconcile_07-08-26/` (identified/candidate vocabulary — executed, accepted); `process/features/campaigns-outreach/active/icp-fit-semantic_18-08-26/` (embedding ICP fit — unbuilt, out of scope here). No existing plan covers a registry or metrics layer.

**Unverified by research (carry as known-gaps into INNOVATE/PLAN).** Contents of `tests/` beyond file names listed in the test router; whether divergence 4 is visible on real data; production state of `ai_ask_tools_enabled`; whether any site today is regularly blocked by the attempts-based gate (sizes the real-world impact of OQ-2 and risk R-1).

**Existing test lanes the acceptance criteria lean on** (from `process/context/tests/all-tests.md` + `ls tests/`): unit — `test_identity_classification`, `test_agent_origin_exclusion`, `test_site_limit`, `test_timeseries`, `test_daily_digest`, `test_outcome_digest`; integration — `test_dashboard_overview`, `test_timeseries_endpoint`, `test_usage_limits`, `test_ai_ask`, `test_costs`, `test_outcomes_report`, `test_outcome_digest`; Playwright — `apps/web/e2e/visitors.spec.ts` (Clerk auth-harness known-gap keeps UI legs CONDITIONAL).

**Founder's framing (verbatim intent):** "Beam's vocabulary and numbers are defined implicitly and in duplicate. … meaning written down once and read everywhere, so failures are loud and any number or label can be traced to its definition."
