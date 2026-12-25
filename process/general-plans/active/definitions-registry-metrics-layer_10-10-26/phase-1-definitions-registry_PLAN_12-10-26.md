---
name: plan:definitions-registry-metrics-layer-phase-1-definitions-registry
description: "Definitions Registry + Metrics Layer — Phase 1: zero-import definitions package (four intent bands + vocabulary), call-site switch, false-copy fixes, 'recently active contact' rename, backend/frontend drift guards. No behaviour change."
date: 12-10-26
metadata:
  node_type: memory
  type: plan
  feature: none
  phase: phase-1
---

# Phase 1 — Definitions Registry

**Date:** 12-10-26
**Complexity:** COMPLEX (phase of a phase program)
**Status:** 🔨 CODE DONE 24-12-26, except the retired-vocabulary edits — registry, call sites, frontend mirror, copy fixes, contact rename and drift tests are in.
**Held back until the operator counts legacy `verified` / `provider_candidate` rows in production:** the five D-6 retired-vocabulary edits (the status-filter option fix A0.4 included) and their scans D3(d) and D3(i). AC-4 is therefore open.
**Program:** definitions-registry-metrics-layer
**Umbrella plan:** process/general-plans/active/definitions-registry-metrics-layer_10-10-26/definitions-registry-metrics-layer-umbrella_PLAN_12-10-26.md
**SPEC:** process/general-plans/active/definitions-registry-metrics-layer_10-10-26/definitions-registry-metrics-layer_SPEC_10-10-26.md
**Phase status:** 🔨 CODE DONE (AC-4 open)
**Report destination:** process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-1-definitions-registry_REPORT_12-10-26.md (flat in the program task folder)

**TL;DR:** Create one home for the four intent thresholds and the vocabulary, point every existing declaration at it, fix the copy that states the wrong rule, and add tests that fail loudly when backend and dashboard disagree. Exactly one thing a user can observe changes besides corrected wording: a dashboard filter option that matches nothing today (A0.4). Every other dashboard edit is locked to render the same pixels as today (D-6).

---

## Overview

Beam declares the "high intent" bar (40) in three files, the "deep signal" bar (60) in three more, and tells both users and its AI assistant that identity resolution needs intent 40 when the real floor is 20. This phase writes each value down once in a new leaf package, `apps/api/definitions/`, and makes every other site read from it. It also adds the frontend mirror (`apps/web/src/lib/definitions.ts`) and a pytest that reads the TypeScript source and compares it with the Python registry.

**What does not change:** no threshold value, no query, no API response key, no URL, no schema. Phases 2 and 3 build on the names this phase creates.

## Purpose

Phase 1 is the foundation. Phase 2's shared metric functions and Phase 3's budget gate both import names from the registry. Shipping the names first, with no behaviour change, keeps the risky phases small.

---

## Entry Gate

- Umbrella plan and this plan exist; PVL has written this plan's validate-contract with `Gate: PASS` (or a CONDITIONAL the user accepted after at least one supplement cycle).
- **The user has committed or parked the other-session edits in this phase's files.** On 13-10-26 these six carried uncommitted hunks from other work: `apps/api/routers/ai.py`, `apps/api/routers/hot_contacts.py`, `apps/web/src/app/dashboard/contacts/page.tsx`, `apps/web/src/app/dashboard/visitors/page.tsx`, `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts`. This is a user action. **No agent may stash, checkout, reset or commit to clear them.** Step A0.1 stops the phase (BLOCKED) if any Phase 1 file is still dirty.
- **The operator (the user) has run the production legacy-status count and stated the result.** One read-only query — the `SELECT` in A0.7 — run once against the production database. **This is a user action. No agent runs it: agents never touch production.** The user states the result in chat; the orchestrator quotes it word for word in the EXECUTE handoff; the executor copies it into the phase report at A0.7. What each outcome means:

  | Result | What happens |
  |---|---|
  | Zero rows | Phase 1 proceeds as planned |
  | Any row (`verified`, `provider_candidate`, or any other value outside the six live names) | The `provider_candidate` filter-option fix (`visitors/page.tsx:571`) is **held back**, together with the four retired-vocabulary branch removals in the D-6 table, because they change how those same rows render. EXECUTE does not start. **The founder decides** (keep the branches; accept the rendering change; or clean the rows outside this program — a backfill is a migration, which this program forbids), and this plan returns to PLAN-SUPPLEMENT to apply the answer |
  | Not run | EXECUTE is not licensed. This is an entry condition, like the dirty-file one above |

  Why it sits here and not only at the Exit Gate: `main` wrote the two retired values for four days (commit `0ff8c9a`, 02-08-26, to commit `074be9f`, 06-08-26) and nothing ever rewrote stored rows. Finding such rows after EXECUTE and EVL would throw the work away.
- RESEARCH re-anchored every `file:line` below against the committed tree. Anchors in this plan were re-verified against the working tree on 13-10-26 (95 uncommitted files). They hold if the user **commits** the other-session hunks. They shift if the user **parks** them: `lib/api.ts:1831` and `:1887-1888` move up by about 62 lines, `visitors/page.tsx` by 1 to 14, `routers/ai.py:66-73` by 1. A0.1 finds every edit target by its text either way.
- No dependency on any founder decision (D1–D8 belong to Phase 3).

---

## Phase Completion Rules

A phase is NOT complete until:

1. **Integration Test** — touched routers still pass their integration lanes against real Postgres + Redis.
2. **Manual Test** — the five D-6 dashboard edits are reviewed line by line against `status-badge.tsx:15-72` and the review is written into the phase report (Agent-Probe), and the founder looks at the visitor list and detail pages at step 5. No Playwright leg renders an identified or a candidate row (see G1-9).
3. **Data Verification** — this phase writes no data. The one data check is read-only: the legacy-status count in A0.7 (local) and its production twin (operator action in the Entry Gate, repeated as a second look at the Exit Gate).
4. **Error Handling** — a deliberately perturbed threshold makes the drift guard fail (negative case, G1-3), and every new scan is shown red on the unmodified tree before it is shown green (A0.8).
5. **User Confirmation** — the founder confirms the corrected copy reads correctly and that the status filter fix (A0.4) is wanted.

Status meanings: ⏳ PLANNED · 🔨 CODE DONE · 🧪 TESTING · ✅ VERIFIED (tested AND user confirmed working) · 🚧 BLOCKED.

---

## Design (locked — no creative decisions left for EXECUTE)

### D-1. Package shape

| File | Contents | Import rule |
|---|---|---|
| `apps/api/definitions/intent_bands.py` | Four module constants and one ordered mapping from band name to value and one-line meaning | Zero imports (stdlib `typing` / `__future__` only) |
| `apps/api/definitions/vocabulary.py` | Identity-status names, retired names, the term glossary (incl. "recently active contact"), and a map from predicate name to its home as a `"module:attribute"` string | Zero imports |
| `apps/api/definitions/__init__.py` | Re-exports names from `intent_bands` and `vocabulary` only | Imports only its two siblings |
| `apps/api/definitions/predicates.py` | By-name re-exports of the existing predicates, plus four new SQL predicates (see D-3) | May import `models` and `services`; **never imported by `__init__` and never imported by any `apps/api/models/*` file** |

**Why `predicates.py` is a separate module (deviation from the Decision Summary's wording, flagged in the umbrella as F-1).** The Decision Summary says the package is a zero-import leaf *and* that predicates are re-exported from it. `models/visitor.py` must import the floor from the package, and importing any submodule runs `__init__` first, so `__init__` must stay import-free for the leaf claim to be checkable. Validation confirmed on 13-10-26 that no real cycle exists today (`apps/__init__.py`, `apps/api/__init__.py` and `apps/api/services/__init__.py` are empty; no file under `apps/api/models/` imports `apps.api.services`), so the split is a guard against a future cycle rather than a fix for a present one. It costs nothing and is kept.

### D-2. Band names and values (SPEC OQ-3, locked)

| Registry constant | Value | Plain meaning | Replaces |
|---|---|---|---|
| `RESOLUTION_FLOOR` | 20 | Minimum intent before Beam may try to identify a visitor (waivers apply) | `models/visitor.py:286` |
| `HIGH_INTENT` | 40 | The "qualified" / "hot visitor" bar | `services/kpi.py:25`, `services/hot_alert.py:26`, `services/conviction.py:22` |
| `DEEP_SIGNAL` | 60 | Gate for social and content lookups | `services/social_intelligence.py:24`, `tasks/resolution_tasks.py:142`, `services/enricher.py:788` |
| `DISPLAY_STRONG` | 70 | Strongest dashboard colour band | `visitors/page.tsx:52`, `visitors/[visitorId]/page.tsx:80,82` |

- All four are Python `int`, never `float` (`routers/visitors_helpers.py:296` formats the floor with `:g`; `20` and `20.0` print the same, and every comparison keeps its result).
- Existing module-level names stay as **aliases assigned from the registry** (`RESOLUTION_MIN_INTENT`, `HIGH_INTENT`, `SOCIAL_CONTEXT_MIN_INTENT`), so their importers (`routers/visitors_helpers.py:21`, `services/resolution_eligibility.py:118`, `services/timeseries.py:15`, `tests/test_hot_alert.py:5`, `tests/unit/test_conviction.py:18`) need no edit. An alias assigned from a registry name is allowed; a numeric literal is not.
- Every switched comparison keeps its operator exactly: `tasks/resolution_tasks.py:142` stays `>=`; `services/enricher.py:788` stays `<` on `(visitor.intent_score or 0)`.

### D-3. New SQL predicates (needed by Phase 2, created here)

`is_verified_identity()` in `services/identity_classification.py:92` is a Python-value check; no SQL form of "identified" exists today. `predicates.py` adds four SQLAlchemy expression builders, each importing `Visitor` inside the function (same pattern as `services/agent_visitor_filters.py:27-30`):

| Predicate | Expression | Used by |
|---|---|---|
| `identified_filter()` | `Visitor.identity_status` equals the registry's identified name | Phase 2: kpi, timeseries, dashboard, visitors_helpers, identity_resolver |
| `candidate_filter()` | equals the registry's candidate name | Phase 2: kpi, timeseries, dashboard, visitors_helpers |
| `high_intent_filter()` | `Visitor.intent_score >= HIGH_INTENT` | Phase 2: kpi, timeseries |
| `enriched_filter()` | `Visitor.enrichment_status == "enriched"` | Phase 2: kpi, visitors_helpers (the batched Overview query, which also replaces the copy in dashboard) — see the split below |

They are unused by product code until Phase 2. Phase 1 proves them only by compiled-SQL unit tests.

**Who does what for *enriched* (SPEC AC-3).** SPEC AC-3 names *enriched* among the predicates that need one definition.

- **Phase 1 delivers the definition:** `enriched_filter()` and its registered home. No call site changes in this phase.
- **Phase 2 delivers the routing** for the five inline comparisons that sit inside regions it already rewrites: `services/kpi.py:61`, `routers/visitors_helpers.py:189,194`, and `routers/dashboard.py:112,117` (removed with the hand-copied query). The expression is the same, so no number moves; Phase 2's value snapshot covers all three surfaces.
- **Named residual, four sites, no phase:** `routers/segments.py:77` (`trigger_segmentation`), `tasks/segmentation_tasks.py:42` (`_check_triggers`) and `:62` (`_run_segmentation_for_site`), `services/segmentation_trigger.py:65` (`check_and_trigger_segmentation`). None is in any phase's blast radius. They are recorded in the Phase 1 residuals backlog note (Step E1), and Phase 2's scan allow-lists exactly these four by `file:function`, so a fifth inline copy fails a test. AC-3's routing half stays CONDITIONAL for these four sites only.

Census: nine inline comparisons under `apps/api/` (AST count, 13-10-26) = five routed by Phase 2 + four residual.

**Test rule (mapper registry).** Any new test that touches `Visitor` or compiles one of these predicates starts with `import apps.api.main  # noqa: F401`, before any ORM import. Without it SQLAlchemy raises `InvalidRequestError` when the mapper registry is configured. Precedents: `tests/unit/test_hot_contacts_query.py:22`, `tests/unit/test_resolution_eligibility_floor.py:22`.

### D-4. "Hot contact" → "recently active contact": what is renamed and what is not

| Surface | Change? | Detail |
|---|---|---|
| JSON response keys (`active_count`, `total_count`, `window_days`, `contacts`, and the per-contact keys) | **No** | None contains "hot"; keys are unchanged |
| URL path `GET /api/v1/sites/{site_id}/contacts/hot` (`routers/hot_contacts.py:54`) | **No** | Public contract; the route-order comment in `main.py:513-519` depends on it. A renamed alias route is a backlog note, not this phase |
| Python module filenames `routers/hot_contacts.py`, `services/hot_contacts.py`, snake_case service function names, and test filenames | **No** | Renaming would touch `main.py` and two test files for no user-visible gain |
| Pydantic class names `HotContact`, `HotContactsSummary` (`routers/hot_contacts.py:38,45`, used at `:51,54,61,70,75`) | **Yes** | → `RecentlyActiveContact`, `RecentlyActiveContactsSummary`. Changes OpenAPI component names only; the frontend types are hand-written |
| Docstrings and comments saying "hot imported contacts" (`routers/hot_contacts.py:1`, `services/hot_contacts.py:1`) | **Yes** | Reworded to the registry term |
| TypeScript types `HotImportedContact`, `HotImportedContactsSummary` (`lib/api-types.ts:46-61`: comment `:46-48`, interfaces `:49-61`) and `api.getHotImportedContacts` (`lib/api.ts:1831`, re-exports at `:6`, `:1887-1888`) | **Yes** | → `RecentlyActiveContact`, `RecentlyActiveContactsSummary`, `getRecentlyActiveContacts` |
| `contacts/page.tsx:17,44,59,63,72,176-204` local names (`hot`, `setHot`; `:63` and `:72` are the two `setHot(null)` calls) | **Yes** | Renamed; the visible sentence "N of your M imported contacts active this week" already avoids "hot" and stays |
| "hot visitor" / "hot lead" / "Hot alerts" (`services/hot_alert.py`, `visitors/page.tsx:556`, `components/intent-score-info.tsx:45`) | **No** | This is the intent-based meaning "hot" is reserved for |

**What the rename gate scans for (replaces the earlier phrase scan, which matched nothing).** The phrase "hot contact" occurs zero times in `apps/api` and `apps/web/src` today; the things being renamed are identifiers with no space. The gate (D3(f)) therefore fails on any of:

- the regular expression `\bHot(Imported)?Contact(sSummary)?\b` in any `apps/api/**/*.py` or `apps/web/src/**/*.{ts,tsx}` file;
- the identifier `getHotImportedContacts` in the same file set;
- the phrase `hot imported contact` (case-insensitive) in the same file set.

Nothing on the "No" rows above matches those patterns (`/contacts/hot`, `hot_contacts`, `hot_alert`, "hot lead"), so the scan needs no allow-list.

**Scout finding:** no user-visible label says "hot contact" today. The rename is of identifiers and docs. Daily digest, outcome digest and the assistant contain no "hot contact" wording (grep 12-10-26), so AC-6's "alerts, digests, assistant" clause is satisfied by the scan gate, not by edits.

### D-5. Copy corrections

Wording rule: state the floor from the registry and say that waivers exist, **without listing them**. `services/resolution_eligibility.py:69-81` and `:120-133` admit four kinds of visitor below the floor (a site's first identifications, US visitors on the owner's own domains, AI-referred visitors, agent-handoff-linked visitors). A sentence that lists two of four is false in a new way; a sentence that lists none stays true when the list changes.

| Site | Today | After (locked wording) |
|---|---|---|
| `routers/ai.py:66-73` (`_RULES`) | "Identity is resolved only for visitors with intent score >= 40" | Built with an f-string from `RESOLUTION_FLOOR`: "Identity resolution normally needs an intent score of at least {RESOLUTION_FLOOR}. Some visitors are waived below it; the visitor's skip reason says why one was not resolved." |
| `routers/ai.py:84` | "ready to identify (intent>=40)" | "ready to identify" followed by no number. The count is `eligible_for_resolution`, which already applies the floor plus waivers, so any single number in the label is wrong |
| `visitors/[visitorId]/page.tsx:804` | "Intent 40+ unlocks resolution." | Template literal using `RESOLUTION_FLOOR` from `@/lib/definitions`: "Intent {RESOLUTION_FLOOR}+ normally unlocks resolution." |
| `components/intent-score-info.tsx:44-46` | Prose with three hard-coded numbers: "20+ unlocks identity resolution · 40+ flags a hot lead (instant alert) · 60+ triggers social intelligence." This is copy, not a comparison | The three numbers are rendered from `RESOLUTION_FLOOR`, `HIGH_INTENT` and `DEEP_SIGNAL` (`{RESOLUTION_FLOOR}+`, …). The words around them do not change, so the rendered text is identical |
| `components/page-help.tsx:35` | "(needs intent 20+)" — a fourth hand-written copy of the floor | Rendered from `RESOLUTION_FLOOR`; rendered text identical |
| `services/kpi.py:24`, `services/hot_alert.py:25` | Comments claim 40 is "the same bar as the resolution sweep" | Corrected: 40 is the qualified / hot bar; the resolution floor is separate and lives in the registry |
| `routers/visitors_helpers.py:299` | "Already attempted in the last 30 days. Will retry automatically after the cooldown." | No hard-coded day count: "Already attempted recently. Will retry automatically after the cooldown." |

- **Corrected comments in `services/kpi.py` and `services/conviction.py` must not contain the string `RESOLUTION_MIN_INTENT`.** `tests/unit/test_resolution_eligibility_floor.py:46-47` reads both files as text and fails if that string appears anywhere in them, comments included. Write "the resolution floor" in words.
- `visitors_helpers.py:299` note: when `resolution_retry_cooldown_days` is 0 the code at `:276` never returns `recently_attempted`, so the string is unreachable at the default; it is false for any non-30 cooldown. Removing the number makes it true at every setting. `tests/test_resolve_skip_messages.py` must be re-read before the edit (it asserts on skip-message wording).

**Stale comments and docstrings this phase does not edit (recorded, not fixed):**

| Where | What it says | Why it is left |
|---|---|---|
| `services/agent_company_resolution.py:48` | "the intent>=40 eligibility gates" — false; the floor is 20 | File is hard-forbidden for the whole program (registry) |
| `models/site.py:42-43` | "Gated to US + intent >= 40" for the hot-visitor ping — true today, but a hand-written copy of the 40 band that would go stale if the band moved | `models/site.py` is outside this phase's blast radius; a comment, not logic |
| `services/social_intelligence.py:3` | Module docstring: "identified visitors with intent_score >= 60" — true today; a hand-written copy of the 60 band | The file is edited by this phase, but only at `:23-24`. A docstring, not logic |
| `services/enricher.py:780` | Method docstring: "high-intent only (>= 60, matching social_intelligence)" — true today; another hand-written copy of 60 | The file is edited by this phase, but only at `:787-788`. A docstring, not logic |

All four go into the Phase 1 residuals backlog note (Step E1). None is matched by the threshold scan (comments and docstrings are not comparisons), so none blocks a gate.

### D-6. Frontend mirror and the retired-vocabulary edits

**`apps/web/src/lib/definitions.ts` — pinned shape** (the pytest parses this file with regular expressions; any other shape must fail the parse, not pass it):

- One line per band, exactly `export const NAME = <integer>;` with no type annotation: `RESOLUTION_FLOOR`, `HIGH_INTENT`, `DEEP_SIGNAL`, `DISPLAY_STRONG`.
- `export const IDENTITY_STATUSES = ["anonymous", "candidate", "identified", "unresolvable", "vpn_filtered", "merged"] as const;` on one line, in the same order as the Python tuple.
- `export const RETIRED_IDENTITY_STATUSES = ["verified", "provider_candidate"] as const;` on one line.
- `export const RECENTLY_ACTIVE_CONTACT_LABEL = "Recently active contact";` on one line.

**Threshold consumers:**

- `visitors/page.tsx:51-53` `intentColor()` and `visitors/[visitorId]/page.tsx:80,82` (two inline ternaries) import `DISPLAY_STRONG` and `HIGH_INTENT`. Operators unchanged.
- `components/intent-score-info.tsx:44-46`, `components/page-help.tsx:35`, `visitors/[visitorId]/page.tsx:804` per D-5.

**Retired-vocabulary edits — locked, byte-neutral option chosen.** No row carries `verified` or `provider_candidate` in a database built from current code (the backend filter comment at `routers/visitors_helpers.py:112-114` says the retired set is gone), so each edit below removes a branch that cannot fire and leaves every live status rendering exactly as today. The SPEC (AC-4) asks only that the dashboard stop branching on retired vocabulary and still render identified and candidate rows correctly; it does not ask for a new look, so the neutral option is taken and **no second visible change is declared**.

| Site | Today | After (exact) | Rendered result for live statuses |
|---|---|---|---|
| `visitors/page.tsx:402-403` | `if (s === "verified" \|\| s === "identified")` returns `<StatusBadge status="verified" label="Verified" />` | Condition becomes `s === "identified"`. Badge becomes `<StatusBadge status="identified" tone="neutral" label="Verified" />` | **Identical.** `status-badge.tsx:63` resolves tone as `tone ?? STATUS_TONE[status] ?? "neutral"`. Today `verified` has no entry in `STATUS_TONE` (`:15-48`), so the badge is neutral. `identified` maps to "info", so the explicit `tone="neutral"` is required to keep today's colour. `status` is not written to the DOM when `label` is given (`:72`) |
| `visitors/page.tsx:405-407` | `if (s === "provider_candidate")` returns a "Candidate" badge | Branch deleted | Identical: `candidate` rows are handled by the existing branch at `:408` and are untouched |
| `visitors/page.tsx:500-504` | `idOk` is true for `verified`, `identified`, `provider_candidate`, `merged` | `idOk = v.identity_status === "identified" \|\| v.identity_status === "merged"` | Identical: the enrichment control stays on for identified and merged rows and stays off for candidate rows, as today. `candidate` is **not** added |
| `visitors/[visitorId]/page.tsx:505-509` | `verified`/`identified` → "Verified visitor"; `provider_candidate` → "Candidate visitor"; else "Anonymous visitor" | `visitor.identity_status === "identified" ? "Verified visitor" : "Anonymous visitor"` | Identical: a `candidate` visitor falls through to "Anonymous visitor" today and still does |
| `visitors/page.tsx:571` | `<SelectItem value="provider_candidate">Candidate</SelectItem>` | `value="candidate"` | **Changes (the one declared visible change):** the option matches nothing today; after the fix it lists candidate visitors |

A change of badge colour, a "Candidate visitor" header or an enrichment control on candidate rows would each be a product decision. None is made here. If the founder wants any of them, it is a follow-up with its own plan.

**Legacy-row risk (why A0.7 exists).** No migration ever rewrote stored `provider_candidate` or `verified` status values. If such rows exist in a database, deleting the branches above changes how they render, and fixing `:571` removes the only option that selected them. The production count is therefore an operator action in the Entry Gate, before any work starts; the phase repeats the count locally before editing (A0.7); and the operator takes a second look at the Exit Gate, before the push.

---

## Blast Radius

**Risk class:** none of the six high-risk classes. No auth, billing, schema, public API key, deploy or secret change. One OpenAPI component rename (D-4).

**Created (10):**

- `apps/api/definitions/__init__.py`
- `apps/api/definitions/intent_bands.py`
- `apps/api/definitions/vocabulary.py`
- `apps/api/definitions/predicates.py`
- `apps/web/src/lib/definitions.ts`
- `apps/web/src/lib/definitions.test.ts` (vitest; the TypeScript-side half of the drift guard — the lane already runs `src/lib/*.test.ts`, e.g. `icp-fit-copy.test.ts`, so no new tooling)
- `tests/unit/test_definitions_registry.py`
- `tests/unit/test_definitions_frontend_drift.py`
- `process/general-plans/backlog/recently-active-contact-route-alias_NOTE_24-12-26.md` (the unrenamed URL)
- `process/general-plans/backlog/definitions-registry-phase-1-residuals_NOTE_24-12-26.md` (the four *enriched* call sites no phase routes; the four stale comments and docstrings in D-5; the missing identified/candidate render leg in `apps/web/e2e/visitors.spec.ts`)

**Modified (18), by region:**

| File | Region owned by Phase 1 |
|---|---|
| `apps/api/models/visitor.py` | `:284-286` (floor declaration → alias from registry) |
| `apps/api/services/kpi.py` | `:24-25` only (comment + declaration) |
| `apps/api/services/hot_alert.py` | `:25-26` only |
| `apps/api/services/conviction.py` | `:22` only |
| `apps/api/services/social_intelligence.py` | `:23-24` only |
| `apps/api/tasks/resolution_tasks.py` | `:142` only (+ one import line) |
| `apps/api/services/enricher.py` | `:787-788` only (+ one import line) |
| `apps/api/routers/ai.py` | `:66-73` and `:84` only (+ one import line) |
| `apps/api/routers/visitors_helpers.py` | `:299` string value only |
| `apps/api/routers/hot_contacts.py` | Docstring `:1-15`, class names `:38-51`, their uses `:54-85` |
| `apps/api/services/hot_contacts.py` | Docstring and comments only |
| `apps/web/src/app/dashboard/visitors/page.tsx` | `:51-53`, `:402-407`, `:500-504`, `:571` (+ one import line) |
| `apps/web/src/app/dashboard/visitors/[visitorId]/page.tsx` | `:80-82`, `:505-509`, `:804` (+ one import line) |
| `apps/web/src/components/intent-score-info.tsx` | `:44-46` (+ one import line) |
| `apps/web/src/components/page-help.tsx` | `:35` (+ one import line) |
| `apps/web/src/app/dashboard/contacts/page.tsx` | `:17`, `:44`, `:59`, `:63`, `:72`, `:176-204` |
| `apps/web/src/lib/api-types.ts` | `:46-61` |
| `apps/web/src/lib/api.ts` | `:6`, `:1831-1833`, `:1887-1888` |

**Possibly modified (test expectations only):** `tests/test_resolve_skip_messages.py`, `tests/unit/test_hot_contacts_query.py`, `tests/integration/test_ai_ask.py` (extended for AC-5).

**Hard-forbidden in this phase:** `apps/api/services/identity_classification.py` (frozen — AC-16), `apps/api/services/agent_company_resolution.py`, `apps/api/models/site.py`, `apps/api/services/usage_limits.py`, `apps/api/config.py`, `apps/api/routers/dashboard.py`, `apps/api/services/timeseries.py`, `apps/web/src/components/ui/status-badge.tsx` (read to prove neutrality, never edited), every file under `apps/api/migrations/`, `apps/api/main.py`.

---

## Touchpoints

- Read-only: `apps/api/services/identity_classification.py:92-154` (`is_emailable_identity` is `:119-154`), `apps/api/services/agent_visitor_filters.py:19-65`, `apps/api/services/resolution_eligibility.py`, `apps/api/models/visitor.py:289-312`, `apps/web/src/components/ui/status-badge.tsx:15-72`, `tests/unit/test_outlier_traffic_damping.py:432-442` (the real "pytest reads a `.tsx` file" precedent), `tests/unit/test_icp_fit.py:80-90` and `tests/unit/test_mobile_carrier.py:99-101` (the AST import-scan precedents; the earlier citation of `tests/unit/test_roster_ranking.py` was wrong — that file does not exist), `apps/web/src/lib/icp-fit-copy.test.ts` (vitest shape precedent).
- Written: the 10 created and 18 modified files above.
- Context: `process/context/all-context.md`, `process/context/tests/all-tests.md`.

## Public Contracts

- **Unchanged:** every REST path, every response JSON key, every query parameter, the DB schema, all four threshold values, `is_emailable_identity` and its three arguments, tenant scoping, and the rendered output of every dashboard edit in D-6 except the filter option.
- **Changed:** two OpenAPI schema component names (`HotContact*` → `RecentlyActiveContact*`). No client reads component names.
- **Corrected (visible):** the assistant's stated resolution rule; the visitor-detail "anonymous" explanation (40 → 20); one skip message (day count removed); the visitor-list status filter option at `visitors/page.tsx:571`.
- **Rendered text identical, source changed:** `intent-score-info.tsx:44-46`, `page-help.tsx:35` (numbers now come from the registry mirror).
- **Module attributes kept as aliases:** `models.visitor.RESOLUTION_MIN_INTENT`, `services.kpi.HIGH_INTENT`, `services.hot_alert.HIGH_INTENT`, `services.conviction.HIGH_INTENT`, `services.social_intelligence.SOCIAL_CONTEXT_MIN_INTENT`.

---

## Implementation Checklist

### Step A0 — Pre-edit facts (read-only, do first)

- [ ] A0.1 Run `git status --short` on every file in Blast Radius. **If any is modified or untracked from other work, stop and report BLOCKED.** Do not stash, checkout or reset. Then re-anchor every `file:line`, finding each edit target by its text rather than its line number; record drift in the phase report. Record `git rev-parse HEAD` as `PHASE1_BASE_SHA`. **Re-entry rule:** when this step is run again after an EVL fix cycle, compare against the phase's own touched-file list and `PHASE1_BASE_SHA`. The phase's own uncommitted edits are not a BLOCKED condition; a change this phase did not make, in any Blast Radius file, still is.
- [ ] A0.2 Record the baselines before any edit and write them into the report: G1-10 and G1-11 pass/skip counts (SPEC erratum E6 — the SPEC's 3028/537 figures are unverified), and confirm that G1-13 (`npx tsc --noEmit`) exits 0 on the unmodified tree (measured 13-10-26: exit 0, 0 errors). If it does not exit 0 before any edit, stop and report: G1-13's pass rule is "exit 0" and assumes a clean start.
- [ ] A0.3 Confirm `git diff --exit-code HEAD -- apps/api/services/identity_classification.py` exits 0 (the file is clean in git; this is the AC-16 reference state). No line-range hash is used.
- [ ] A0.4 Read `apps/web/src/app/dashboard/visitors/page.tsx:560-580` and `apps/api/routers/visitors_helpers.py:105-116`. The backend filter is an exact match on `identity_status` and its own comment says the retired multi-value set is gone, so the `provider_candidate` option at `:571` matches no rows today. Confirm, then fix the option value to `candidate`. Record it in the report as a bug fix required by AC-4.
- [ ] A0.5 Read `apps/web/src/components/ui/status-badge.tsx:15-72` and confirm the two facts D-6 relies on: `verified` has no `STATUS_TONE` entry, and the `tone` prop overrides the map. If either is no longer true, stop and return to PLAN.
- [ ] A0.6 Read `tests/test_resolve_skip_messages.py` and `tests/unit/test_hot_contacts_query.py` to learn which strings and names they assert.
- [ ] A0.7 **Legacy-status count, local dev database only, read-only.** Run one `SELECT identity_status, count(*) FROM visitors WHERE identity_status NOT IN ('anonymous','candidate','identified','unresolvable','vpn_filtered','merged') GROUP BY 1` against `postgresql://retarget:retarget_dev@localhost:5433/retarget_agent`, with that literal DSN on the command line (for example `psql "<that DSN>" -Atc "<that SELECT>"`, or a three-line asyncpg script given the same literal). **Never read the DSN from `.env` and never import `apps.api.config` for this step — the repo `.env` points at production.** Precondition: `lsof -nP -iTCP -sTCP:LISTEN | grep 5433`. Write the result into the phase report, next to the operator's production result from the Entry Gate (copied word for word from the handoff). Outcomes:

  | Local result | What the executor does |
  |---|---|
  | Zero rows | Record it and continue. The local database is often empty, so this proves only that the query runs |
  | Port 5433 not listening (Docker down, or only the native server on 5432) | Record "not run — port 5433 closed" and **continue**. Do not start a database, do not point the query anywhere else |
  | The `visitors` table does not exist (an empty-but-stamped dev database) | Record "not run — table absent" and **continue**. Never run alembic to create it |
  | Any row returned | Stop. Report BLOCKED and return to PLAN |

  The binding count is the production one in the Entry Gate; this local step cannot replace it and its "not run" branches do not weaken it.
- [ ] A0.8 Red-first rule for every new scan in Steps A and D: run it against the unmodified tree, record that it fails and what it matched, then make the edit and record that it passes. A scan that is green before the edit is vacuous and is a defect, not a pass.

### Step A — Registry package

- [ ] A1. Create `apps/api/definitions/intent_bands.py` per D-2.
- [ ] A2. Create `apps/api/definitions/vocabulary.py`: identity-status names (`anonymous`, `candidate`, `identified`, `unresolvable`, `vpn_filtered`, `merged`), retired names (`verified`, `provider_candidate`), glossary entries for *human visitor*, *identified*, *candidate*, *enriched*, *qualified*, *high intent*, *resolution-eligible*, *recently active contact* (each: one-line plain meaning, threshold or "none"), and the predicate-home map:

  | Name | Home (`"module:attribute"`) |
  |---|---|
  | human visitor | `apps.api.services.agent_visitor_filters:human_only_visitor_filter` |
  | identified (Python value) | `apps.api.services.identity_classification:is_verified_identity` |
  | identified (SQL) | `apps.api.definitions.predicates:identified_filter` |
  | candidate (SQL) | `apps.api.definitions.predicates:candidate_filter` |
  | high intent (SQL) | `apps.api.definitions.predicates:high_intent_filter` |
  | enriched (SQL) | `apps.api.definitions.predicates:enriched_filter` |
  | emailable | `apps.api.services.identity_classification:is_emailable_identity` |
  | resolution-eligible | `apps.api.services.resolution_eligibility:resolution_candidate_filter` |
  | resolution intent gate | `apps.api.models.visitor:resolution_intent_filter` |

- [ ] A3. Create `apps/api/definitions/__init__.py` re-exporting from the two siblings only.
- [ ] A4. Create `apps/api/definitions/predicates.py` per D-1 and D-3.
- [ ] A5. Write `tests/unit/test_definitions_registry.py` (marker `unit`; first import is `import apps.api.main  # noqa: F401`) covering:
  - the four values equal 20/40/60/70 and are `int`;
  - **purity gate:** an `ast.walk` over the *whole* tree (not just module body) of `__init__`, `intent_bands` and `vocabulary` finds no `Import`/`ImportFrom` other than `typing`, `__future__` and the two siblings; no `importlib` name and no `__import__` call anywhere in them; and a subprocess (`sys.executable -c …`, started with the repo root as its working directory) that imports `apps.api.definitions` and asserts no `apps.api.*` module outside `apps.api.definitions` is in `sys.modules`. The two parent packages `apps` and `apps.api` themselves are allowed — importing any submodule loads them;
  - **models gate:** `ast.walk` over every file under `apps/api/models/` finds no import of `apps.api.definitions.predicates` in any form (`import apps.api.definitions.predicates`, `from apps.api.definitions.predicates import …`, `from apps.api.definitions import predicates`, or the relative equivalents);
  - every predicate-home string resolves via `importlib` to a callable;
  - the four D-3 predicates compile to the expected SQL fragment;
  - **assistant rule (AC-5, backend half):** `apps.api.routers.ai._RULES` contains `str(RESOLUTION_FLOOR)` and **does not contain the string `40`**, and the source text of `routers/ai.py` does not contain `intent>=40`. Both negative checks are red today (`_RULES` says ">= 40"; `ai.py:84` says `intent>=40`). The earlier source check for `score >= 40` is dropped: today's sentence is split across `ai.py:67-68`, so that text is on no single line and the check could never fire. Nothing else in `_RULES` contains "40" (it mentions "~10+" and "50/hour");
  - the threshold single-source scan (A6).
- [ ] A6. Threshold scan rule inside that test: walk `apps/api/**/*.py` excluding `definitions/`, `migrations/`, `scripts/`, `data/`; fail on
  - (a) any module-level assignment whose target name contains `INTENT` **and** whose value is a numeric literal equal to 20, 40, 60 or 70;
  - (b) any comparison in which one side's subtree (found with `ast.walk`, so wrapped forms such as `(visitor.intent_score or 0) < 60` are seen) contains an attribute named `intent_score` and the other side is a numeric literal equal to 20, 40, 60 or 70.

  Explicitly **outside** the rule, and never to be allow-listed by hand: `services/ip_org_fusion.py:57` (`CONFIDENCE_FLOOR = 0.05`), `services/campaign_benchmark.py:61` (`BENCHMARK_K_FLOOR = 5`), `services/agent_intent_signals.py:37` (`_SPIKE_FLOOR = 3`), `services/hot_alert.py:31` (`INTENT_ALERT_TTL_SECONDS = 24 * 3600`). None is an intent band; rule (a) as now written does not match any of them (wrong name or wrong value). The seven hits on 13-10-26 that this phase removes: `models/visitor.py:286`, `kpi.py:25`, `hot_alert.py:26`, `conviction.py:22`, `social_intelligence.py:24`, `resolution_tasks.py:142`, `enricher.py:788`. Validation found no eighth.
- [ ] A7. Run G1-1. Expected at this point: every case green **except** the threshold scan and the assistant-rule case, which are red with exactly the seven hits and the `ai.py` text (A0.8). Record the red output.

### Step B — Switch backend declarations

- [ ] B1. `models/visitor.py:284-286`: import the floor from `apps.api.definitions.intent_bands`; keep `RESOLUTION_MIN_INTENT` as an alias. Update the comment to point at the registry.
- [ ] B2. `services/kpi.py:24-25`, `services/hot_alert.py:25-26`, `services/conviction.py:22`: import `HIGH_INTENT` from the registry (the module attribute name is preserved by the import); correct the two false comments (D-5). **The comments in `kpi.py` and `conviction.py` must not contain the string `RESOLUTION_MIN_INTENT`.**
- [ ] B3. `services/social_intelligence.py:23-24`: alias `SOCIAL_CONTEXT_MIN_INTENT` from `DEEP_SIGNAL`.
- [ ] B4. `tasks/resolution_tasks.py:142` and `services/enricher.py:788`: compare against `DEEP_SIGNAL`, operators unchanged (D-2).
- [ ] B5. Run G1-1 (threshold scan now green; assistant-rule case still red until C1), G1-2 and G1-4. G1-2 and G1-4 green.

### Step C — Copy and rename (backend)

- [ ] C1. `routers/ai.py:66-73` and `:84` per D-5. G1-1 fully green after this.
- [ ] C2. `routers/visitors_helpers.py:299` per D-5; update `tests/test_resolve_skip_messages.py` only if A0.6 shows it asserts the old wording.
- [ ] C3. `routers/hot_contacts.py` and `services/hot_contacts.py` per D-4.
- [ ] C4. Extend `tests/integration/test_ai_ask.py`: the prompt rules text contains the registry floor and does not state 40 as the resolution bar (AC-5, end-to-end half).
- [ ] C5. Run G1-5 and G1-6.

### Step D — Frontend mirror and drift guards

- [ ] D1. Create `apps/web/src/lib/definitions.ts` in the pinned shape (D-6). Create `apps/web/src/lib/definitions.test.ts`: one vitest case asserting the four band values are 20/40/60/70, `IDENTITY_STATUSES` has the six names in order, and `RETIRED_IDENTITY_STATUSES` shares no name with it.
- [ ] D3. Write `tests/unit/test_definitions_frontend_drift.py` (marker `unit`) **before** the web edits in D2, reading sources with `Path.read_text` as `tests/unit/test_outlier_traffic_damping.py:432-442` does:
  - (a) bands: parse with `^export const (RESOLUTION_FLOOR|HIGH_INTENT|DEEP_SIGNAL|DISPLAY_STRONG) = (\d+);$` (multiline). Assert the parsed name set is **exactly** the four names (so an empty or partial parse fails) and each value equals the Python registry;
  - (b) vocabulary: parse the two single-line `as const` arrays and the label constant; assert exact, ordered equality with the Python tuples and label, and that each parse is non-empty;
  - (c) negative case: the comparison helper, fed a copy of the TS text with one band changed and another copy with one band line deleted, reports a mismatch for each;
  - (d) no file under `apps/web/src/app/dashboard/` contains the quoted literal `"verified"` or `"provider_candidate"`. The match is **case-sensitive** and on the double-quoted lowercase literal only, so `label="Verified"` and `"Verified visitor"` do not match (red today: `visitors/page.tsx:402,403,405,406,501,503,571`, `[visitorId]/page.tsx:505,507`);
  - (e) `visitors/[visitorId]/page.tsx` imports from `@/lib/definitions` and contains no match for `Intent \d+\+`;
  - (f) the identifier scan defined in D-4 (red today on `routers/hot_contacts.py`, `lib/api-types.ts`, `lib/api.ts`, `contacts/page.tsx`);
  - (g) the two visitor pages contain no match for `>=\s*(20|40|60|70)\b` (red today: `page.tsx:52,53`, `[visitorId]/page.tsx:80,82`). `intent-score-info.tsx` holds prose, not a comparison, and is covered by (h), not (g);
  - (h) no `apps/web/src/**/*.{ts,tsx}` file other than `lib/definitions.ts` and `*.test.ts` files contains a match for `\b(20|40|60|70)\+` (red today on five lines: `[visitorId]/page.tsx:804`, `page-help.tsx:35`, `intent-score-info.tsx:44,45,46`).

  - (i) **the locked neutral forms are present** (this is what stops a wrong-but-plausible edit; every check is red today). Each source file is read, every run of whitespace is collapsed to one space, and then:
    - `visitors/page.tsx` contains `<StatusBadge status="identified" tone="neutral" label="Verified" />` exactly once (today: 0 — the badge is `status="verified"` with no `tone`);
    - in `visitors/page.tsx` the regular expression `const idOk = ([^;]+);` matches exactly once and its group equals `v.identity_status === "identified" || v.identity_status === "merged"` (today: four terms, two of them retired). A version that adds `candidate` fails;
    - `visitors/page.tsx` contains `<SelectItem value="candidate">Candidate</SelectItem>` exactly once (today: 0);
    - `visitors/[visitorId]/page.tsx` contains `visitor.identity_status === "identified" ? "Verified visitor" : "Anonymous visitor"` exactly once (today: 0) and does not contain `Candidate visitor` (today: 1).

  Run G1-3 now and record the red output for (d)–(i) (A0.8). (a)–(c) are green as soon as D1 exists.
- [ ] D2. Edit the six web files per D-4, D-5 and D-6, using the exact post-edit code in the D-6 table, character for character (including A0.4's filter fix). Do not drop `tone="neutral"`. Do not add `candidate` to `idOk`. Do not keep or add a "Candidate visitor" branch. Rename `setHot` at `contacts/page.tsx:63` and `:72` with the rest. Do not change anything in `status-badge.tsx`. Scan (i) fails on each of those mistakes.
- [ ] D4. Run G1-3, G1-7, G1-8, G1-13. All green; G1-13 exits 0.

### Step E — Close

- [ ] E1. Write the two backlog notes: the unrenamed `/contacts/hot` URL; and the Phase 1 residuals, which names each of these:
  - the four *enriched* call sites no phase routes (D-3): `routers/segments.py:77`, `tasks/segmentation_tasks.py:42,62`, `services/segmentation_trigger.py:65`;
  - the four stale comments and docstrings in D-5: `services/agent_company_resolution.py:48`, `models/site.py:42-43`, `services/social_intelligence.py:3`, `services/enricher.py:780`;
  - **the missing render leg:** `apps/web/e2e/visitors.spec.ts` has no test that renders an identified row or a candidate row (its legs are page load `:10`, list-or-empty `:16`, filter controls `:28`, bad visitor id `:38`, privacy hold `:62-118`). The leg to add, once the Clerk auth harness exists: one identified and one candidate visitor on a seeded site; assert the "Verified" badge carries the neutral tone class, the candidate badge is unchanged, the enrichment control is enabled on the identified row and disabled on the candidate row, and the detail header reads "Verified visitor" / "Anonymous visitor".
- [ ] E2. Run G1-10 and G1-11 (full lanes) and compare with the A0.2 baseline: no fewer passes than baseline plus this phase's new tests, no new skips.
- [ ] E3. Run G1-12 (AC-16 file diff and guard tests).
- [ ] E4. Run G1-9 for the legs that exist, or record it CONDITIONAL with the named blocker (Clerk auth harness). Then write the **D-6 source review** into the phase report: for each of the five D-6 sites, the post-edit line, the `status-badge.tsx` lines it relies on, and the rendered result for `identified`, `candidate` and `merged`. This review is the Agent-Probe evidence for AC-4's render half; G1-9 cannot supply it.
- [ ] E5. Write the phase report, including: the operator's Entry Gate result and the A0.7 result; the red-then-green record for every scan (A0.8), scan (i) included; the D-6 source review (E4); the operator's second-look check from the Exit Gate, marked "not run by an agent"; and a `## Forward Preview` for Phase 2 (final names of the four predicates and of every registry constant).
- [ ] E6. Report "ready to commit" and stop. The orchestrator spawns `vc-git-manager`; the executor does not commit.

---

## Acceptance Criteria

| SPEC AC | What this phase delivers | proven by | strategy |
|---|---|---|---|
| AC-1 | Four bands defined once; no loose copy in backend product logic; values unchanged | G1-1 threshold single-source | Fully-Automated |
| AC-2 | Backend and dashboard agree; a perturbed value fails | G1-3 drift guard (a)(b)(c); G1-7 `definitions.test.ts` | Fully-Automated |
| AC-3 (definition half) | Each named predicate has one definition and one registered home, including *candidate* and *enriched*. Routing is Phase 2's (D-3) | G1-1 predicate-home resolution + SQL compile | Fully-Automated |
| AC-4 (source) | Dashboard no longer branches on retired vocabulary, and each of the five edits is written in its locked, render-neutral form | G1-3 scans (d) and (i); G1-8 lint; G1-13 types | Fully-Automated |
| AC-4 (render) | Live statuses render as before | D-6 source review against `status-badge.tsx:15-72`, recorded in the phase report (E4) | Agent-Probe |
| AC-5 | Assistant rules and dashboard copy state the real floor | G1-1 assistant-rule case; G1-3 scans (e)(h); G1-5 end to end | Fully-Automated |
| AC-6 | "Hot contact" renamed on every identifier and doc; "hot" kept for intent meaning | G1-3 identifier scan (f); G1-13 types; G1-6 hot-contacts lanes | Fully-Automated |
| AC-16 | Outreach guard untouched | G1-12 | Fully-Automated |
| AC-17 (value half) | Threshold values and waivers unchanged | G1-1 value asserts, G1-2 | Fully-Automated |
| AC-18 | Lanes at or above the re-measured baseline | G1-10, G1-11 | Fully-Automated |

AC-3's routing half ("every surface uses it") is Phase 2 — including five of the nine *enriched* sites. The other four *enriched* sites are a named residual with a backlog stub (D-3). AC-4's render half has no browser observation: that is a named residual too (the missing render leg, E1), not a proving strategy. AC-7 to AC-15 and AC-19 are out of this phase.

---

## Test Gates

All Python commands run from the repo root with `.venv/bin/python3.11 -m pytest` (the `pytest` shebang is broken). Integration gates pin both URLs inline; never rely on `.env`, which points at production. One pytest process and one Playwright fleet at a time on this machine.

**Precondition for every integration gate:** `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` shows both listeners. `which docker` is not a valid check on this machine.

| ID | Command | Tier | What it proves | What it does NOT prove |
|---|---|---|---|---|
| G1-1 | `.venv/bin/python3.11 -m pytest tests/unit/test_definitions_registry.py -q` | Fully-Automated | Values, purity, predicate homes, no loose thresholds, assistant rule text | That call sites behave the same at runtime; a threshold held in a differently named local variable |
| G1-2 | `.venv/bin/python3.11 -m pytest tests/test_kpi.py tests/test_hot_alert.py tests/test_conviction.py tests/unit/test_conviction.py tests/unit/test_timeseries.py tests/unit/test_identity_classification.py tests/unit/test_resolution_eligibility_floor.py -q` | Fully-Automated | Existing threshold consumers unchanged; the source-text guard on `kpi.py` / `conviction.py` still passes | DB-backed paths |
| G1-3 | `.venv/bin/python3.11 -m pytest tests/unit/test_definitions_frontend_drift.py -q` | Fully-Automated | Python↔TS agreement, retired vocabulary gone, copy and identifier scans, and — scan (i) — that each dashboard edit is written in its locked neutral form | That the pages render |
| G1-4 | `APP_ENV=test MOCK_EXTERNAL_APIS=true DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -c "import apps.api.models.visitor, apps.api.definitions.predicates, apps.api.main"` then the same prefix with `-c "import apps.api.main, apps.api.definitions.predicates, apps.api.models.visitor"` | Fully-Automated | No circular import in either order; the two database URLs come from the command line, not from `.env` | Anything at request time. Settings other than the two pinned URLs still load from `.env` |
| G1-5 | `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_ai_ask.py -q` | Hybrid (needs local PG + Redis) | Assistant prompt carries the floor end to end | Live-model answers (the test fakes `gemini_generate`) |
| G1-6 | `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_hot_contacts.py tests/unit/test_hot_contacts_query.py tests/test_resolve_skip_messages.py -q` | Hybrid | Renamed classes keep the route and payload; skip messages intact | UI wording |
| G1-7 | `cd apps/web && npm run test` | Fully-Automated | Existing vitest suite green; `definitions.test.ts` green | Rendering |
| G1-8 | `cd apps/web && npm run lint` | Fully-Automated | No lint regressions; unused imports caught | Type errors (`next lint` does not type-check) |
| G1-9 | `cd apps/web && npx playwright test e2e/visitors.spec.ts` | Hybrid — CONDITIONAL | Only what its existing legs cover: the page loads, shows a list or its empty state, keeps its filter controls, and handles a bad visitor id | **Anything about identified or candidate rows — the spec has no such leg.** Its authenticated legs are also blocked by the Clerk Playwright auth-harness gap (named blocker, not environmental) |
| G1-10 | `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` | Fully-Automated | Unit lane at or above baseline | — |
| G1-11 | `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/ -m integration -q` | Hybrid | Integration lane at or above baseline | Must not run concurrently with another pytest process (shared test DB) |
| G1-12 | `git diff --exit-code HEAD -- apps/api/services/identity_classification.py && .venv/bin/python3.11 -m pytest tests/unit/test_agent_origin_exclusion.py tests/unit/test_identity_classification.py -q` | Fully-Automated | Outreach guard file byte-identical and behaving | Callers passing wrong arguments to the guard |
| G1-13 | `cd apps/web && npx tsc --noEmit` | Fully-Automated | A missed TypeScript rename or import fails here, not on Vercel. **Pass = exit 0.** The 13-10-26 baseline was 0 errors, so there is no "at or below baseline" allowance that could hide a new error behind a fixed one | Runtime behaviour |

**Known-Gap rule applied:** G1-9 is the only non-green-able gate, and it stays CONDITIONAL. It is **not** the proof of AC-4. AC-4 is proven at source level by G1-3 (d) and (i), G1-8 and G1-13: scan (i) asserts the exact locked strings, so an edit that drops `tone="neutral"`, widens `idOk` or keeps a "Candidate visitor" branch fails a test. The render half is an Agent-Probe source review (E4). So no developed behaviour rests on a Known-Gap alone. Two residuals are recorded with stubs: the auth harness (`process/features/visitors-identity/backlog/privacy-hold-clear-e2e-auth-harness_NOTE_09-08-26.md`, existing) and the missing identified/candidate render leg (`process/general-plans/backlog/definitions-registry-phase-1-residuals_NOTE_24-12-26.md`, written in E1).

**Not proven by any gate, stated plainly:** badge colour, the header role line and the enrichment control are shown to be written exactly as locked (scan (i)) and argued render-identical from `status-badge.tsx` (D-6). They are not observed in a browser. G1-9 would **not** observe them even with the auth harness in place, because `apps/web/e2e/visitors.spec.ts` has no leg that renders an identified or a candidate row.

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| G1-1 threshold single-source + registry shape + assistant rule | Fully-Automated | AC-1, AC-3 (definition half), AC-5, AC-17 (values) |
| G1-2 existing threshold consumers | Fully-Automated | AC-17, AC-18 |
| G1-3 backend↔frontend drift guard and scans (a)–(i) | Fully-Automated | AC-2, AC-4 (source), AC-5, AC-6 |
| G1-4 import smoke, both orders | Fully-Automated | AC-18 |
| G1-5 assistant rules text end to end | Hybrid | AC-5 |
| G1-6 contacts lanes after rename | Hybrid | AC-6 |
| G1-7 web unit incl. `definitions.test.ts` | Fully-Automated | AC-2, AC-4 |
| G1-8 lint / G1-13 type-check | Fully-Automated | AC-4, AC-6 |
| D-6 source review of the five dashboard edits (E4) | Agent-Probe | AC-4 (render) |
| G1-9 existing visitors-page legs (no identified/candidate leg exists) | Hybrid (CONDITIONAL) | AC-18 (no regression on the page); proves nothing for AC-4 |
| G1-10 / G1-11 full lanes vs re-measured baseline | Fully-Automated / Hybrid | AC-18 |
| G1-12 guard file diff + guard tests | Fully-Automated | AC-16 |

## Test Infra Improvement Notes

- No shared Python↔TypeScript constant mechanism exists; this phase adds the second source-reading guard (after `test_outlier_traffic_damping.py`). If a third appears, extract a shared helper.
- `apps/web/package.json` has no type-check script (`lint` is `next lint`). G1-13 calls `npx tsc --noEmit` directly; adding a `typecheck` script is a small follow-up.
- `tests/test_kpi.py`, `tests/test_hot_alert.py`, `tests/test_conviction.py`, `tests/test_resolve_skip_messages.py` sit at `tests/` root with no `unit` marker, so `-m unit` skips them. G1-2 and G1-6 name them by path.
- `tests/unit/test_resolution_eligibility_floor.py:46-47` asserts on the *source text* of `kpi.py` and `conviction.py`. Any future comment edit in those files can trip it.
- The SPEC's AC-2 cites `tests/unit/test_site_limit.py` as the drift-guard pattern; that file does not read TypeScript (erratum E3).

---

## Exit Gate

```bash
# All new registry and drift tests
.venv/bin/python3.11 -m pytest tests/unit/test_definitions_registry.py tests/unit/test_definitions_frontend_drift.py -q
# Expected: all pass

# No circular import (pinned; never reads .env)
APP_ENV=test MOCK_EXTERNAL_APIS=true DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -c "import apps.api.models.visitor, apps.api.definitions.predicates, apps.api.main"
# Expected: exit 0, no output

# Unit lane
.venv/bin/python3.11 -m pytest tests/unit -m unit -q
# Expected: >= A0.2 baseline + new tests, 0 failed, no new skips
```

- Every checklist item checked; G1-1 to G1-8 and G1-10 to G1-13 green; G1-9 green or recorded CONDITIONAL.
- Phase report written to the report destination above, with the Forward Preview and the red-then-green scan record.
- Execution changes committed by the orchestrator before Phase 2 starts (process commits separate).

**Operator second look (production, read-only, not an agent task).** The binding check is the Entry Gate's. Before the Phase 1 commit is pushed, the operator runs the A0.7 `SELECT` once more against production and the result is recorded in the phase report. Zero rows: ship. Any row (rows that appeared since the Entry Gate check): do **not** push — those visitors would lose their "Verified" / "Candidate" rendering and their filter option. The founder decides, as in the Entry Gate table. Railway deploys `main` automatically, so this look comes before the push, not after.

**What green proves:** thresholds and vocabulary have one home and the dashboard cannot drift from it unnoticed. **What it does not prove:** that any metric is shared (Phase 2), that the budget gate changed (Phase 3), or that production holds no legacy status rows (the operator's Entry Gate count and second look do).

## Rollback

`git revert` of the Phase 1 execution commit. No data, schema or flag is involved. The alias names mean a partial revert of the package alone would break imports — revert the whole commit. This is only safe if the commit contains Phase 1 hunks alone, which is why the Entry Gate requires the other-session edits to be committed or parked first.

## Blockers That Would Justify BLOCKED Status

- Any Phase 1 file is dirty from another session at A0.1.
- A circular import that the `predicates.py` split does not resolve.
- `status-badge.tsx` no longer behaves as D-6 assumes (A0.5).
- A non-zero legacy-status count in the local database (A0.7), or in production (Entry Gate, or the second look at the Exit Gate).
- The operator's production count has not been run (Entry Gate).
- A concurrent session rewrites the same regions of `visitors/page.tsx` or `routers/ai.py`.

---

## Phase Loop Progress

Orchestrator reads this before deciding which subagent to spawn next. The canonical 7-step inner loop `R → I → P → PVL → E → EVL → UP` SKIPS SPEC (SPEC ran once in the outer program loop).

- [ ] 1. RESEARCH — research-agent: test context loaded; line anchors re-verified against the committed tree; plan drift checked
- [ ] 2. INNOVATE — innovate-agent: approach confirmed (expected "n/a — mechanical; Decision Summary governs")
- [ ] 3. PLAN-SUPPLEMENT — plan-agent: this plan updated; Inner Loop Refresh Note if sections changed (or "n/a — research clean")
- [ ] 4. PVL — vc-validate-agent: full V1-V7; validate-contract written per `.claude/skills/vc-validate-findings/references/example-validate-output.md`
- [ ] 5. EXECUTE — all checklist items done; per-step test gates run and green (or gaps documented)
- [ ] 6. EVL — vc-tester re-runs the contract gates independently; EVL HANDOFF SUMMARY written
- [ ] 7. UPDATE PROCESS — phase report written, umbrella state updated, commit done

**Validate-contract required before execute.** If step 4 (PVL) is unchecked or `## Validate Contract` reads "(placeholder — vc-validate-agent writes this section before EXECUTE)", the orchestrator must spawn vc-validate-agent first. A partial contract missing Plan updates applied / Execute-agent instructions / Test gates is treated as a placeholder. A contract whose gate is BLOCKED or first-pass CONDITIONAL does not license EXECUTE.

---

## Resume and Execution Handoff

- Selected plan file path: `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-1-definitions-registry_PLAN_12-10-26.md`
- Last completed step: not started. Outer PVL cycle 2 on 13-10-26 returned `Gate: CONDITIONAL` (0 FAIL, 9 CONCERN: K1–K9). PVL supplement cycle 2 was applied to the plan body on 13-10-26 (all nine addressed). The contract below is the cycle-2 contract, left untouched; the next validation rewrites it.
- Validate-contract status: written 13-10-26, CONDITIONAL (cycle 2); re-validation from V1 pending
- Supporting context loaded at plan time: `process/context/all-context.md`, `process/context/tests/all-tests.md`, `process/context/planning/all-planning.md`, `process/development-protocols/phase-programs.md`, the SPEC, the INNOVATE Decision Summary
- Next step for a fresh agent: the orchestrator re-spawns vc-validate-agent from V1 on this file. EXECUTE needs `Gate: PASS` (or an accepted CONDITIONAL), the Entry Gate's two user actions (the six dirty files; the production legacy-status count), and the user's ENTER EXECUTE MODE with this exact plan path.
- Validators: `node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs <this file>` and `node .claude/skills/vc-generate-phase-program/scripts/validate-phase-stub.mjs <this file>`

---

## Validate Contract

Status: PASS
Date: 13-10-26
date: 2026-10-13
generated-by: outer-pvl
supersedes: 2026-10-13 (outer-pvl) — outer PVL cycle 3 has current evidence; the cycle-2 contract (CONDITIONAL, K1–K9) is replaced
Gate: PASS (no FAILs, plan updated) — 0 FAILs, 0 CONCERNs, 8 low-severity notes. All nine cycle-2 concerns are closed in the plan body and re-checked against code. The notes are settled by execute-agent instructions E15–E21 below; none can ship a defect, make a gate vacuous or leave the executor without an answer.

**TL;DR:** The plan is ready. Every scan it adds was reproduced by hand on today's tree: each is red where the plan says, hits only files this phase owns, and goes green with the locked edits. A non-zero production count does not deadlock the phase, because in that case EXECUTE never starts. `Gate: PASS` does not start EXECUTE on its own: three user actions come first (see "Before EXECUTE").

Method note: this validator has no Agent tool. The four Layer 1 dimensions and the per-section Layer 2 passes were done by one agent, in sequence, against the working tree of 13-10-26. Commands run: the two plan validators (0 failures each); a read-only Python script in the session scratchpad that reproduces rule A6 and scans D3(d)–(i) and the D-4 patterns; `grep`; read-only `git status / log / diff`; one `npx tsc --noEmit --incremental false` in `apps/web` (exit 0). No test suite, lint, Playwright, database, alembic or docker command was run. Nothing in the repo other than this section was written. No feasibility probe was needed: every question was answerable from source.

### Before EXECUTE (user actions; no agent does these)

1. Commit or park the other-session hunks in the six Phase 1 files still dirty today: `apps/api/routers/ai.py`, `apps/api/routers/hot_contacts.py`, `apps/web/src/app/dashboard/contacts/page.tsx`, `apps/web/src/app/dashboard/visitors/page.tsx`, `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts`.
2. Run the A0.7 `SELECT` once against production and state the result in chat. Zero rows: proceed. Any row: EXECUTE does not start and the founder decides.
3. Bring the local stack up so ports 5433 and 6379 listen. Today only the native server on 5432 is listening, so G1-5, G1-6 and G1-11 cannot run and the phase cannot reach VERIFIED.
4. Say ENTER EXECUTE MODE with this plan path.

### Cycle-2 concerns: closed or not

| Concern | Closed? | Evidence (checked this pass) |
|---|---|---|
| K1 neutral edits locked in prose only | Yes | Scan D3(i) added. Reproduced after whitespace collapse: badge string count 0 today; `const idOk = ([^;]+);` matches once with the four-term group, so the equality fails; `<SelectItem value="candidate">` count 0; detail-header ternary count 0 and `Candidate visitor` count 1. All four sub-checks are red today. A simulated post-edit file, written with multi-line breaks, passes all four |
| K2 G1-9 claimed a leg that does not exist | Yes | G1-9 row now says the spec has no identified/candidate leg. `apps/web/e2e/visitors.spec.ts` legs re-read: `:10`, `:16`, `:28`, `:38`, `:62-118`. E1 names the missing leg in the residuals note; AC-4's render half is an Agent-Probe source review (E4) |
| K3 production count came after the work | Yes | Entry Gate bullet 3 makes it an operator action before EXECUTE with a three-outcome table; the Exit Gate keeps a second look before the push. Commits `0ff8c9a` (02-08-26) and `074be9f` (06-08-26) exist |
| K4 *enriched* had no caller | Yes | D-3 splits it: Phase 1 defines, Phase 2 routes five sites, four are a named residual. The Phase 2 plan (D-4 table, B1, B2), the registry cycle-2 section and umbrella line 400 all say the same. Nine inline sites re-confirmed at `kpi.py:61`, `visitors_helpers.py:189,194`, `dashboard.py:112,117`, `segments.py:77`, `segmentation_tasks.py:42,62`, `segmentation_trigger.py:65` |
| K5 A0.7 had no failure branches | Yes | Four-outcome table: zero rows, port closed, table absent, any row. One uncovered case is settled by E16 |
| K6 `contacts/page.tsx:63,72` | Yes | In D-4, the Blast Radius row, D2 and the registry. Both lines are `setHot(null)` |
| K7 G1-13 pass rule | Yes | "Pass = exit 0" in the gate table, A0.2 and D4. Re-measured this pass: exit 0 |
| K8 four implementation ambiguities | Yes | A5 asserts `40` is not in `_RULES` and drops the dead `score >= 40` check; D3(d) is case-sensitive on the double-quoted literal; the purity subprocess allows `apps` and `apps.api`; A0.1 has a re-entry rule |
| K9 wording | Yes | G1-4 says settings other than the two URLs still load from `.env`; the Entry Gate has the shift direction right (verified: `ai.py` foreign hunks add 1 line above `:66`, `api.ts` add 62 above `:1831`); the two docstrings are in the D-5 residuals table and E1 |

### Focus checks from the cycle-3 brief

| Check | Result |
|---|---|
| D3(i) red today, satisfiable, not brittle | Yes to all three. `apps/web` has no prettier config and no format gate, only `next lint`. Whitespace collapse makes the checks indifferent to line breaks; the file already uses double quotes throughout. `idOk` is declared once in the file; `Candidate visitor` occurs in one file in all of `apps/web/src` |
| Non-zero production count: deadlock? | **No deadlock.** That outcome reads "EXECUTE does not start … this plan returns to PLAN-SUPPLEMENT". No gate is asked to go green with the five edits held, because no gate runs. The supplement that follows must also rewrite scans (d) and (i), AC-4 and the D-6 table; the plan does not spell that out (note N6), and a fresh PVL pass would catch it |
| A0.7 four outcomes | Coherent. Only "any row" stops; the three "cannot see" outcomes continue, and the production count stays binding |
| A0.1 re-entry rule | Coherent. Compares against the phase's own touched-file list and `PHASE1_BASE_SHA` |
| G1-13 "exit 0" | Satisfiable: exit 0 today on the dirty tree |
| `enriched_filter()` across plans | Match. Name `enriched_filter`, zero arguments, module `apps/api/definitions/predicates.py` in this plan (D-3, A2 home `apps.api.definitions.predicates:enriched_filter`), in the Phase 2 plan (`:162`, `:170`, `:171`, `:179`, `:401`) and in the registry (`:218`, `:230`). Phase 2 calls all four predicates with no argument; `identity_resolver.py:487` uses the unaliased `Visitor`, so a zero-argument builder fits |
| Registry regions | No overlap with Phase 2's cycle-2 regions. `kpi.py`: Phase 1 `:24-25`, Phase 2 `compute_kpis` `:43-98`. `visitors_helpers.py`: Phase 1 `:299`, Phase 2 `:157-239`. `ai.py`: Phase 1 `:66-73`, `:84`; Phase 2 `:105-111`, `:138-144`. `reengagement.py`, `campaign_benchmark.py`, `campaign_planner.py` are not Phase 1 files |

### Anchor audit (every `file:line` in the plan body, re-opened this pass)

All correct against the working tree: `models/visitor.py:284-286,289-312`; `kpi.py:24-25,61`; `hot_alert.py:25-26,31`; `conviction.py:22`; `social_intelligence.py:3,23-24`; `resolution_tasks.py:142`; `enricher.py:780,787-788`; `routers/ai.py:66-73,67-68,84`; `visitors_helpers.py:21,105-116,112-114,189,194,276,296,299`; `resolution_eligibility.py:69-81,118`; `timeseries.py:15`; `identity_classification.py:92,119-154`; `agent_visitor_filters.py:27-30`; `agent_company_resolution.py:48`; `models/site.py:42-43`; `main.py:513-519`; `dashboard.py:112,117`; `segments.py:77`; `segmentation_tasks.py:42,62`; `segmentation_trigger.py:65`; `routers/hot_contacts.py:1,38,45,51,54,61,70,75`; `services/hot_contacts.py:1`; `visitors/page.tsx:51-53,402-407,408,500-504,556,571`; `[visitorId]/page.tsx:80,82,505-509,804`; `intent-score-info.tsx:44-46`; `page-help.tsx:35`; `status-badge.tsx:15-48,63,72`; `api-types.ts:46-61`; `api.ts:6,1831,1887-1888`; `contacts/page.tsx:17,44,59,63,72,176-204`; `e2e/visitors.spec.ts:10,16,28,38,62-118`; `tests/test_hot_alert.py:5`; `tests/unit/test_conviction.py:18`; `tests/unit/test_hot_contacts_query.py:22`; `tests/unit/test_resolution_eligibility_floor.py:22,46-47`; `tests/unit/test_outlier_traffic_damping.py:432-442`; `tests/unit/test_icp_fit.py:80-90`; `tests/unit/test_mobile_carrier.py:99-101`. No wrong anchor found.

### Scan reproduction (today's tree)

| Scan | Hits today | In blast radius only? |
|---|---|---|
| A6 (a) | `visitor.py:286`, `conviction.py:22`, `hot_alert.py:26`, `kpi.py:25`, `social_intelligence.py:24` | Yes |
| A6 (b) | `enricher.py:788`, `resolution_tasks.py:142` | Yes. Seven in total, no eighth |
| A5 assistant rule | `_RULES` holds the numbers 40, 10, 50 and no 20; `intent>=40` at `ai.py:84` | Yes |
| D3 (d) | nine lines: `visitors/page.tsx:402,403,405,406,501,503,571`, `[visitorId]/page.tsx:505,507` | Yes. The four `"verified"` hits outside `dashboard/` (`pixel-install-guide.tsx`, `site-settings-dialog.tsx`) are pixel-verification status and are outside the scan's scope |
| D3 (e) | `[visitorId]/page.tsx:804`; no `@/lib/definitions` import | Yes |
| D3 (f) | 16 identifier hits, 2 `getHotImportedContacts`, 2 phrase hits | Yes. No hit in `tests/`, `apps/web/e2e` or `apps/extension` |
| D3 (g) | `page.tsx:52,53`, `[visitorId]/page.tsx:80,82` | Yes |
| D3 (h) | five lines: `[visitorId]/page.tsx:804`, `page-help.tsx:35`, `intent-score-info.tsx:44,45,46` | Yes |
| D3 (i) | all four sub-checks red | Yes |

### Hard constraints

- `is_emailable_identity`: file hard-forbidden; clean in git today (`git diff --exit-code HEAD` exits 0); gated by G1-12 (file diff plus two guard suites).
- Tenant scoping: the one route touched keeps its `verify_site_access` call (`hot_contacts.py:68`); `TestHotContactsTenantIsolation` (`tests/integration/test_hot_contacts.py:194`) is in G1-6.
- No schema change, no migration, no alembic command.
- No threshold value change: all four stay `int`; operators kept at `resolution_tasks.py:142` (`>=`) and `enricher.py:788` (`<`).
- Behaviour-neutral except what the plan declares. Re-derived from `status-badge.tsx`: `verified` has no tone entry, so today's badge is neutral; `identified` maps to `info`, so `tone="neutral"` is what keeps the colour; the label is what is rendered. The status filter passes its value straight to the backend's exact-match filter (`page.tsx:153`, `visitors_helpers.py:115`), and the backend writes only six status values, so `provider_candidate` matches nothing today. The live vocabulary was re-counted in `apps/api`: `anonymous`, `candidate`, `identified`, `merged`, `unresolvable`, `vpn_filtered`. No seventh.

### Dimension findings

Dimension findings:
- Infra fit: PASS — package path is free (`apps/api/definitions/` and `apps/web/src/lib/definitions*` do not exist); `vitest.config.ts` includes `src/**/*.test.ts`; no model imports a service; the four `__init__.py` files on the import path are empty or import nothing from the new package. Port 5433 is closed today (user action 3).
- Test coverage: PASS — every developed behaviour has a Fully-Automated gate or, for the render half of AC-4, an Agent-Probe; nothing rests on a Known-Gap alone. Notes N2, N5.
- Breaking changes: PASS — no path, key, parameter or schema change. Two OpenAPI component names change; nothing in `tests/`, `apps/web/e2e`, `apps/extension` or `docs` reads them. No test asserts the old skip-message wording or the old `_RULES` text.
- Security surface: PASS — no auth, billing, schema, secret or trust-boundary change; no new external call; outreach guard file diff-gated; tenant check unchanged. Evidence pack not required.
- Entry Gate / Step A0 feasibility: PASS — three user actions, each with a stated outcome; no deadlock. Notes N3, N6, N7.
- D-1, D-2 / Steps A and B feasibility: PASS — highest-risk edit `models/visitor.py:286`; mitigated by G1-4 in both import orders. Note N4.
- D-3 feasibility: PASS — names, signature and module path match the Phase 2 plan and the registry.
- D-4 / Step C feasibility: PASS — highest-risk edit is the TypeScript rename across three files; mitigated by scan (f) and G1-13.
- D-5 feasibility: PASS — the test that reads `kpi.py` and `conviction.py` as text is in G1-2, and B2 forbids the string.
- D-6 / Step D feasibility: PASS — highest-risk edit `visitors/page.tsx:402-403`; a dropped `tone="neutral"` now fails scan (i). Note N1.
- Test Gates section: PASS — commands match `process/context/tests/all-tests.md`; all thirteen target files exist.

Totals: 0 FAILs / 0 CONCERNs / 11 PASSes. Net gate: PASS.

Vacuous-green check: no developed behaviour rests on a Known-Gap alone. "The five dashboard edits render as today" is proven at source by scan (i) (Fully-Automated) and by the E4 source review (Agent-Probe). The browser observation is a named residual with a backlog stub, not the reason anything passes.

### Notes (low severity; not concerns)

| # | Note | Settled by |
|---|---|---|
| N1 | D2 says "the six web files"; seven web files are edited (the two visitor pages, `intent-score-info.tsx`, `page-help.tsx`, `contacts/page.tsx`, `api-types.ts`, `api.ts`). The tables are right | E15 |
| N2 | A0.2 records baselines for G1-10, G1-11 and G1-13 but not for G1-7 (vitest) or G1-8 (lint). 90 other files are dirty, so a failure that predates the phase is possible. Not measured here | E17 |
| N3 | A0.7 covers "port closed" and "table absent" but not other connection errors (database missing, login refused) | E16 |
| N4 | The Python names of the two status tuples and the label constant are not pinned; only the TypeScript names are. Phase 2 reads the final names from the Forward Preview | E18 |
| N5 | Step C renames the backend before the drift test exists (D3), so the test never shows the backend half of scan (f) red. It was shown red by hand this pass | E19 |
| N6 | If the production count is non-zero, the supplement that follows must also rewrite scans (d) and (i), AC-4 and the D-6 table. Not a deadlock: EXECUTE does not start | Plan-agent, only if that outcome occurs |
| N7 | Port 5433 is closed today; the Hybrid gates need it | User action 3; E20 |
| N8 | "Resume and Execution Handoff" still describes this contract as the cycle-2 one. This validator may write this section only | Orchestrator, at the next plan touch |

### Parallel strategy
Parallel strategy: sequential
Choice: sequential
Signals: 3/7 — S1 three areas (`apps/api`, `apps/web`, `tests`), S4 phase program, S7 five or more files; dominant: S7
Agent count: 1 (one vc-execute-agent, model opus; Steps A0 → A → B → C → D → E in order)
Rationale: each step feeds the next (registry before call sites, scans before the edits they guard). Nothing to split.

| Strategy | Agent count | Fit |
|---|---|---|
| Sequential | 1 (opus) | Best fit |
| Parallel subagents | 2 (backend opus, web opus) | Possible, but the drift test reads both sides and must be written first |
| Workflow | 6 steps × 1 agent | No gain over sequential |
| Agent team | 2 members × 1 round | Not needed; no mid-run coordination |

Cost guard: not triggered. EVL: 1 vc-tester (opus) re-running G1-1 to G1-13.

### Plan updates applied
None by this validator, which may write this section only. The cycle-2 requests P1–P9 were applied to the body by vc-plan-agent on 13-10-26 and each was verified above. No further plan change is requested.

### Execute-agent instructions

| # | Instruction | Trigger |
|---|---|---|
| E1 | Run `git status --short` on every Phase 1 file. If any carries another session's change, stop and report BLOCKED. Never stash, checkout, reset, rebase or commit. Find every edit target by its text, not its line number | A0.1 |
| E2 | Keep every comparison operator exactly. `resolution_tasks.py:142` stays `>=`; `enricher.py:788` stays `<` on `(visitor.intent_score or 0)`. Registry constants are `int` | Step B |
| E3 | Comments in `kpi.py` and `conviction.py` must not contain the string `RESOLUTION_MIN_INTENT` | B2 |
| E4 | The assistant-rule test asserts `str(RESOLUTION_FLOOR) in _RULES`, `"40" not in _RULES`, and that the source of `routers/ai.py` has no `intent>=40` | A5 |
| E5 | The purity subprocess allows the packages `apps` and `apps.api` themselves and fails on any other `apps.api.*` name outside `apps.api.definitions`. Launch it with `sys.executable` from the repo root | A5 |
| E6 | Scan (d) is case-sensitive and matches the double-quoted lowercase literals only | D3 |
| E7 | Write the D-6 "After (exact)" code character for character. Do not drop `tone="neutral"`. Do not add `candidate` to `idOk`. Do not keep a "Candidate visitor" branch. Do not touch `status-badge.tsx` | D2 |
| E8 | On re-entry after an EVL fix cycle, A0.1 compares against the phase's own touched-file list and `PHASE1_BASE_SHA` | A0.1 re-run |
| E9 | Every new scan is shown red on the tree before its edit, then green after. Record both in the phase report | A0.8 |
| E10 | A0.7 uses the literal local DSN only. Never import `apps.api.config`, never read `.env`, never run alembic | A0.7 |
| E11 | Any test touching `Visitor` or compiling SQL starts with `import apps.api.main  # noqa: F401` | A5 |
| E12 | Rename `setHot` at `contacts/page.tsx:63` and `:72` with the rest | D2 |
| E13 | `identity_classification.py`, `agent_company_resolution.py`, `models/site.py`, `main.py`, `config.py`, `usage_limits.py`, `dashboard.py`, `timeseries.py`, `status-badge.tsx` and `apps/api/migrations/` are read-only | whole phase |
| E14 | One pytest process and one Playwright fleet at a time on this machine. Do not commit; report "ready to commit" | whole phase |
| E15 | D2 covers seven web files, not six: the two visitor pages, `intent-score-info.tsx`, `page-help.tsx`, `contacts/page.tsx`, `api-types.ts`, `api.ts` | D2 |
| E16 | Any other failure to reach the local database at A0.7 (database missing, login refused, `psql` error) is recorded as "not run — <the error>" and the phase continues. Do not create a database, do not change the DSN, do not use port 5432 | A0.7 |
| E17 | At A0.2 also run G1-7 and G1-8 once on the unmodified tree and record the result. If either fails before any edit, in a file this phase does not own, stop and report; do not fix another session's file and do not carry on with a red baseline | A0.2 |
| E18 | Name the Python constants in `vocabulary.py` as the TypeScript mirror names them: `IDENTITY_STATUSES`, `RETIRED_IDENTITY_STATUSES` (tuples, same order as D-6) and `RECENTLY_ACTIVE_CONTACT_LABEL = "Recently active contact"`. List every final name in the Forward Preview | A2, E5 |
| E19 | Before C3, run the three D-4 patterns with `grep` over `apps/api` and `apps/web/src` and paste the hits into the phase report as the red record for scan (f)'s backend half. Expected: 7 identifier hits in `routers/hot_contacts.py`, and the phrase at line 1 of both `hot_contacts.py` files | before C3 |
| E20 | If ports 5433 and 6379 are not both listening when a Hybrid gate is due, do not point the gate at port 5432 or any other database. Record G1-5, G1-6 and G1-11 as "not run — listeners absent", finish the Fully-Automated gates, and report DONE_WITH_CONCERNS; the phase is not complete until they run | G1-5, G1-6, G1-11 |
| E21 | Copy the operator's production count into the phase report word for word from the handoff. If the handoff does not contain it, stop: EXECUTE is not licensed | A0.7 |

### Test gates (C3 5-column table)

Precondition for every Hybrid row: `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` shows both listeners. All pytest commands run from the repo root.

gap-resolution legend: A proven now · B gate added by this plan's checklist · C deferred to a named later phase · D backlog stub.

| criterion id | behavior | strategy | proving test | gap-resolution |
|---|---|---|---|---|
| AC-1, AC-17 | Four bands defined once; values 20/40/60/70; no loose copy in backend logic | Fully-Automated | G1-1 `.venv/bin/python3.11 -m pytest tests/unit/test_definitions_registry.py -q` | B |
| AC-3 (definition half) | Zero-import leaf; nine predicate homes resolve; four SQL predicates compile | Fully-Automated | G1-1 (same command) | B |
| AC-5 | Assistant rules state the registry floor and not 40 | Fully-Automated | G1-1 (same command, assistant-rule case) | B |
| AC-17, AC-18 | Existing threshold consumers unchanged | Fully-Automated | G1-2 `.venv/bin/python3.11 -m pytest tests/test_kpi.py tests/test_hot_alert.py tests/test_conviction.py tests/unit/test_conviction.py tests/unit/test_timeseries.py tests/unit/test_identity_classification.py tests/unit/test_resolution_eligibility_floor.py -q` | A |
| AC-2 | Python and TypeScript bands and vocabulary agree; a changed or deleted band fails | Fully-Automated | G1-3 `.venv/bin/python3.11 -m pytest tests/unit/test_definitions_frontend_drift.py -q` (a)(b)(c) | B |
| AC-4 (source) | No retired-vocabulary literal in dashboard sources | Fully-Automated | G1-3 (d) | B |
| AC-4 (source) | Each of the five dashboard edits is written in its locked, render-neutral form | Fully-Automated | G1-3 (i) | B |
| AC-5 | Dashboard copy takes its numbers from the mirror | Fully-Automated | G1-3 (e)(h) | B |
| AC-6 | Rename complete on identifiers and docstrings | Fully-Automated | G1-3 (f) | B |
| AC-1 | No literal band comparison in the two visitor pages | Fully-Automated | G1-3 (g) | B |
| AC-18 | No circular import, both orders | Fully-Automated | G1-4 `APP_ENV=test MOCK_EXTERNAL_APIS=true DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -c "import apps.api.models.visitor, apps.api.definitions.predicates, apps.api.main"` then the same prefix with `-c "import apps.api.main, apps.api.definitions.predicates, apps.api.models.visitor"` | B |
| AC-5 | Assistant prompt carries the floor end to end | Hybrid | G1-5 `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_ai_ask.py -q` | B |
| AC-6 | Route, payload, tenant isolation and skip messages intact after the rename | Hybrid | G1-6 `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/integration/test_hot_contacts.py tests/unit/test_hot_contacts_query.py tests/test_resolve_skip_messages.py -q` | A |
| AC-2 | TypeScript mirror holds the four values and six status names | Fully-Automated | G1-7 `cd apps/web && npm run test` | B |
| AC-4, AC-6 | No lint regression; no missed TypeScript rename or import | Fully-Automated | G1-8 `cd apps/web && npm run lint`; G1-13 `cd apps/web && npx tsc --noEmit` (pass = exit 0; exit 0 measured 13-10-26) | A |
| AC-4 (render) | Dashboard edits render the same as today for live statuses | Agent-Probe | Source review of the five D-6 sites against `status-badge.tsx:15-72`, written line by line into the phase report (E4): post-edit line, the badge lines it relies on, rendered result for `identified`, `candidate`, `merged` | A |
| AC-18 | Existing visitors-page legs still pass (no identified/candidate leg exists) | Hybrid | G1-9 `cd apps/web && npx playwright test e2e/visitors.spec.ts` — CONDITIONAL on the Clerk auth harness; proves nothing for AC-4 | D |
| AC-18 | Unit lane at or above the A0.2 baseline, no new skips | Fully-Automated | G1-10 `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` | A |
| AC-18 | Integration lane at or above the A0.2 baseline | Hybrid | G1-11 `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15" .venv/bin/python3.11 -m pytest tests/ -m integration -q` — no other pytest process running | A |
| AC-16 | Outreach guard file byte-identical and behaving | Fully-Automated | G1-12 `git diff --exit-code HEAD -- apps/api/services/identity_classification.py && .venv/bin/python3.11 -m pytest tests/unit/test_agent_origin_exclusion.py tests/unit/test_identity_classification.py -q` | A |

Named residual (not a strategy): a browser leg that renders an identified and a candidate row — gap-resolution D, stub `process/general-plans/backlog/definitions-registry-phase-1-residuals_NOTE_24-12-26.md` (written in E1); harness stub already exists at `process/features/visitors-identity/backlog/privacy-hold-clear-e2e-auth-harness_NOTE_09-08-26.md`.

Failing stubs (Fully-Automated rows that need new tests; red-first starting points for EXECUTE, not files on disk):

```
test("should define the four bands once with values 20/40/60/70 and no loose copy in backend logic", () => { throw new Error("NOT IMPLEMENTED — TDD stub: four bands defined once; values 20/40/60/70; no loose copy in backend logic") })
test("should keep the definitions leaf import-free, resolve nine predicate homes and compile four SQL predicates", () => { throw new Error("NOT IMPLEMENTED — TDD stub: zero-import leaf; nine predicate homes resolve; four SQL predicates compile") })
test("should state the registry floor and not 40 in the assistant rules", () => { throw new Error("NOT IMPLEMENTED — TDD stub: assistant rules state the registry floor and not 40") })
test("should fail when a TypeScript band or vocabulary value is changed or deleted", () => { throw new Error("NOT IMPLEMENTED — TDD stub: Python and TypeScript agree; a changed or deleted band fails") })
test("should find no retired-vocabulary literal in dashboard sources", () => { throw new Error("NOT IMPLEMENTED — TDD stub: no retired-vocabulary literal in dashboard sources") })
test("should find each of the five dashboard edits written in its locked, render-neutral form", () => { throw new Error("NOT IMPLEMENTED — TDD stub: each of the five dashboard edits is written in its locked, render-neutral form") })
test("should find dashboard copy taking its numbers from the mirror", () => { throw new Error("NOT IMPLEMENTED — TDD stub: dashboard copy takes its numbers from the mirror") })
test("should find no Hot*Contact identifier or docstring phrase", () => { throw new Error("NOT IMPLEMENTED — TDD stub: rename complete on identifiers and docstrings") })
test("should find no literal band comparison in the two visitor pages", () => { throw new Error("NOT IMPLEMENTED — TDD stub: no literal band comparison in the two visitor pages") })
test("should import models, predicates and main in either order without a circular import", () => { throw new Error("NOT IMPLEMENTED — TDD stub: no circular import, both orders") })
test("should hold the four values and six status names in the TypeScript mirror", () => { throw new Error("NOT IMPLEMENTED — TDD stub: TypeScript mirror holds the four values and six status names") })
```

Legacy line form:

- registry package: Fully-automated: G1-1 | Fully-automated: G1-4
- backend call sites: Fully-automated: G1-2 | hybrid: G1-11 + local PG/Redis
- frontend mirror and scans: Fully-automated: G1-3, G1-7, G1-8, G1-13 | agent-probe: source review of the five D-6 sites | known-gap: browser render leg, documented
- copy and rename: Fully-automated: G1-1, G1-3 | hybrid: G1-5, G1-6 + local PG/Redis
- outreach guard: Fully-automated: G1-12
- full lanes: Fully-automated: G1-10 | hybrid: G1-11

Regression suite (after all steps): G1-10, G1-11, G1-12, G1-7, G1-8, G1-13.

### What This Coverage Does NOT Prove

What this coverage does NOT prove:

- G1-1: that call sites behave the same at request time; a threshold held in a local variable with another name; a band written inside a raw SQL string.
- G1-2: any database-backed path.
- G1-3: that pages render; copy outside `apps/web/src` (emails, `public/beam/index.html`, marketing files). Scan (i) proves the locked text is present, not that it displays as intended.
- G1-4: anything at request time; settings other than the two pinned URLs still load from `.env`.
- G1-5: what the live model answers; the test fakes `gemini_generate`.
- G1-6: UI wording on the contacts page.
- G1-7: rendering; it runs in a node environment with no DOM.
- G1-8 / G1-13: runtime behaviour in a browser.
- G1-9: nothing about identified or candidate rows. The spec has no such leg, and the authenticated legs cannot run without the Clerk harness.
- D-6 source review: an argument from source, not an observation. Badge colour, the header role line and the enrichment control are not seen in a browser by any gate.
- G1-10 / G1-11: only that the lanes did not shrink against a baseline taken at A0.2.
- G1-12: callers that pass wrong arguments to the guard.
- No gate: whether production holds `verified` or `provider_candidate` rows. Only the operator's query answers that.

### High-risk pack
Required: no
No auth, billing, schema, public API key, deploy or secret change. The one OpenAPI component rename has no consumer.

### Backlog artifacts to create during durable capture
- `process/general-plans/backlog/recently-active-contact-route-alias_NOTE_24-12-26.md` — the unrenamed `/contacts/hot` URL (plan step E1).
- `process/general-plans/backlog/definitions-registry-phase-1-residuals_NOTE_24-12-26.md` — the four unrouted *enriched* call sites, the four stale comments and docstrings, the missing identified/candidate render leg (plan step E1).

### Known gaps on record
- Browser render leg for identified and candidate rows — named residual, stub written in E1; depends on the existing harness stub `process/features/visitors-identity/backlog/privacy-hold-clear-e2e-auth-harness_NOTE_09-08-26.md`.
- Four inline *enriched* call sites (`segments.py:77`, `segmentation_tasks.py:42,62`, `segmentation_trigger.py:65`) — named residual in the plan (D-3), the umbrella and the registry, with a backlog stub and a Phase 2 scan that fails on a fifth copy. Phase 1 claims only the definition half of AC-3.

Open gaps: none. Notes N1–N8 are recorded above and settled by E15–E21, the user actions, or the orchestrator.

### Accepted by
Accepted by: not applicable — the gate is PASS and no concern is carried. The three user actions under "Before EXECUTE" are entry conditions, not acceptances.
