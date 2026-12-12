---
name: plan:outbound-prospecting-phase-06-warm-outbound
description: "Outbound Prospecting — Phase 6: warm outbound from inbound — qualifying visit triggers up to three verified ICP people at the visitor's company, drafted with page context and the booking-URL CTA, through identical cold-outbound gates"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: plan
  feature: outbound-prospecting
  phase: 6
---

# Phase 6 — Warm Outbound From Inbound

**Program:** outbound-prospecting
**Umbrella plan:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting-umbrella_PLAN_05-09-26.md`
**Date**: 05-09-26
**Status**: ⏳ PLANNED
**Complexity**: COMPLEX (phase of a phase program)
**Phase status:** ⏳ PLANNED
**Report destination:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-06-warm-outbound_REPORT_05-09-26.md`
**Execute anchor:** this file is the primary execute anchor for this phase; supporting phase files (context only, never execute targets) are the umbrella plan and `phase-blast-radius-registry.md`.
**depends-on:** Phase 4b + Phase 5 (and transitively Phases 1, 2, 3, 4a). Requires **both SKUs** on the workspace.

---

## TL;DR

Phase 6 is the differentiator and the only place the two SKUs touch. Session goal, observable:
**in a workspace holding both SKUs, a qualifying inbound visit produces up to three verified,
provenance-carrying ICP people at that visitor's company, drafted with a reference to the pages the
visitor actually read and the site's booking URL as the CTA, routed into an ordinary Phase 4a
campaign for the same three approvals — and no configuration makes the identified visitor the
recipient.**

The critical property is one-directional: the inbound visit is a **trigger and a context source
only**. Four design consequences follow, and they are what this plan mostly spends its words on:

1. **Ranking is an entry-gate decision, not an assumption.**
   `apps/api/services/roster_ranking.py` is **confirmed absent from `main`** (checked 05-09-26). The
   entry gate re-checks importability on the working branch; if absent, Phase 6 ships a small
   deterministic in-phase ranker (page→role affinity + geo) inside `company_people.py` and reuses
   Phase 3's `services/outbound/ranking.py` read-only for the ICP-fit component. **No new ranking
   file is created** — that keeps Phase 3's blast-radius claim intact.
2. **Nothing is persisted with a `site_id`.** The umbrella's hard constraint is absolute: every
   outbound table keys on `workspace_id` and none carries `site_id`. So warm suggestions are
   **computed on demand and never stored as their own table**; page context reaches the campaign as
   sanitized *text* in Phase 4a's existing JSONB, and the CTA reaches it as a *string* copied from
   `sites.booking_url`. Phase 6 therefore ships **no migration** (the registry allows one "ONLY if
   genuinely required" — it is not).
3. **No scheduler registration.** Phase 6's sweep is invoked on demand
   (`POST /api/v1/outbound/warm/{workspace_id}/scan`) rather than registered in
   `apps/api/jobs/scheduler.py`, which no phase owns and Phase 4b also needs. See Conflicts.
4. **Warm adds no gate and removes none.** Every cold-outbound gate applies byte-identically; the
   proof is structural (Phase 6 calls Phase 4a's approval/send path, it does not re-implement it)
   plus an adversarial test suite.

---

## Overview

A qualifying visit on an inbound site surfaces up to three verified ICP-matching people at the
visitor's company, with provenance, and drafts a message that references the visited page. The
company→people step runs entirely through the Phase 2 provider registry and the Phase 1 prospect
store; nothing about this phase relaxes approval, jurisdiction, suppression, mailbox or credit rules.

Context: `process/context/all-context.md` (roster-precision status, the `is_emailable_identity`
guardrail, `Visitor.pages_visited` semantics), `process/context/tests/all-tests.md`.

---

## Entry Gate

- Phase 4b exit gate green **and** Phase 5 exit gate green.
- The workspace has **both** SKUs (inbound plan on the owner + `workspaces.outbound_plan` set by
  Phase 5's webhook).
- **Ranker check (run first, at RESEARCH, record the answer in the phase report):**

```bash
# Read-only importability probe. Run from the repo root on the WORKING branch.
test -f apps/api/services/roster_ranking.py && echo PRESENT || echo ABSENT
.venv/bin/python -c "import apps.api.services.roster_ranking as r; print(sorted(n for n in dir(r) if not n.startswith('_')))" 2>&1 | tail -3
```

  - **PRESENT and importable** ⇒ import it read-only for the person-level ordering; never edit it.
  - **ABSENT (the state on `main` as of 05-09-26)** ⇒ ship the in-phase deterministic ranker
    (Step B3). This is the expected path; plan and test for it as the default, and treat the
    roster branch as the exception.

**Depends-on:** Phase 4b + Phase 5.

---

## SPEC Acceptance Criteria This Phase Proves

| AC | Contribution | proven by | strategy |
|---|---|---|---|
| AC-20 | Qualifying visit ⇒ up to three verified ICP people at that company with provenance; draft references the visited page; the visitor identity is never the recipient; all cold gates identical. | `test_warm_outbound_journey.py::test_full_warm_journey_mock` + `test_warm_never_targets_visitor.py` | Fully-Automated |
| AC-8 | Reinforced: nothing in this phase makes any identified visitor emailable; `is_emailable_identity` is untouched. | `test_warm_never_targets_visitor.py::test_guard_module_untouched_and_never_imported_for_write` | Fully-Automated |
| AC-9 | Reinforced: the trigger reads inbound data and never writes prospect data into any shared store. | `test_warm_outbound_journey.py::test_shared_store_row_counts_unchanged` | Fully-Automated |
| AC-11 | Reinforced on the warm path: a DE/VN person at the company is refused identically to cold. | `test_warm_trigger.py::test_warm_path_reuses_list_builder_jurisdiction` | Fully-Automated |
| AC-19 | Flag-off ⇒ warm routes 404 and the warm screen is absent; flag-on + mock ⇒ full journey, zero network. | `test_warm_outbound_journey.py::test_flag_off_404_and_flag_on_mock_journey` | Fully-Automated |

Every criterion above names a proving scenario and exactly one strategy. No criterion in this phase
is carried on Known-Gap alone.

---

## Scope

**In scope**

- Qualifying-visit trigger definition (both-SKU precondition + a qualifying rule over inbound data,
  strictly read-only).
- Company → up-to-three-people resolution via the Phase 2 registry, with verification and provenance
  identical to cold search.
- Ranking per the entry gate (roster ranker if present, else the in-phase deterministic ranker).
- Draft generation referencing the visited pages, through Phase 4a's `agents/outbound_planner.py`
  and its token whitelist, with `sites.booking_url` as the CTA.
- Routing the result into the existing cold-outbound approval + send path, unchanged.
- Explicit non-recipient guarantees: behavioural, structural (import graph) and adversarial.
- A warm screen under `/dashboard/outbound/warm`.

**Out of scope**

- Any change to the identity resolver, `is_emailable_identity`, `identity_classification.py`, or any
  inbound visitor surface.
- Any new gate, bypass, or "warm" exception to approval / jurisdiction / suppression / cap rules.
- Editing `roster_ranking.py` (if present), Phase 3's `ranking.py`, or Phase 4a's planner/sender.
- A scheduled background sweep (see Conflict 2) and any autonomy/auto-send path.
- Any migration or new table.

---

## Blast Radius

Claimed in `phase-blast-radius-registry.md` § Phase 6.

| Path | Action | Note |
|---|---|---|
| `apps/api/services/outbound/warm_trigger.py` | CREATE | registry-claimed; qualifying-visit rule, read-only over inbound data |
| `apps/api/services/outbound/company_people.py` | CREATE | registry-claimed; company → ≤3 verified people + the in-phase ranker |
| `apps/api/routers/outbound_warm.py` | CREATE | registry-claimed |
| `apps/api/tasks/outbound_warm.py` | CREATE | registry-claimed; the scan callable, **invoked on demand, not scheduled** |
| `apps/api/main.py` | MODIFY (append one mount, **last**) | registry: Phase 6 is the final appender |
| `apps/web/src/app/dashboard/outbound/warm/**` | CREATE | registry-claimed; nests inside Phase 3's `outbound/layout.tsx` |
| `apps/web/src/lib/api-types.ts` | MODIFY (append, **last**) | never rewrite an earlier phase's append |
| `apps/web/src/lib/api.ts` | MODIFY (append, **last**) | same rule |
| `apps/web/src/app/dashboard/layout.tsx` | MODIFY (append nav entries, **last**) | added to the registry arbitration table 05-09-26 (C8); append to Phase 3's `OUTBOUND_ITEMS` group only |
| `apps/api/jobs/scheduler.py` | **NOT CLAIMED** | Phase 6 registers no job; `scan_workspace` is invoked on demand. Sole owner is Phase 4b (05-09-26 arbitration, C9) |
| `tests/unit/test_warm_trigger.py` | CREATE | registry-claimed |
| `tests/unit/test_warm_never_targets_visitor.py` | CREATE | registry-claimed |
| `tests/integration/test_warm_outbound_journey.py` | CREATE | registry-claimed |
| `apps/web/e2e/outbound-warm.spec.ts` | CREATE | **addition beyond the registry's list**; new file, claimed by no other phase |
| `apps/api/migrations/versions/<rev>_add_outbound_warm.py` | **NOT CREATED** | registry allows it "ONLY if genuinely required" — it is not; see TL;DR §2 |

READ-ONLY (imported or queried, never written or edited): inbound `visitors`, `identified_visitors`,
`companies`, `events`, `sites` tables; `apps/api/services/agent_visitor_filters.py`;
`apps/api/services/outbound/{ranking,list_builder,prospect_gate}.py`;
`apps/api/agents/{outbound_planner,prompt_safety}.py`; Phase 2's `services/prospecting/**`;
Phase 4a's campaign/approval/sender services; `apps/api/services/roster_ranking.py` if present.

**Risk class:** **trust boundary** (inbound↔outbound data adjacency) — the one high-risk class
present. No schema, no auth change, no secrets, no billing surface, no public unauthenticated route.
Per the umbrella's rules a trust-boundary phase requires a hybrid-minimum gate; here the trust
boundary is proven at the **Fully-Automated** tier (behavioural + structural), which is stronger, so
no known-gap rationale is needed. Blast radius ≈ 8 new files + 3 append-only modifications.

---

## Potential Blast Radius Conflicts

### Conflict 1 — none for ranking (resolved by design)

Phase 3 owns `apps/api/services/outbound/ranking.py`. Phase 6 needs person ordering but **does not
take that file**: it imports `rank_candidates` / `icp_to_site_profile` read-only and adds its
page→role-affinity and geo components as private helpers inside its own `company_people.py`.
Recorded here so a future reader does not "fix" this by editing Phase 3's module.

### Conflict 2 — the scheduler entry point (`apps/api/jobs/scheduler.py`)

- **Need:** a periodic warm scan would naturally register a job here.
- **Blocker:** `apps/api/jobs/scheduler.py` is claimed by **no phase** in the registry, and Phase 4b's
  thread polling plausibly needs it too. Taking it would risk a silent collision with a parallel
  phase.
- **RESOLVED 05-09-26 (outer-PLAN consistency review):** the registry now assigns
  `apps/api/jobs/scheduler.py` to **Phase 4b as sole owner** — 4b's Step C1 does register the
  thread-polling job, gated at both registration and runtime. Phase 6's decision below stands
  unchanged and is recorded in the registry's Phase 6 section as EXPLICITLY NOT CLAIMED, so there is
  no collision. See umbrella `## Pre-PVL Conflict Resolution` C9 / log item A9.
- **Resolution (chosen, unilateral, no arbitration needed):** Phase 6 ships **no scheduler
  registration**. `tasks/outbound_warm.py` exposes `async def scan_workspace(db, workspace_id) ->
  list[WarmSuggestion]`, invoked by the router on demand. This is also the better product shape —
  warm outbound is a human-approval surface, and a background sweep that pre-spends provider credits
  without a person asking would violate the fail-closed spend posture.
- **Follow-up:** if a scheduled scan is wanted later, it needs an explicit registry claim on
  `jobs/scheduler.py`. Record `outbound-warm-scheduled-scan_NOTE_{date}.md` at UPDATE PROCESS.

### Conflict 3 — page context vs the "no `site_id`" constraint

- **Need:** the draft must reference the pages the visitor read, which are inbound, site-scoped data.
- **Blocker:** every outbound table must key on `workspace_id` and carry no `site_id`.
- **Resolution (chosen):** page context crosses the wall as **sanitized text, not as a reference**.
  `warm_trigger` reads `Visitor.pages_visited` (JSONB list of paths) and `sites.booking_url`,
  passes both through `prompt_safety.clean_text`, and hands the *strings* to Phase 4a's planner.
  Nothing stores a site id, a visitor id, or a foreign key to either. Verified by a test asserting
  no outbound row created during a warm journey contains any inbound identifier.

---

## Implementation Checklist

Ordering is dependency-true. Run each step's gate before starting the next.

### Step A — Trigger

- [ ] **A1.** Create `apps/api/services/outbound/warm_trigger.py`. Public:
  `is_qualifying_visit(visitor, *, min_pageviews, min_intent) -> tuple[bool, str]` (pure — returns
  the decision **and** the reason, so the UI can explain a non-qualifying visit) and
  `async find_qualifying_visits(db, *, workspace_id, owner_user_id, limit) -> list[WarmTrigger]`.
- [ ] **A2.** Both-SKU precondition, checked **before any query**: the owner has an active inbound
  plan **and** `workspaces.outbound_plan` is set (Phase 5's column). Missing either ⇒ return `[]`
  and a 409-shaped "both SKUs required" payload at the router. **UNVERIFIED — the exact inbound-plan
  accessor is Phase 5's `get_effective_outbound_plan` sibling; confirm the inbound-side helper name
  in phase RESEARCH, never from memory.**
- [ ] **A3.** Qualifying rule (pure, all thresholds from settings appended inside Phase 2's config
  block): the visit is on a site owned by the workspace owner, `company_domain` is non-NULL,
  `total_pageviews >= outbound_warm_min_pageviews` (default 2), `intent_score >=
  outbound_warm_min_intent` (default 50.0), and the row is not excluded by any of
  `do_not_resolve`, `is_abuse_flagged`, `is_bot_suspect`, `is_agent_operated`,
  `is_internal_suspect`, or `source_agent_visit_id IS NOT NULL`.
- [ ] **A4.** Query composition uses `human_only_visitor_filter()` from
  `apps/api/services/agent_visitor_filters.py` — imported, never re-implemented. That module is the
  single choke point for agent-derived and phantom-contact exclusion; hand-copying its predicate is
  the failure mode it exists to prevent.
- [ ] **A5.** Read-only proof: `find_qualifying_visits` issues only `SELECT`s. Test by wrapping the
  session in a counting proxy and asserting zero `INSERT`/`UPDATE`/`DELETE` statements are emitted,
  **and** an AST test asserting `warm_trigger.py` contains no `db.add`, `db.commit`, `db.flush`,
  `sa.insert`, `sa.update`, or `sa.delete`.
- [ ] **A6.** Never log a visitor email, a company name, or a page path. Ids, hashes, and counts only.
- **Gate A:** `.venv/bin/python -m pytest tests/unit/test_warm_trigger.py -m unit -q` → 0 failed.

### Step B — Company → people

- [ ] **B1.** Create `apps/api/services/outbound/company_people.py`. Public:
  `async find_people_at_company(db, *, workspace_id, company_domain, icp, page_context, limit=3)
  -> CompanyPeopleResult`. `limit` is clamped to 3 by a module constant; a caller cannot raise it.
- [ ] **B2.** Resolution goes through the **Phase 2 registry** — the same call path cold search uses.
  Every returned person gets a verification pass and a provenance row via Phase 2's helpers; an
  address without a stored verification pass is surfaced but is **not sendable**
  (`is_sendable_prospect` returns False). Prospects are minted into Phase 1's `prospects` store,
  keyed on `workspace_id`, with the acquisition context recorded as `outbound:warm` — **never** into
  `beam_identity_graph`, `identified_visitors`, the identity co-op, or any other shared store.
- [ ] **B3.** Ranker, per the entry gate:
  - ICP-fit component: `from apps.api.services.outbound.ranking import icp_to_site_profile,
    rank_candidates` (Phase 3, read-only).
  - Person-level component: if `roster_ranking` imported successfully at entry, delegate to it;
    otherwise use the in-phase deterministic helpers `_page_role_affinity(pages, title) -> float`
    and `_geo_affinity(country_code, region) -> float` defined privately in this module.
  - `_page_role_affinity` is a pure lookup: a fixed, hard-coded page-keyword → role-keyword affinity
    table (e.g. `/pricing`, `/enterprise` → commercial/finance roles; `/docs`, `/api` → engineering
    roles; `/security`, `/compliance` → security/legal roles). No LLM, no config, no I/O.
  - Degradation rule mirrors `icp_fit.estimate_icp_fit`: a component that cannot score is dropped
    from **both** numerator and denominator — never scored as 0. Ties broken by a deterministic
    stable key so identical input yields identical order.
- [ ] **B4.** Jurisdiction and dedupe reuse Phase 3's `list_builder.build_list` **unchanged** —
  imported, never re-implemented, never given a "warm" parameter. This is what makes AC-11 parity
  structural rather than a promise.
- [ ] **B5.** Credit metering: every paid registry action is metered against the **outbound** credit
  meter via Phase 2's counter, and the fail-closed daily spend cap applies. A test asserts no inbound
  counter (`monthly_identified_count`, the per-site daily identification budget) moves during a warm
  journey.
- **Gate B:** `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/integration/test_warm_outbound_journey.py -m integration -q` → 0 failed.

### Step C — Draft, CTA, and routing into the cold path

- [ ] **C1.** Build the page-context block: `clean_text` each element of `Visitor.pages_visited`
  (cap ~8 paths), wrap in `prompt_safety.wrap_untrusted`, and pass to Phase 4a's
  `agents/outbound_planner.py`. Provider-derived person text goes through the same fence. Both
  customer-site paths and provider text are hostile input by the same rule as visitor text.
- [ ] **C2.** CTA: read `sites.booking_url` for the triggering site (read-only). If NULL, omit the
  CTA entirely — never synthesize a URL, never fall back to a Beam-owned link.
- [ ] **C3.** The draft is produced **only** through Phase 4a's planner and its token whitelist; an
  off-template token holds or suppresses exactly as in cold. Phase 6 adds no token and relaxes no
  whitelist rule.
- [ ] **C4.** Routing: the result becomes an ordinary Phase 4a outbound campaign + contacts, subject
  to the same three approvals (filter / list / template). Phase 6 creates **no** approval shortcut,
  no auto-approve, and no "warm" campaign type. Structural test: `outbound_warm.py` imports Phase
  4a's campaign-creation function and contains no approval-state write of its own.
- [ ] **C5.** Send-time gates are Phase 4a's, re-run unchanged: suppression (both scopes),
  role-address, jurisdiction, expiry, tombstone, mailbox daily cap.
- **Gate C:** same integration command as Gate B, plus
  `.venv/bin/python -m pytest tests/unit/test_warm_never_targets_visitor.py -m unit -q` → 0 failed.

### Step D — The non-recipient guarantee (three independent proofs)

- [ ] **D1. Behavioural.** Drive a full warm journey where the identified visitor's own address is a
  perfect ICP match at the same company, and assert it is never among the campaign's recipients.
- [ ] **D2. Structural (import graph).** AST test: no module under `services/outbound/` reachable
  from the warm path imports `identity_classification`, any `IdentifiedVisitor` write path,
  `beam_identity_graph`, `email_sender`, `campaign_sender`, or any `engage_*` module. This extends
  the umbrella's existing import tripwire to the warm modules.
- [ ] **D3. Adversarial sweep.** Parameterised test over the cartesian product of
  `{visitor has email / no email}` × `{visitor email == a found person's email / differs}` ×
  `{flag on / off}` × `{roster ranker present / absent}` × `{booking_url set / NULL}`, asserting the
  identified visitor is never a recipient in any cell and that `is_emailable_identity` is never
  called with a widened argument set.
- [ ] **D4.** `is_emailable_identity` and its tests/tripwires get **zero diff**. Assert byte-identity
  of `apps/api/services/identity_classification.py` against the branch base in the phase gate.
- **Gate D:** included in Gate C's unit command; all three proofs must be green independently.

### Step E — Web surface

Implementer for this step is **`vc-ui-ux-designer`** (fable), applying `vc-frontend-design`: reuse
the outbound section's established components from Phase 3 (`PageHeader`, `Card`, `Badge`,
`EmptyState`, `ErrorBanner`) and the provenance-first candidate card. Introduce no new design
language. Read the actual component source before writing any selector (Playwright rule 4).

- [ ] **E1.** `apps/web/src/app/dashboard/outbound/warm/page.tsx`, nested inside Phase 3's
  `outbound/layout.tsx`. Lists qualifying visits with, per row: the company, the pages read, and the
  suggested people — each rendered with the **same provenance-first card** as cold search. Never
  displays the identified visitor as a contactable row; the visitor appears as *context* only,
  visually distinct and non-actionable.
- [ ] **E2.** Both-SKU gate in the UI: without both SKUs the screen renders an explanatory state
  ("Warm outbound needs both the inbound and outbound plans"), never a broken or erroring page.
- [ ] **E3.** "Create campaign from these people" hands off into the existing Phase 4a approval flow.
  No approval control lives on the warm screen.
- [ ] **E4.** `data-testid` hooks: `warm-trigger-row`, `warm-suggested-person`, `warm-visitor-context`,
  `warm-both-skus-required`.
- [ ] **E5.** Append (last) to `apps/web/src/lib/api-types.ts`: `WarmTrigger`, `WarmSuggestedPerson`,
  `WarmScanResponse`; and to `apps/web/src/lib/api.ts`: `scanWarmOutbound(workspaceId)`,
  `createCampaignFromWarm(workspaceId, triggerId)`. Append-only — never rewrite Phase 3/4a/4b/5's
  earlier appends, and add the new types to the trailing re-export list.
- [ ] **E6.** Mount in `apps/api/main.py` (last append):
  `app.include_router(outbound_warm.router, prefix="/api/v1/outbound/warm", tags=["outbound"])`.
- **Gate E:** `cd apps/web && npm run lint` → 0 errors; TypeScript build clean.

### Step F — e2e

- [ ] **F1.** `apps/web/e2e/outbound-warm.spec.ts`. Auth from the existing harness
  (`e2e/auth.setup.ts` — legacy JWT as `demo@getbeam.fyi`, Clerk keys blanked by
  `playwright.config.ts`).
- [ ] **F2.** Legs, following the Playwright rules verbatim (no `waitForTimeout()` + `isVisible()`;
  `await expect(locator).toBeVisible({ timeout: 15_000 })`; `.first()` on any `.or()`; specific
  `data-testid` selectors):
  (a) `/dashboard/outbound/warm` renders and contains **no** `[data-testid="site-selector"]`.
  (b) Without both SKUs, `[data-testid="warm-both-skus-required"]` is visible and no person row is.
  (c) With seeded triggers, at most three `[data-testid="warm-suggested-person"]` rows appear per
      company and each carries provenance.
  (d) `[data-testid="warm-visitor-context"]` is present but exposes no send/select control.
- [ ] **F3.** Legs (c)–(d) need seeded inbound + prospect data. Degrade with the repo's established
  pattern — probe for the control and `test.skip(true, "…e2e seed harness gap")` — so the spec never
  goes red environmentally. Legs (a) and (b) need no seed and must **never** be skip-guarded.
- **Gate F:** `cd apps/web && npm run test:e2e -- outbound-warm.spec.ts` → 0 failed; legs (a) and (b)
  reported as **run**, not skipped.

---

## Test Plan (vc-test-coverage-plan — Parts A/B/C)

**Part A — context loaded:** `process/context/tests/all-tests.md` in full plus its routing chain
(`apps/web/playwright.config.ts`, `apps/web/e2e/auth.setup.ts` and the 13-spec inventory,
`tests/conftest.py`, `pyproject.toml` markers, `TESTING.md` for docker-compose). Existing
blast-radius test files discovered: none for warm outbound (all four are new). Adjacent precedents
read: `tests/unit/test_agent_origin_exclusion.py` (the canonical "never becomes emailable"
regression suite this phase's D2/D3 extend in spirit),
`apps/web/e2e/connectors-ads-push-warning.spec.ts` (skip-guard pattern).

**Container availability:** `which docker` lies on this machine. Detect with
`lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'`. **"environment-blocked" is not a valid
known-gap category in this repo.**

### Area: `apps/api/services/outbound/warm_trigger.py`

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Qualifying rule accepts/rejects correctly and returns a reason string | `.venv/bin/python -m pytest tests/unit/test_warm_trigger.py -m unit -q` | trigger correctness | that the thresholds are commercially right |
| Fully-Automated | Every exclusion flag (`do_not_resolve`, abuse, bot-suspect, agent-operated, internal-suspect, agent-derived) blocks qualification | same suite | inbound guardrail parity | — |
| Fully-Automated | Both-SKU precondition short-circuits before any query | same suite | AC-20 SKU gate | — |
| Fully-Automated | Zero write statements emitted; AST finds no `db.add`/`commit`/`insert`/`update`/`delete` | same suite | AC-9 read-only trigger | that no *other* module writes |
| Fully-Automated | Warm path delegates jurisdiction to Phase 3's `build_list` (call-site assertion, no re-implementation) | same suite | AC-11 parity is structural | provider country accuracy |

Failing stub:
```
test("should qualify or reject a visit and return the reason", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: qualifying-visit rule")
})
test("should block qualification for every inbound exclusion flag", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: inbound guardrail parity")
})
test("should short-circuit before any query when both SKUs are not present", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: both-SKU precondition")
})
test("should emit zero write statements and contain no write calls", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: read-only trigger")
})
test("should delegate jurisdiction to list_builder.build_list without a warm parameter", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: jurisdiction parity")
})
```

### Area: `apps/api/services/outbound/company_people.py`

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `limit` clamps to 3; a caller passing 10 still gets ≤3 | `.venv/bin/python -m pytest tests/unit/test_warm_trigger.py -m unit -q` (co-located) | AC-20 "up to three" | that 3 are always findable |
| Fully-Automated | In-phase ranker is deterministic: identical input ⇒ identical order over 100 shuffles | same suite | ranker stability | ranking quality |
| Fully-Automated | Unscorable affinity component is dropped from numerator **and** denominator, never scored 0 | same suite | degradation rule parity with `icp_fit` | — |
| Fully-Automated | Roster-ranker branch is exercised with a stub module injected; absent branch is the default | same suite | entry-gate branch coverage both ways | real `roster_ranking` behavior |
| Fully-Automated (integration) | People are minted into `prospects` with provenance; unverified are non-sendable | `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/integration/test_warm_outbound_journey.py -m integration -q` | AC-20 provenance leg | live provider coverage |
| Known-Gap | Real-world company→people coverage (do real companies yield 3 verified ICP people?) | — | — | Needs live billed provider calls with founder double opt-in (`needs-live-provider`); Phase 2 owns the provider layer. **Backlog stub required**; this gate stays CONDITIONAL. It proves no AC — AC-20 says "up to three", which the mock path proves. |

Failing stub:
```
test("should clamp the person limit to three regardless of caller input", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: three-person clamp")
})
test("should produce identical ordering for identical input across 100 shuffles", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: in-phase ranker determinism")
})
test("should drop an unscorable component from numerator and denominator, never score it 0", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: degradation rule")
})
test("should use roster_ranking when injected and the in-phase ranker when absent", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: ranker entry-gate branches")
})
test("should mint people into prospects with provenance and mark unverified non-sendable", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: warm prospect minting")
})
```

### Area: the non-recipient guarantee (`tests/unit/test_warm_never_targets_visitor.py`)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Behavioural: visitor's own address is a perfect ICP match at the same company ⇒ still never a recipient | `.venv/bin/python -m pytest tests/unit/test_warm_never_targets_visitor.py -m unit -q` | AC-20 core safety property | — |
| Fully-Automated | Structural: no warm-reachable module imports `identity_classification`, an `IdentifiedVisitor` write path, `beam_identity_graph`, `email_sender`, `campaign_sender`, or `engage_*` | same suite | AC-8 import tripwire extended to warm | runtime behavior of those modules |
| Fully-Automated | Adversarial sweep over 5 binary dimensions (32 cells): no cell makes the visitor a recipient | same suite | AC-20 under configuration pressure | inputs outside the sweep |
| Fully-Automated | `identity_classification.py` byte-identical to the branch base | same suite | AC-8 zero-diff | — |

Failing stub:
```
test("should never make the identified visitor a recipient even on a perfect ICP match", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: behavioural non-recipient guarantee")
})
test("should import no identity-write, identity-graph, or inbound-sender module from the warm path", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: warm import tripwire")
})
test("should keep the visitor a non-recipient across all 32 adversarial configuration cells", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: adversarial configuration sweep")
})
test("should leave identity_classification.py byte-identical to the branch base", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: guard zero-diff assertion")
})
```

### Area: `apps/api/routers/outbound_warm.py` + `tasks/outbound_warm.py` (journey)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Full warm journey in mock: qualifying visit → ≤3 verified people → draft citing a visited page → 4a campaign awaiting three approvals | `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/integration/test_warm_outbound_journey.py -m integration -q` | AC-20 end to end | live send |
| Fully-Automated | Shared-store row counts (`beam_identity_graph`, identity co-op, `identified_visitors`, `visitors`) unchanged before/after the journey | same command | AC-9 | — |
| Fully-Automated | No outbound row created during the journey contains a `site_id`, visitor id, or any inbound FK | same command | the "no `site_id`" hard constraint | — |
| Fully-Automated | Inbound meters unchanged (`monthly_identified_count`, per-site daily identification budget); outbound credits moved | same command | AC-18 parity on the warm path | real pricing |
| Fully-Automated | Flag OFF ⇒ warm routes 404; flag ON + `MOCK_EXTERNAL_APIS=true` ⇒ full journey, zero network | same command | AC-19 (**flag-ON evidence**) | — |
| Fully-Automated | Foreign workspace id ⇒ 404 on every warm route; without both SKUs ⇒ 409, never a partial run | same command | AC-3 parity | — |
| Fully-Automated | `booking_url` NULL ⇒ the draft simply omits the CTA; no synthesized URL appears | same command | CTA safety | — |

Failing stub:
```
test("should complete the warm journey in mock from qualifying visit to an unapproved 4a campaign", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: full warm journey")
})
test("should leave every shared-store row count unchanged across the journey", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: shared-store isolation")
})
test("should create no outbound row carrying a site_id, visitor id, or inbound foreign key", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: no-site-id constraint")
})
test("should move outbound credits and leave every inbound meter unchanged", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: meter isolation on the warm path")
})
test("should 404 warm routes with the flag off and complete the journey with the flag on in mock", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: warm flag parity")
})
test("should 404 a foreign workspace and 409 a single-SKU workspace without a partial run", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: warm tenancy and SKU gating")
})
test("should omit the CTA entirely when booking_url is NULL", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: null booking_url CTA omission")
})
```

### Area: `apps/web/src/app/dashboard/outbound/warm/**`

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Lint + type-check clean; appended types exported | `cd apps/web && npm run lint` | append-only edits compile | rendering |
| Hybrid | Warm screen renders with no site selector; single-SKU workspace shows the explanatory state | `cd apps/web && npm run test:e2e -- outbound-warm.spec.ts` — precondition: API on :8000, web on :3000, demo user present | AC-1 parity + AC-20 SKU gate in the browser | seeded-data behavior |
| Hybrid | ≤3 suggested-person rows per company, each with provenance; visitor context row has no send control | same command; **additional precondition: seeded inbound + prospect data** | AC-20 browser leg | — |
| Agent-Probe | The visitor-context block reads unmistakably as context, never as a contactable lead | operator: flag ON + mock, open `/dashboard/outbound/warm`, screenshot, judge whether a hurried user could mistake it for a recipient | the UX half of the safety property | nothing mechanical |
| Known-Gap | Seeding arbitrary inbound + prospect state for e2e | — | — | Repo-wide gap (same root as `E2E_PRIVACY_HOLD_VISITOR` and connectors "auth harness gap G2"): no Playwright DB-seeding harness. **Backlog stub required** (shared with Phase 3's); affected legs stay CONDITIONAL and are proven mechanically in the integration lane. |

Failing stub (Fully-Automated row only):
```
test("should lint and type-check clean with the appended warm types exported", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: warm web lint + type export")
})
```

### Gap Resolution Options

| Gap | Resolution options |
|---|---|
| Real-world company→people coverage unproven | A) Write a live-provider test — needs billed calls, ~2h plus spend; forbidden without founder double opt-in. B) Build a recorded-fixture corpus from a one-off approved live run — ~3h, best long-term; belongs to Phase 2 which owns the provider layer. **C) Accept as Known-Gap — chosen. Rationale: AC-20 says "up to three", which the mock path proves exactly; coverage is a commercial question (already tracked as umbrella Risk 3, "provider country fields sparse"), not a correctness one.** D) Backlog stub `outbound-warm-company-coverage_NOTE_{date}.md` — **required** per the vacuous-green ban, and the gate stays CONDITIONAL. |
| Playwright cannot seed inbound + prospect state | A) Per-spec seed endpoint — adds a test-only surface to a flag-gated API; rejected. B) Shared repo-wide seed harness — the right fix, but a separate project. **C) Accept as Known-Gap for the data-dependent legs only — chosen; legs (a) and (b) need no seed and stay fully runnable, and every data-dependent assertion is proven in the integration lane.** D) Backlog stub — **required**; fold into the shared `process/features/outbound-prospecting/backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md` (created at the 05-09-26 arbitration) rather than writing a second one. |
| Scheduled warm scan not shipped | A) — B) — **C) Deliberate scope decision, not a gap** (see Conflict 2): on-demand scanning is the correct fail-closed spend posture. **D) Backlog stub `outbound-warm-scheduled-scan_NOTE_{date}.md`** recording that a future scheduled scan needs a registry claim on `jobs/scheduler.py`. |
| Inbound-plan accessor name unconfirmed | **A) Confirm at Phase 6 RESEARCH against shipped Phase 5 code — chosen, zero cost.** B) — C) — D) — |

### Missing Test Areas

| Area | Why untestable in this phase | Resolution chosen |
|---|---|---|
| Real mail delivery of a warm draft | Sending real mail to a real recipient is an umbrella hard stop | Deferred to Phase 4a/4b's operator-gated live send; the warm path adds no new send code |
| `roster_ranking.py` real behavior | The module is absent from `main` | Both branches covered with an injected stub; if the module lands, re-run Gate B and record the result |
| Cross-workspace warm inference (workspace A inferring B's visitors) | Requires two fully provisioned both-SKU workspaces | Covered indirectly by the AC-3 404 sweep; record as a note if PVL judges it insufficient |

---

## Phase Completion Rules

- Code-complete with gates unrun = 🔨 CODE DONE. Never VERIFIED.
- ✅ VERIFIED requires the full warm journey green **flag-ON** in mock **and** all three
  non-recipient proofs (D1/D2/D3) green independently.
- **Flag-OFF-only evidence is vacuous** — the repo has been burned twice (ip-org G8/G10; the icp_fit
  silent no-op).
- A Known-Gap never marks an AC proven; each one carries a backlog stub on disk and keeps its gate
  CONDITIONAL.
- ✅ VERIFIED only after explicit user confirmation.

---

## Acceptance Criteria (phase-level)

- In a both-SKU workspace, a qualifying visit produces at most three verified, provenance-carrying
  candidates at the visitor's company.
- The draft references at least one page the visitor actually read, and uses `sites.booking_url` as
  the CTA when set (and omits the CTA entirely when not).
- No configuration, role, or flag makes the identified visitor the recipient — proven behaviourally,
  structurally and adversarially.
- Every cold-outbound gate (three approvals, jurisdiction, suppression both scopes, mailbox cap,
  credits) applies unchanged to the warm path, by delegation rather than re-implementation.
- Shared-store row counts are unchanged after a full warm journey, and no outbound row carries a
  `site_id` or any inbound identifier.

---

## Exit Gate

```bash
# 1. unit lane (whole lane — regression must be visible)
.venv/bin/python -m pytest tests/unit -m unit -q
# Expected: 0 failed; test_warm_never_targets_visitor.py green in full

# 2. integration lane, DSN pinned to localhost (bare alembic/DB scripts hit Supabase PROD)
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test \
  .venv/bin/python -m pytest tests/ -m integration -q
# Expected: 0 failed; warm journey green flag-ON + mock

# 3. web
cd apps/web && npm run lint && npm run test:e2e -- outbound-warm.spec.ts

# 4. plan artifact validators
node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs \
  process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-06-warm-outbound_PLAN_05-09-26.md
node .claude/skills/vc-generate-phase-program/scripts/validate-phase-stub.mjs \
  process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-06-warm-outbound_PLAN_05-09-26.md
```

Expected: 0 failed in 1–3 (e2e legs (a) and (b) **run**, not skipped); 0 FAIL lines in 4. All
checklist items checked; phase report written; every Known-Gap has a backlog stub on disk.

---

## Blockers That Would Justify BLOCKED Status

- Neither `roster_ranking.py` nor the in-phase ranker can order people without new provider data
  (→ narrow the phase to the trigger + candidate surface, stub ranking, record the known-gap; not a
  hard block).
- Provider role/country coverage at company level is too sparse to yield three candidates (→ ship
  "up to three", which is already the AC's wording; not a block).
- Phase 4a's planner exposes no way to inject page context without widening its token whitelist
  (→ genuinely BLOCKED: widening the whitelist is a hard safety constraint. Surface to the
  orchestrator; do not widen).
- Phase 5's `workspaces.outbound_plan` is absent or the inbound-plan accessor cannot be read without
  editing a Phase 5 file (→ surface as a blast-radius conflict, do not take the file).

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

Score 5/7 (S1 yes — `apps/api` + `apps/web`; S4 yes — phase program; S6 yes — trust-boundary risk
class; S7 yes — 12 files; S2 no — no schema/auth/billing change; S3 no — one viable design).
**Recommended: sequential — one `vc-execute-agent` (opus)** for the backend chain, because the
trigger, the company→people step and the draft path form one narrow interlocked chain and the safety
property ("the visitor is never a recipient") must be reasoned about end-to-end by a single agent
holding the whole chain in context. The web leg (Step E/F) may follow as a second sequential
`vc-ui-ux-designer` (**fable**) pass once the API contract is frozen — not in parallel, because the
warm screen's correctness depends on how the backend actually shapes the visitor-context block.
PVL: 2 `vc-validate-agent` legs (**fable**), one purely adversarial — "find any path where the
identified visitor receives mail, or where a warm send skips a cold gate". Rejected: parallel
subagents (the chain is short and interlocked; splitting it is how the safety property gets missed);
agent team (overkill for a single chain, and no mid-run coordination is needed).

---

## Touchpoints

**Written:** `apps/api/services/outbound/{warm_trigger,company_people}.py`,
`apps/api/routers/outbound_warm.py`, `apps/api/tasks/outbound_warm.py`,
`apps/web/src/app/dashboard/outbound/warm/page.tsx`, `apps/web/e2e/outbound-warm.spec.ts`,
`tests/unit/{test_warm_trigger,test_warm_never_targets_visitor}.py`,
`tests/integration/test_warm_outbound_journey.py`.

**Appended (never rewritten):** `apps/api/main.py` (one mount, last), `apps/api/config.py` (≤2
threshold settings inside Phase 2's block), `apps/web/src/lib/api-types.ts`,
`apps/web/src/lib/api.ts` (both last appender).

**Read for context, never modified:** `apps/api/models/visitor.py` (`Visitor.pages_visited`,
`company_domain`, `intent_score`, and every exclusion flag; `IdentifiedVisitor.company_domain`),
`apps/api/models/company.py`, `apps/api/models/site.py` (`booking_url`),
`apps/api/services/agent_visitor_filters.py` (`human_only_visitor_filter`),
`apps/api/services/outbound/{ranking,list_builder,prospect_gate}.py` (Phases 1 + 3),
`apps/api/agents/{outbound_planner,prompt_safety}.py` (Phase 4a + shared),
Phase 2's `services/prospecting/**`, Phase 4a's campaign/approval/sender services,
`apps/api/services/identity_classification.py` (asserted byte-identical, never opened for edit),
`apps/api/services/roster_ranking.py` **if present**, `apps/api/jobs/scheduler.py` (read to confirm
Phase 6 registers nothing).

---

## Public Contracts

**New HTTP surface** (flag-gated, workspace-scoped, both-SKU-gated; 404 — never 403 — on a foreign
workspace id; 409 when a SKU is missing):

| Method + path | Min role | Request | Response |
|---|---|---|---|
| `POST /api/v1/outbound/warm/{workspace_id}/scan` | member | `{limit?: int}` | `{triggers: WarmTrigger[]}` — each with company, sanitized `pages_read: string[]`, and `people: WarmSuggestedPerson[]` (≤3, each with full provenance and a `sendable: bool`) |
| `POST /api/v1/outbound/warm/{workspace_id}/campaign` | member | `{trigger_id: str}` | the Phase 4a campaign id, created **unapproved** |

**New exported TS types** (appended last to `api-types.ts`): `WarmTrigger`, `WarmSuggestedPerson`,
`WarmScanResponse`. **New `ApiClient` methods** (appended last to `api.ts`): `scanWarmOutbound`,
`createCampaignFromWarm`.

**New internal:** `warm_trigger.is_qualifying_visit / find_qualifying_visits`,
`company_people.find_people_at_company`, `tasks.outbound_warm.scan_workspace`.

**New dashboard route:** `/dashboard/outbound/warm`.

**Unchanged (asserted by tests):** `is_emailable_identity` and `identity_classification.py`
(byte-identical), the identity resolver, every inbound visitor surface and counter, Phase 3's
`ranking.py` / `list_builder.py`, Phase 4a's approval and send contracts, `roster_ranking.py` if
present, and `apps/api/jobs/scheduler.py` (zero diff).

---

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/integration/test_warm_outbound_journey.py -m integration -q` — full warm journey in mock: qualifying visit → ≤3 verified provenance-carrying people → draft citing a visited page + booking-URL CTA → unapproved 4a campaign | Fully-Automated | AC-20 |
| `.venv/bin/python -m pytest tests/unit/test_warm_never_targets_visitor.py -m unit -q` — behavioural (perfect-match visitor still never a recipient) + structural (warm import tripwire) + adversarial 32-cell sweep | Fully-Automated | AC-20 (non-recipient clause), AC-8 |
| Same unit command — `identity_classification.py` byte-identical to the branch base; guard never called with a widened argument set | Fully-Automated | AC-8 |
| Same integration command — shared-store row counts (`beam_identity_graph`, co-op, `identified_visitors`, `visitors`) unchanged; no outbound row carries a `site_id` or inbound identifier | Fully-Automated | AC-9 |
| Same integration command — inbound meters unchanged while outbound credits move | Fully-Automated | AC-18 (parity on the warm path) |
| `.venv/bin/python -m pytest tests/unit/test_warm_trigger.py -m unit -q` — warm path delegates to `list_builder.build_list` with no warm-specific parameter; a DE/VN person is refused identically to cold | Fully-Automated | AC-11 |
| Same integration command — flag OFF ⇒ warm routes 404; flag ON + `MOCK_EXTERNAL_APIS=true` ⇒ full journey with zero outbound network calls | Fully-Automated | AC-19 |
| Same integration command — foreign workspace 404 sweep; single-SKU workspace 409 with no partial run | Fully-Automated | AC-3 (parity) |
| `cd apps/web && npm run test:e2e -- outbound-warm.spec.ts` — warm screen renders with no `[data-testid="site-selector"]`; single-SKU state visible (legs (a)+(b), never skip-guarded) | Hybrid (needs :8000 + :3000 + demo user) | AC-1 (parity), AC-20 (SKU gate, browser leg) |
| Operator: flag ON + mock, open `/dashboard/outbound/warm`, screenshot, judge whether the visitor-context block could be mistaken for a contactable lead | Agent-Probe | AC-20 (UX half of the safety property — judgment only, proves no mechanical criterion) |
| `node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs <this plan>` + `validate-phase-stub.mjs <this plan>` | Fully-Automated | program artifact integrity (not a SPEC AC) |

---

## Test Infra Improvement Notes

1. **The Playwright DB-seeding gap bites a fourth time.** `auth.setup.ts` provides a working authed
   session, so the recurring "Clerk auth harness" label is a partial misnomer — the real missing
   piece is **fixture seeding**. Fold this phase's need into Phase 3's shared
   `backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md` rather than opening a fourth per-feature note.
2. **The AST/import-tripwire pattern deserves a shared helper.** Phases 1, 2, 4a and 6 each write a
   near-identical "this module imports none of these forbidden modules" test. A single parameterised
   helper in `tests/unit/` (taking a module path and a forbidden-import list) would make the
   tripwire set exhaustive by construction instead of by repetition, and would close the class of
   miss where a new outbound module ships without its own tripwire.
3. **A reusable "no site selector present" e2e assertion** is now needed by Phases 3, 4a, 4b, 5 and
   6 — worth extracting once rather than five times.
4. **A shared-store row-count snapshot fixture** (`beam_identity_graph`, co-op, `identified_visitors`,
   `visitors`) would make AC-9's "counts unchanged" assertion a one-liner for every outbound phase
   instead of hand-rolled per test.

---

## Resume and Execution Handoff

1. **Selected plan file path:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-06-warm-outbound_PLAN_05-09-26.md`
2. **Last completed phase or step:** not started (Phase Loop Progress step 1 RESEARCH is next)
3. **Validate-contract status:** pending — no contract written; EXECUTE is blocked until PVL writes one
4. **Supporting context files loaded:** `process/context/all-context.md`,
   `process/context/tests/all-tests.md` (+ chain: `apps/web/playwright.config.ts`,
   `apps/web/e2e/auth.setup.ts`, `tests/conftest.py`, `pyproject.toml`), the program SPEC, the
   INNOVATE decisions, the umbrella plan, `phase-blast-radius-registry.md`, and the Phase 1 / 2 / 3 /
   4a / 4b / 5 phase plans for their contracts
5. **Next step for a fresh agent:** spawn `vc-research-agent` for Phase 6 RESEARCH (loop step 1).
   **Its first action is the ranker-availability check in `## Entry Gate`** — run it and record
   PRESENT/ABSENT in the phase report before anything else. Then confirm: (a) the inbound-plan
   accessor name shipped by Phase 5, (b) Phase 4a's planner signature for injecting page context
   without widening the token whitelist, (c) Phase 2's registry call shape for company→people.

---

## Validate Contract

vc-validate-agent writes this section
