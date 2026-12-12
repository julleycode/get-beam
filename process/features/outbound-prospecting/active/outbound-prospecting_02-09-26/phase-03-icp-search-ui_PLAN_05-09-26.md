---
name: plan:outbound-prospecting-phase-03-icp-search-ui
description: "Outbound Prospecting — Phase 3: URL→ICP inference, ICP filter definition, provider search with paging + credit preview, provenance-first review list, ranking that degrades without icp-fit v2, jurisdiction exclusion at list build"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: plan
  feature: outbound-prospecting
  phase: 3
---

# Phase 3 — ICP + Search UI

**Program:** outbound-prospecting
**Umbrella plan:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting-umbrella_PLAN_05-09-26.md`
**Date**: 05-09-26
**Status**: ⏳ PLANNED
**Complexity**: COMPLEX (phase of a phase program)
**Phase status:** ⏳ PLANNED
**Report destination:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-03-icp-search-ui_REPORT_05-09-26.md`
**Execute anchor:** this file is the primary execute anchor for this phase; supporting phase files (context only, never execute targets) are the umbrella plan and `phase-blast-radius-registry.md`.
**depends-on:** Phase 2 (provider registry + verification + provenance + credits). **Parallel-safe with:** Phase 4a.

---

## TL;DR

Phase 3 is the first user-visible outbound surface. A workspace owner pastes a URL, Beam infers 3–5
buyer segments with fit scores, the owner turns one into an ICP filter, runs a paged provider search
with a credit preview, and reviews candidate rows whose cards lead with provenance and whose
excluded rows state *why* they are excluded. Session goal, observable: **on a workspace with zero
sites, a user goes URL → inferred ICP → search → reviewed candidate list, with every row carrying
provider + retrieval date, every non-US row visibly excluded, and no site selector anywhere on
screen.**

Three findings from discovery change the stub's assumptions and are load-bearing:

1. **The "content reader behind `ENABLE_CONTENT_READER`" is the wrong module.**
   `apps/api/services/content_reader.py` fetches YouTube (via `yt-dlp`) and Reddit only — it cannot
   fetch an arbitrary customer URL. The correct reuse target is
   `apps/api/services/site_content.py::fetch_site_content(url)` (SSRF-guarded via `url_guard`,
   mock-first, returns title/meta-description/extracted text). Its own module docstring states
   explicitly why it does *not* reuse `content_reader.py`. `research-b-explee-competitors_REF` §8
   row 1 records the wrong module; treat that row as corrected here.
2. **`icp_fit_v2.py` does not exist on `main`** (`icp-fit-semantic` is mid-PVL), and its plan
   explicitly forbids serving v2 in ranking within its own scope. Phase 3 therefore mirrors Phase
   6's ranker pattern: an **import-availability check**, not an assumption. v1
   (`apps/api/services/icp_fit.py::estimate_icp_fit`) exists, is pure and needs no flag — it is the
   deterministic floor.
3. **Two files Phase 3 needs are not claimable** — see `## Potential Blast Radius Conflicts`.

---

## Overview

Phase 3 is where AC-1's "no site id anywhere" is proven in a browser, and where jurisdiction
exclusion first becomes visible (non-US rows excluded with a stated reason, DE/VN refused with no
override control anywhere in the UI).

Ranking consumes the in-flight **icp-fit semantic scorer** only when it is both present on the
branch and its serve flag is on, and **degrades** to a deterministic local ordering otherwise. Phase
3 does not own that scorer and must not edit it.

Context: `process/context/all-context.md`, `process/context/tests/all-tests.md` (Playwright rules —
read before writing any e2e), `apps/web/e2e/`, `apps/web/playwright.config.ts`.

---

## Entry Gate

- Phase 2 exit gate green (providers return candidates with provenance; verification gate exists;
  credits counter + fail-closed daily spend cap live).
- Phase 1 shipped `verify_workspace_access`, the `prospects` / `prospect_provenance` store and
  `is_sendable_prospect()`.
- **ICP-persistence gate (see Conflicts):** confirm at RESEARCH whether Phase 1's `workspaces` table
  carries an ICP JSONB column. If not, take Fallback B below — do not add a migration.

**Depends-on:** Phase 2. **Parallel-safe with:** Phase 4a (disjoint file groups — see registry).

---

## SPEC Acceptance Criteria This Phase Proves

| AC | Contribution | proven by | strategy |
|---|---|---|---|
| AC-1 | Outbound screens render for a workspace with zero sites; no site selector; inbound-only surfaces absent, not erroring. | `test_outbound_search_zero_sites` (integration) + `outbound-search.spec.ts` "renders with no site selector" | Fully-Automated (backend) + Hybrid (browser leg) |
| AC-3 | Foreign workspace id ⇒ 404 on every Phase 3 route; viewer may search, not approve a filter. | `test_outbound_search_tenancy_404_sweep` | Fully-Automated |
| AC-4 | Ranked candidate list; every row names provider + retrieval date; no placeholder shown as verified. | `test_candidate_rows_carry_provenance` + `test_unverified_never_labelled_verified` | Fully-Automated |
| AC-11 (list-build leg) | Non-US excluded before approval with a visible reason; DE/VN refused; EU/EEA shown unavailable, not a toggle. | `test_list_builder_jurisdiction.py::test_no_input_admits_de_or_vn` (exhaustive sweep) + `outbound-search.spec.ts` "excluded row states its reason" | Fully-Automated (rule) + Hybrid (visible reason) |
| AC-19 | Flag-off leaves zero screen and 404 routes; flag-on + mock completes the search journey with zero network. | `test_outbound_search_flag_off_404` + `test_search_journey_mock_no_network` | Fully-Automated |

Every criterion above names a proving scenario and exactly one strategy. No criterion in this phase
is carried on Known-Gap alone.

---

## Scope

**In scope**

- URL → ICP inference: fetch via `site_content.fetch_site_content`, structure via
  `gemini_generate_json`, sanitize through `agents/prompt_safety.py`, emit 3–5 buyer segments with
  fit scores.
- ICP filter shape: titles, seniorities, locations (US-restricted), headcount band, industry.
  Persisted per the conflict resolution below.
- Search execution against the Phase 2 registry with **paging** and a **credit preview** before the
  paid call.
- Dedupe against the suppression list and against existing `prospects` rows in the workspace.
- Candidate review list + detail with the provenance card (provider, retrieval date, fields,
  confidence, expiry) and **per-row exclusion reasons** (jurisdiction fail-closed, unverified,
  suppressed, expired).
- Ranking: consume icp-fit v2 only when present **and** its serve flag is on; deterministic v1-based
  fallback otherwise.
- Web surface: `/dashboard/outbound` section with its own nested layout + sub-nav, types and API
  client methods (append-only).
- Playwright e2e for the search journey (flag ON, mock mode).
- **Nice-to-have, explicitly last:** count-only TAM preview (`total_matching` from the registry
  without materializing rows). Ship only if Steps A–E are green; otherwise defer with a backlog stub.

**Out of scope**

- Campaigns, sequences, approval of *templates*, sending (Phase 4a).
- Editing `icp_fit.py`, the icp-fit v2 modules, `site_analysis.py`, `site_content.py`,
  `content_reader.py`, or any `campaigns/` inbound page.
- Warm/inbound-triggered suggestions (Phase 6).
- Any migration. Phase 3 ships **none** (registry rule).

---

## Blast Radius

Claimed in `phase-blast-radius-registry.md` § Phase 3.

| Path | Action | Note |
|---|---|---|
| `apps/api/routers/outbound_search.py` | CREATE | registry-claimed |
| `apps/api/schemas/outbound_search.py` | CREATE | registry-claimed |
| `apps/api/services/outbound/ranking.py` | CREATE | registry-claimed; Phase 6 imports it read-only |
| `apps/api/services/outbound/list_builder.py` | CREATE | registry-claimed |
| `apps/api/services/outbound/icp_inference.py` | CREATE | **addition beyond the registry's enumerated list**, inside Phase 3's exclusive `services/outbound/` namespace; claimed by no other phase — recorded, not taken from anyone |
| `apps/api/main.py` | MODIFY (append one mount block) | registry: Phase 3 is third appender |
| `apps/api/config.py` | MODIFY (append ≤3 settings **inside** the Phase-2 `─── Outbound prospecting ───` block) | registry explicitly permits appending; never restructure |
| `apps/web/src/app/dashboard/outbound/**` | CREATE | registry-claimed; includes `outbound/layout.tsx` (sub-nav) which later phases append to |
| `apps/web/src/lib/api-types.ts` | MODIFY (append) | **FIRST appender**; 4a → 4b → 5 → 6 append after |
| `apps/web/src/lib/api.ts` | MODIFY (append) | FIRST appender, same order |
| `apps/web/e2e/outbound-search.spec.ts` | CREATE | registry-claimed |
| `tests/integration/test_outbound_search.py` | CREATE | registry-claimed |
| `tests/unit/test_outbound_ranking.py` | CREATE | registry-claimed |
| `tests/unit/test_list_builder_jurisdiction.py` | CREATE | registry-claimed |
| `tests/unit/test_icp_inference.py` | CREATE | addition, Phase-3-exclusive test file |

READ-ONLY (imported, never edited): `apps/api/services/site_content.py`,
`apps/api/services/gemini_client.py`, `apps/api/agents/prompt_safety.py`,
`apps/api/services/icp_fit.py`, `apps/api/services/suppression.py`, Phase 1's
`workspace_access.py` / `prospect_gate.py`, Phase 2's `services/prospecting/**`, and the icp-fit v2
modules if present.

**Risk class:** none of the six high-risk classes. No schema change, no auth change, no secrets, no
billing surface. The public API surface added is new and flag-gated only. Blast radius ≈ 10 new
files + 4 narrow append-only modifications, all inside `apps/api` and `apps/web`.

---

## Potential Blast Radius Conflicts

**BOTH RESOLVED 05-09-26** by the outer-PLAN consistency review, and both in Phase 3's favour. See
the umbrella's `## Pre-PVL Conflict Resolution` (C4, C8) and `## Pre-PVL Arbitration Log (05-09-26)`
(A4, A8). Original flags kept below for provenance; each carries its resolution inline.

Two files Phase 3 needs were owned elsewhere or unowned. Per the registry rule, Phase 3 did **not**
take either — both were surfaced for orchestrator arbitration.

### Conflict 1 — persisting the ICP definition (`workspaces` model / migration)

- **Need:** the ICP filter must survive a page reload and be re-run.
- **Blocker:** the registry gives Phase 3 **no migration** ("Phases 0, 3 and 5 ship no migration")
  and `apps/api/models/workspace.py` is Phase 1's.
- **Requested resolution (preferred):** a SUPPLEMENT REQUEST to Phase 1 to add one nullable column
  in its existing migration — `workspaces.icp_definition: JSONB NULL` (whole filter object, schema
  versioned via an inner `"v": 1` key, exactly like `sites.site_profile`). Zero cost to Phase 1, and
  it keeps Phase 3 migration-free. Phase 1 is upstream, so this must be raised **before Phase 1
  EXECUTE**, at Phase 3 RESEARCH at the latest.
- **RESOLVED 05-09-26 — the SUPPLEMENT REQUEST WAS GRANTED.** `workspaces.icp_definition JSONB NULL`
  is now in Phase 1's registry migration claim and in its checklist as Step A1b, marked
  time-sensitive (before Phase 1 EXECUTE). **Fallback B below is therefore no longer the expected
  path** — it is retained only as a contingency for the case where Phase 1 somehow executes without
  the column (also recorded as umbrella Risk 6). Phase 3 should confirm the column exists at its own
  RESEARCH before assuming either path.
- **Fallback B (contingency only — unblocks Phase 3 unilaterally if Phase 1 shipped without the column):**
  the ICP is **request-scoped** — the client posts the full filter object on every search, and the
  saved-ICP surface is deferred to Phase 4a (whose campaign row already stores filters as JSONB per
  its Step A). Cost: the "saved ICP" UX moves to 4a; AC coverage is unaffected (no AC requires ICP
  persistence in Phase 3). Record the deferral as a backlog stub
  `outbound-saved-icp-surface_NOTE_{date}.md`.

### Conflict 2 — the dashboard nav entry (`apps/web/src/app/dashboard/layout.tsx`)

- **Need:** a reachable entry point to `/dashboard/outbound`.
- **Blocker:** `apps/web/src/app/dashboard/layout.tsx` is claimed by **no phase** and is not listed
  in the registry's shared-file arbitration table, yet Phases 3, 4a, 4b, 5 and 6 all add screens
  under `/dashboard/outbound`.
- **Requested resolution:** add the file to the arbitration table with the same rule as
  `api-types.ts` — **append-only, in phase order, Phase 3 first appender**. Phase 3's append is one
  new `OUTBOUND_ITEMS: NavItem[]` group with a single entry, rendered only when the master flag is
  exposed to the client; it must not reorder or edit `EASYTRACK_ITEMS`, `EASYENGAGE_ITEMS`, or
  `GENERAL_ITEMS`.
- **RESOLVED 05-09-26 — GRANTED.** `apps/web/src/app/dashboard/layout.tsx` is now in the registry's
  shared-file arbitration table with exactly the requested rule: **append-only, in phase order,
  Phase 3 first appender**, then 4a → 4b → 5 → 6. Phase 3 lands the `OUTBOUND_ITEMS: NavItem[]` group
  and its render block; later phases add entries to that group and never reorder or edit
  `EASYTRACK_ITEMS`, `EASYENGAGE_ITEMS`, `GENERAL_ITEMS` or `ADMIN_ITEM`.
- **Fallback (no longer needed, kept for provenance):** ship `outbound/layout.tsx` with its own
  sub-nav, reachable by direct URL only, and record `outbound-dashboard-nav-entry_NOTE_{date}.md`.
  This would have been a UX gap, not an AC gap.

`apps/web/src/middleware.ts` is **not** a conflict: `/dashboard/outbound` is non-public under the
existing Clerk matcher and is protected automatically. No middleware edit is needed or permitted.

---

## Implementation Checklist

Ordering is dependency-true. Each step carries its own gate; run that gate before starting the next
step (per-section test-gate rule, never batched to the end).

### Step A — URL → ICP inference

- [ ] **A1.** Create `apps/api/services/outbound/icp_inference.py`. Public surface:
  `build_inference_prompt(content: SiteContent) -> str`, `sanitize_icp(raw: dict) -> dict`,
  `async infer_icp_from_url(url: str) -> dict`, `mock_icp(url: str) -> dict`. Mirror the structure of
  `apps/api/services/site_analysis.py` (`build_structuring_prompt` / `sanitize_profile` /
  `mock_profile` / `analyze_site`) — that module is the in-repo precedent for URL → structured JSON.
  Import `fetch_site_content` from `services/site_content.py` **read-only**; never construct a bare
  `httpx.AsyncClient` (`site_content` is the single SSRF choke point for this path).
- [ ] **A2.** Mock branch **first statement** of `infer_icp_from_url`: `if settings.mock_external_apis:
  return mock_icp(url)`. Defence in depth — `fetch_site_content` already short-circuits, and this
  makes the Gemini leg unreachable in mock too (AC-19 "zero network").
- [ ] **A3.** Prompt fence: pass every field of the fetched `SiteContent` (title, meta description,
  extracted text) through `prompt_safety.clean_text(...)` and embed the block via
  `prompt_safety.wrap_untrusted(...)`. Customer-site text is hostile input by the same rule as
  visitor text (`all-context.md` AI Layer). Never log the fetched body — host + byte count only.
- [ ] **A4.** Structure with `gemini_generate_json(prompt, validate=_validate_icp)`. Do **not** pass a
  thinking kwarg: `gemini_generate_json` delegates to `gemini_generate` without `grounding`, and that
  path already sets `thinkingConfig: {"thinkingBudget": 0}` (`gemini_client.py:122`). Adding a kwarg
  would be inventing an API — **UNVERIFIED if a future caller needs it; confirm in phase RESEARCH**.
- [ ] **A5.** `sanitize_icp` caps hard: 3–5 segments (reject <3 by re-prompt through `validate`, cut
  at 5), per segment `{name, description, fit_score:int 0-100, titles:[≤8], seniorities:[≤5],
  industries:[≤8], headcount_band:str|None}`; every string `clean_text`-ed and length-capped;
  unknown keys dropped; stamp `{"v": 1}`. Unparseable ⇒ return `{}` and surface "couldn't read that
  page", never a 500.
- [ ] **A6.** Endpoint `POST /api/v1/outbound/icp/infer` (body `{url}`) — authed,
  `verify_workspace_access(..., min_role="member")`, rate-limited per workspace via the existing
  slowapi limiter pattern, master-flag gated (404 when off).
- **Gate A:** `.venv/bin/python -m pytest tests/unit/test_icp_inference.py -m unit -q` → 0 failed.

### Step B — ICP filter shape + search API

- [ ] **B1.** `apps/api/schemas/outbound_search.py`: pydantic `IcpFilter` (`titles: list[str]`,
  `seniorities: list[str]`, `locations: list[str]`, `headcount_band: str | None`,
  `industries: list[str]`), `SearchRequest` (`filter`, `page`, `page_size`),
  `CandidateOut` (identity fields + `provenance: ProvenanceOut` + `excluded: bool` +
  `exclusion_reason: str | None`), `SearchResponse` (`candidates`, `page`, `page_size`,
  `has_more`, `credit_preview`, `total_matching: int | None`).
  **`locations` is validated US-only at the schema layer** — a non-US location value is a 422, so a
  non-US search cannot even be expressed. This is the first of two independent jurisdiction fences.
- [ ] **B2.** `apps/api/routers/outbound_search.py`:
  `POST /api/v1/outbound/search/{workspace_id}/preview` (count + credit estimate, **no paid call**),
  `POST /api/v1/outbound/search/{workspace_id}` (paged execution),
  `GET /api/v1/outbound/search/{workspace_id}/candidates/{candidate_id}` (detail).
  Every handler: `Depends(get_current_user)` → `await verify_workspace_access(db, workspace_id, user,
  min_role="viewer"|"member")` → master-flag check. Follow `routers/segments.py` exactly for shape.
  **404, never 403,** on a foreign workspace id.
- [ ] **B3.** Wire to the Phase 2 registry for execution; paging is passed through to the provider
  (**UNVERIFIED — the registry's paging parameter names come from Phase 2's `ProviderResult` /
  search interface; confirm in phase RESEARCH against the shipped Phase 2 code, never from memory**).
- [ ] **B4.** Credit preview reads Phase 2's credits counter and returns
  `{estimated_credits, remaining, would_exceed: bool}` **before** any paid call. `would_exceed` ⇒ the
  execute endpoint refuses with a 402-shaped payload rather than partially spending.
- [ ] **B5.** Mount in `apps/api/main.py`:
  `app.include_router(outbound_search.router, prefix="/api/v1/outbound/search", tags=["outbound"])`
  — appended after Phase 2's block, never reordering an earlier mount.
- [ ] **B6.** Append to `apps/api/config.py` **inside** the Phase-2 outbound block:
  `outbound_search_page_size: int = 25`, `outbound_icp_infer_daily_limit: int = 10`. Both must be
  *declared* — `model_config` uses `extra: "ignore"`, so an undeclared env var is silently dropped
  and every flag test would run vacuously.
- **Gate B:** `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/integration/test_outbound_search.py -m integration -q` → 0 failed.

### Step C — Ranking (icp-fit adapter + deterministic fallback)

- [ ] **C1.** `apps/api/services/outbound/ranking.py` — **pure, no `settings` import in the scoring
  functions** (a settings read is confined to one thin resolver, AST-asserted like Phase 1's
  `prospect_gate`). Public: `icp_to_site_profile(icp: dict) -> dict`,
  `rank_candidates(candidates, *, icp, scorer) -> list[RankedCandidate]`,
  `resolve_scorer() -> Scorer`.
- [ ] **C2.** `icp_to_site_profile` maps the Phase 3 ICP onto the **schema-v1 `site_profile` shape**
  that `icp_fit.estimate_icp_fit` already consumes (`{"icp": {"personas": [{"role","pain"}],
  "firmographics": {"size_band", "industries", "geography"}}}` — transcribed in `icp_fit.py`'s
  docstring). This is what lets an outbound workspace with **no site** reuse the site-keyed scorer.
- [ ] **C3.** Deterministic floor: call
  `estimate_icp_fit(site_profile=..., job_title=..., seniority_level=..., industry=...,
  company_size=..., country_code=...)` — v1 is pure, sync, present on `main`, and needs no flag.
  Sort by `(score is None, -score, stable_tiebreak_key)` so unscored rows sink but keep a total order.
- [ ] **C4.** v2 adapter, **availability-checked exactly like Phase 6's ranker gate**:
  use v2 only when *all three* hold — (i) `apps/api/services/icp_fit_v2.py` imports successfully,
  (ii) `getattr(settings, "icp_fit_v2_serve_enabled", False)` is true, (iii) an embedder resolves.
  Any miss ⇒ silently fall back to C3 and log `outbound_ranking_v2_unavailable` (no PII).
  Note for RESEARCH: `icp_fit_v2.py` is **absent from `main`** today and its own plan forbids serving
  v2 in ranking within *its* scope — so C4 ships as a dormant adapter, and its quality is a named
  Known-Gap (below), never a proving strategy for an AC.
- [ ] **C5.** Never edit `icp_fit.py` or any v2 module. Add a unit test that greps
  `services/outbound/ranking.py` for a write/mutation of those modules and fails on any hit.
- **Gate C:** `.venv/bin/python -m pytest tests/unit/test_outbound_ranking.py -m unit -q` → 0 failed,
  including a determinism test (identical input list ⇒ byte-identical order over 100 shuffles).

### Step D — Jurisdiction + dedupe at list build

- [ ] **D1.** `apps/api/services/outbound/list_builder.py` — pure. Public:
  `build_list(candidates, *, suppressed_hashes, existing_prospect_keys) -> BuildResult` returning
  `(included, excluded)` where every excluded row carries a machine reason from a **closed enum**:
  `"jurisdiction_non_us" | "jurisdiction_hard_blocked" | "jurisdiction_unknown" | "unverified" |
  "suppressed" | "expired" | "duplicate"`.
- [ ] **D2.** Jurisdiction is delegated to Phase 1's `prospect_gate` constants
  (`ALLOWED_COUNTRIES={"US"}`, `HARD_BLOCKED={"DE","VN"}`) — **imported, never re-declared**, so the
  two modules cannot drift. Missing country ⇒ `jurisdiction_unknown` ⇒ excluded (fail-closed, per
  INNOVATE decision 8). Per decision 8 the `.de`/`.vn` TLD is a **second, independent refuse** —
  a US provider country plus a `.de` email domain still refuses.
- [ ] **D3.** `build_list` takes **no flag, no role and no override parameter**. There is no kwarg,
  setting, or role that can admit a DE/VN row — the exhaustive sweep in D5 is what proves it.
- [ ] **D4.** Dedupe: drop candidates whose blind-index hash is in the workspace's suppression scopes
  (read Phase 1's helper; `suppression.py` itself is Phase 4a's to modify — Phase 3 only reads) or
  whose provider identity key already exists in `prospects` for this workspace ⇒ `"duplicate"`.
- [ ] **D5.** `tests/unit/test_list_builder_jurisdiction.py`: exhaustive parameter sweep over the
  full cartesian product of `country_code ∈ {US, DE, VN, GB, FR, None}` × email TLD ∈
  `{.com, .de, .vn}` × verification ∈ `{pass, fail, absent}` — asserting no combination yields a DE
  or VN row in `included`. Plus a reflection test asserting `build_list` exposes no boolean
  parameter other than the ones listed in D1.
- **Gate D:** `.venv/bin/python -m pytest tests/unit/test_list_builder_jurisdiction.py -m unit -q` → 0 failed.

### Step E — Web surface

Implementer for this step is **`vc-ui-ux-designer`** (fable), applying `vc-frontend-design` guidance:
match the existing shadcn/Radix + Tailwind system, reuse `PageHeader`, `EmptyState`, `ErrorBanner`,
`CardGridSkeleton`, `Badge`, `Card`; never introduce a new design language, never hand-roll a
control that `components/ui/` already provides. Read the actual component source before writing any
selector (Playwright rule 4).

- [ ] **E1.** `apps/web/src/app/dashboard/outbound/layout.tsx` — Phase-3-owned nested layout with the
  outbound sub-nav (Search now; Campaigns / Mailboxes / Usage / Warm appended by later phases).
  **Renders no `SiteSelector` and calls no site-scoped API.** This is the structural guarantee behind
  AC-1: a workspace with zero sites has nothing to select, and `components/site-selector.tsx` would
  render an empty control and fire `api.listSites()` for nothing.
- [ ] **E2.** `apps/web/src/app/dashboard/outbound/page.tsx` — ICP definition screen: URL input →
  "Infer ICP" → 3–5 segment cards with fit scores → "Use this ICP" → editable filter form
  (titles / seniorities / locations / headcount / industry). Locations control offers US regions
  only; EU/EEA is rendered as a **disabled row reading "Not available"** — never a toggle (AC-11).
- [ ] **E3.** `apps/web/src/app/dashboard/outbound/candidates/page.tsx` — search execution + review
  list. Shows the credit preview before the paid run, a progress state while running (search is
  slow — never block the UI), paging controls, and both included and excluded rows. Each excluded
  row shows its reason in plain language ("Outside the United States", "Address not verified",
  "On your suppression list", "Already in your list", "Data expired") — mapped from D1's enum by a
  pure client-side lookup, never by string-matching a backend message.
- [ ] **E4.** Candidate card is **provenance-first**: provider name and retrieval date sit above the
  person's details, with confidence and expiry adjacent. An address without a stored verification
  pass renders an explicit "Unverified — not sendable" badge and the row is non-selectable. Add
  `data-testid` hooks (`outbound-candidate-row`, `outbound-provenance`, `outbound-exclusion-reason`,
  `outbound-credit-preview`) so e2e selectors are specific (Playwright rule 3).
- [ ] **E5.** `apps/web/src/lib/api-types.ts` — **append** `IcpSegment`, `IcpFilter`,
  `OutboundProvenance`, `OutboundCandidate`, `OutboundSearchResponse`, `OutboundCreditPreview`, and
  add them to the trailing type re-export list. Append only; never rewrite an existing block.
- [ ] **E6.** `apps/web/src/lib/api.ts` — **append** `inferIcp(url)`, `previewOutboundSearch(wsId,
  filter)`, `runOutboundSearch(wsId, filter, page)`, `getOutboundCandidate(wsId, id)` as methods on
  `ApiClient` (pattern: `return this.request<T>("/api/v1/outbound/...")`, see `listSites` at
  `api.ts:345`), plus the matching type imports at the head and re-exports at the tail.
- [ ] **E7.** Nav entry per Conflict 2 (append-only single group in `dashboard/layout.tsx`) **or** the
  documented fallback. Do not proceed without the arbitration answer.
- **Gate E:** `cd apps/web && npm run lint` → 0 errors; TypeScript build clean.

### Step F — e2e

- [ ] **F1.** `apps/web/e2e/outbound-search.spec.ts`. Auth comes from the existing harness
  (`e2e/auth.setup.ts` logs in as `demo@getbeam.fyi` over the legacy JWT endpoint with Clerk keys
  blanked by `playwright.config.ts`) — a **generic authed dashboard session is available**; what is
  missing repo-wide is fixture seeding of specific DB state.
- [ ] **F2.** Legs, following the canonical Playwright rules verbatim: no `waitForTimeout()` +
  `isVisible()`; `await expect(locator).toBeVisible({ timeout: 15_000 })`; `.first()` on any `.or()`
  chain; specific selectors (the `data-testid`s from E4).
  (a) `/dashboard/outbound` renders and **no** `[data-testid="site-selector"]` exists anywhere on it.
  (b) Inferring an ICP from a URL yields between 3 and 5 segment cards.
  (c) A search shows the credit preview before results.
  (d) An excluded row renders a non-empty `[data-testid="outbound-exclusion-reason"]`.
- [ ] **F3.** Legs (b)–(d) depend on seeded data. Use the same degradation pattern as
  `connectors-ads-push-warning.spec.ts` — probe for the control and `test.skip(true, "…auth/seed
  harness gap")` when absent — so the spec never goes red for an environmental reason. Leg (a) needs
  no seed and must **never** be skip-guarded.
- **Gate F:** `cd apps/web && npm run test:e2e -- outbound-search.spec.ts` → 0 failed; leg (a)
  reported as **run**, not skipped (a skipped leg (a) does not count as AC-1 evidence).

### Step G — Nice-to-have (only if A–F are green)

- [ ] **G1.** TAM/count-only preview: surface `total_matching` from the registry's count-only query
  on the preview endpoint and render it as "about N people match". Explicitly approximate wording.
  If Phase 2's registry exposes no count-only call (**UNVERIFIED — confirm in phase RESEARCH**),
  drop G1 and write `outbound-tam-preview_NOTE_{date}.md`.

---

## Test Plan (vc-test-coverage-plan — Parts A/B/C)

**Part A — context loaded:** `process/context/tests/all-tests.md` in full plus its routing chain
(`apps/web/e2e/` inventory + `auth.setup.ts`, `apps/web/playwright.config.ts`, `tests/conftest.py`,
`pyproject.toml` markers, `TESTING.md` referenced for docker-compose). Existing blast-radius test
files discovered: none for outbound (all four are new); adjacent precedents read —
`apps/web/e2e/connectors-ads-push-warning.spec.ts` (skip-guard pattern),
`apps/web/e2e/dashboard.spec.ts` (nav assertions), `apps/web/e2e/visitors.spec.ts` (env-guarded
data-dependent leg).

**Container availability:** per `all-tests.md`, `which docker` lies on this machine. Detect with
`lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'`. **"environment-blocked" is not a valid
known-gap category in this repo** — an unrun integration gate must name a non-environmental blocker.

### Area: `apps/api/services/outbound/icp_inference.py`

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Mock mode returns a deterministic 3–5-segment ICP with zero network | `.venv/bin/python -m pytest tests/unit/test_icp_inference.py -m unit -q` | AC-19 mock parity for this leg | that the live model returns useful segments |
| Fully-Automated | Fetched site text is `clean_text`-ed and `wrap_untrusted`-fenced before reaching the prompt | same suite | prompt-injection fence present | that the fence defeats a novel injection |
| Fully-Automated | `sanitize_icp` drops unknown keys, caps at 5 segments, coerces fit scores to 0–100, stamps `v:1` | same suite | schema is closed | — |
| Fully-Automated | An SSRF-refused / unreachable URL yields `{}` and a 200-with-message, never a 500 | same suite | never-raises posture | — |
| Agent-Probe | Real-key inference on 3 real B2B sites produces plausible, non-duplicated buyer segments | operator: set a real `GEMINI_API_KEY`, call `POST /api/v1/outbound/icp/infer`, read the JSON, judge | inference quality | nothing mechanical |

Failing stub (Fully-Automated rows):
```
test("should return a deterministic 3-5 segment ICP in mock mode with zero network", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: mock-mode deterministic ICP")
})
test("should clean_text and wrap_untrusted all fetched site text before prompting", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: prompt fence on fetched site text")
})
test("should drop unknown keys, cap at 5 segments and stamp v:1", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: sanitize_icp closed schema")
})
test("should return empty ICP and no 500 when the URL is unreachable or SSRF-refused", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: never-raises fetch failure")
})
```

### Area: `apps/api/services/outbound/ranking.py`

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Identical input ⇒ byte-identical order across 100 shuffles | `.venv/bin/python -m pytest tests/unit/test_outbound_ranking.py -m unit -q` | determinism (AC-4 ordering stability) | ranking *quality* |
| Fully-Automated | `icp_to_site_profile` output is accepted by `estimate_icp_fit` and yields a non-None score on a full ICP | same suite | the site-free reuse of the site-keyed scorer works | — |
| Fully-Automated | v2 absent / serve-flag off / embedder unresolved ⇒ falls back to v1, no raise, one non-PII log event | same suite | graceful degradation | that v2 ranks better |
| Fully-Automated | `ranking.py` contains no write to `icp_fit.py` or the v2 modules (grep gate) | same suite | read-only consumption | — |
| Known-Gap | v2 semantic ranking quality | — | — | `icp_fit_v2.py` is absent from `main`; its own plan forbids serving v2 in ranking. **Backlog stub required**; the v2 adapter's gate stays CONDITIONAL. It proves no AC. |

Failing stub (Fully-Automated rows):
```
test("should produce byte-identical order for identical input across 100 shuffles", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: ranking determinism")
})
test("should map an ICP onto a site_profile that estimate_icp_fit scores non-None", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: icp_to_site_profile adapter")
})
test("should fall back to v1 with one non-PII log when v2 is unavailable", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: v2 unavailability degradation")
})
test("should never write to icp_fit.py or the icp_fit_v2 modules", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: read-only scorer consumption")
})
```

### Area: `apps/api/services/outbound/list_builder.py`

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Exhaustive sweep: no country × TLD × verification combination admits DE/VN | `.venv/bin/python -m pytest tests/unit/test_list_builder_jurisdiction.py -m unit -q` | AC-11 hard block | that provider country data is *correct* |
| Fully-Automated | Missing country ⇒ excluded with `jurisdiction_unknown` (fail-closed) | same suite | fail-closed posture | — |
| Fully-Automated | `.de`/`.vn` email TLD refuses even with `country_code="US"` | same suite | the second independent refuse (decision 8) | — |
| Fully-Automated | `build_list` exposes no override/flag/role parameter (reflection test) | same suite | AC-11 "no override exists" is structural | — |
| Fully-Automated | Suppressed-hash and existing-prospect rows excluded as `suppressed` / `duplicate` | same suite | dedupe | — |

Failing stub:
```
test("should admit no DE or VN row across the full country x TLD x verification sweep", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: exhaustive jurisdiction sweep")
})
test("should exclude a candidate with unknown country as jurisdiction_unknown", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: fail-closed unknown country")
})
test("should refuse a .de or .vn email TLD even when country_code is US", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: TLD second refuse")
})
test("should expose no override, flag or role parameter on build_list", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: no-override reflection test")
})
test("should exclude suppressed and duplicate candidates with the correct reason", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: suppression + dedupe exclusion")
})
```

### Area: `apps/api/routers/outbound_search.py` + `schemas/outbound_search.py`

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | A workspace with **zero sites** completes infer → preview → search → detail | `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/integration/test_outbound_search.py -m integration -q` | AC-1 backend leg | the browser leg of AC-1 |
| Fully-Automated | Foreign workspace id ⇒ 404 on every Phase 3 route (sweep over all routes) | same command | AC-3 | — |
| Fully-Automated | Master flag OFF ⇒ every Phase 3 route 404s; flag ON + mock ⇒ full journey, zero network | same command | AC-19 both halves (**flag-ON evidence, not flag-OFF-only**) | live-provider behavior |
| Fully-Automated | Paging returns disjoint pages and a correct `has_more` | same command | paging contract | provider-side paging fidelity |
| Fully-Automated | Credit preview issues no paid call; `would_exceed` ⇒ execute refuses without spending | same command | credit-preview safety | real provider pricing |
| Fully-Automated | Non-US `locations` value ⇒ 422 at the schema layer | same command | AC-11 first fence | — |
| Fully-Automated | A viewer may search; a viewer may not save/approve a filter | same command | AC-3 role matrix | — |

Failing stub:
```
test("should complete infer -> preview -> search -> detail for a workspace with zero sites", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: zero-site outbound journey")
})
test("should return 404 for a foreign workspace id on every outbound search route", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: tenancy 404 sweep")
})
test("should 404 every route with the flag off and complete the journey with the flag on in mock", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: flag-off/flag-on parity")
})
test("should return disjoint pages with a correct has_more", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: search paging")
})
test("should make no paid call during preview and refuse execute when would_exceed", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: credit preview safety")
})
test("should reject a non-US locations value with 422", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: schema-layer US-only fence")
})
test("should let a viewer search but not save a filter", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: viewer role matrix")
})
```

### Area: `apps/web/src/app/dashboard/outbound/**` + `api.ts` / `api-types.ts`

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Lint + type-check clean; appended types are exported | `cd apps/web && npm run lint` | append-only edits compile | rendering |
| Hybrid | `/dashboard/outbound` renders with **no** site selector present | `cd apps/web && npm run test:e2e -- outbound-search.spec.ts` — precondition: API on :8000 and web on :3000 (Playwright `webServer` starts both), demo user present for `auth.setup.ts` | AC-1 browser leg | behavior with real provider data |
| Hybrid | Credit preview visible before results; excluded row shows a non-empty reason | same command; **additional precondition: seeded candidate data** | AC-4 / AC-11 visible-reason legs | — |
| Agent-Probe | The candidate card genuinely reads provenance-first, and "Unverified — not sendable" is unmissable | operator: flag ON + mock, open `/dashboard/outbound/candidates`, screenshot, judge hierarchy and contrast | UX intent of AC-4 | nothing mechanical |
| Known-Gap | Seeding arbitrary DB state for e2e (a held/excluded candidate) | — | — | Repo-wide: there is no fixture-seeding harness for Playwright (same root gap as `E2E_PRIVACY_HOLD_VISITOR` and connectors "auth harness gap G2"). **Backlog stub required**; the affected legs stay CONDITIONAL and are covered mechanically by the integration lane instead. |

Failing stub (Fully-Automated row only — Hybrid/Agent-Probe/Known-Gap receive no stub):
```
test("should lint and type-check clean with the appended outbound types exported", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: web lint + type export")
})
```

### Gap Resolution Options

| Gap | Resolution options |
|---|---|
| v2 semantic ranking unproven (`icp_fit_v2.py` absent from `main`) | A) Write the test once icp-fit-semantic ships — ~1h, `tests/unit/test_outbound_ranking.py`. B) — no infra fixes this; the module does not exist. **C) Accept as Known-Gap — chosen. Rationale: the module is not on the branch, its own plan forbids ranking consumption in its scope, and the v1 floor fully satisfies AC-4's ordering requirement. The v2 adapter is dormant code with a degradation test.** D) Backlog stub `outbound-ranking-v2-adapter_NOTE_{date}.md` in `process/features/outbound-prospecting/backlog/` — **also required**, per the vacuous-green ban. |
| Playwright cannot seed candidate data | A) Write a seed endpoint/fixture — ~4h and it adds a test-only surface to a flag-gated API; out of Phase 3 scope. B) Build the shared Clerk/JWT + DB seeding harness — repo-wide project, not this phase. **C) Accept as Known-Gap for the data-dependent legs only — chosen; leg (a) (no site selector) needs no seed and stays Fully runnable, and every data-dependent assertion is proven mechanically in the integration lane.** D) Backlog stub — **required**, and shared rather than per-phase since `visitors.spec.ts` and `connectors-ads-push-warning.spec.ts` have the same gap. **Created at the 05-09-26 arbitration as `process/features/outbound-prospecting/backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md`** — Phases 1, 4a, 4b, 5 and 6 all point at this one stub. |
| Registry paging + count-only parameter names unconfirmed | A) Confirm at Phase 3 RESEARCH against shipped Phase 2 code — **chosen**, zero cost. B) — C) — D) If Phase 2 exposes no count-only call, drop G1 and write `outbound-tam-preview_NOTE_{date}.md`. |
| ICP persistence has no owned column | **A) SUPPLEMENT REQUEST to Phase 1 — GRANTED 05-09-26; `workspaces.icp_definition JSONB NULL` is in Phase 1's migration claim + Step A1b, time-sensitive before Phase 1 EXECUTE. This is now the expected path.** B) — C) — D) Fallback B (contingency only, if Phase 1 ships without the column): request-scoped ICP + backlog stub `outbound-saved-icp-surface_NOTE_{date}.md`. |

### Missing Test Areas

| Area | Why untestable in this phase | Resolution chosen |
|---|---|---|
| Live provider search fidelity (Hunter/PDL/Apollo response shapes) | Needs live billed provider calls; Phase 2 owns the provider layer and its fixtures | Deferred to Phase 2's gates; Phase 3 tests against Phase 2's mock provider |
| Real-model ICP inference quality | No automated test hits Gemini with a real key by deliberate repo policy (quota) | Agent-Probe, recorded as operator judgment in the phase report |
| End-to-end credit accounting against real billing | Phase 5 owns the SKU and real prices (G-6) | Deferred to Phase 5 |

---

## Phase Completion Rules

- Code-complete with gates unrun = 🔨 CODE DONE. Never VERIFIED.
- **Flag-ON evidence is mandatory.** Flag-OFF-only evidence is vacuous — this repo has been burned
  twice (ip-org G8/G10; the icp_fit bulk-write silent no-op).
- A Known-Gap never marks an AC proven, and a phase carrying one keeps that gate CONDITIONAL with a
  backlog stub on disk.
- The e2e seed gap is repo-wide; if it blocks a *data-dependent* leg, record the named known-gap and
  its stub. If it blocks leg F2(a) (no site selector), that is **not** a known-gap — leg (a) needs no
  seed, and its failure means AC-1 is genuinely unproven.
- ✅ VERIFIED only after explicit user confirmation.

---

## Acceptance Criteria (phase-level)

- A workspace with zero sites renders the outbound search screens end to end, with no site selector
  in the DOM.
- Every candidate row shows provider + retrieval date; unverified addresses are labelled unsendable
  and are non-selectable.
- A DE or VN candidate never appears in a buildable list under any filter, role, or flag
  combination — proven by an exhaustive sweep, not a sample.
- With icp-fit v2 absent or its serve flag off, ranking still returns a stable deterministic order.
- Flag off ⇒ the outbound routes 404 and the dashboard section is absent.

---

## Exit Gate

```bash
# 1. unit lane (whole lane, not just new files — regression must be visible)
.venv/bin/python -m pytest tests/unit -m unit -q

# 2. integration lane, DSN pinned to localhost (bare alembic/DB scripts hit Supabase PROD)
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test \
  .venv/bin/python -m pytest tests/ -m integration -q

# 3. web
cd apps/web && npm run lint && npm run test:e2e -- outbound-search.spec.ts

# 4. plan artifact validators
node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs \
  process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-03-icp-search-ui_PLAN_05-09-26.md
node .claude/skills/vc-generate-phase-program/scripts/validate-phase-stub.mjs \
  process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-03-icp-search-ui_PLAN_05-09-26.md
```

Expected: 0 failed in 1–3 (e2e leg F2(a) **run**, not skipped); 0 FAIL lines in 4. All checklist
items checked; phase report written; every Known-Gap has a backlog stub on disk.

---

## Blockers That Would Justify BLOCKED Status

- Phase 2's registry exposes no paging primitive at all ⇒ the search cannot be paged (→ ship
  single-page with a hard cap, record a known-gap; still not a hard block).
- Conflict 1 unresolved **and** Fallback B rejected ⇒ no way to carry an ICP (→ genuinely BLOCKED;
  surface to the orchestrator).
- icp-fit v2 lands mid-phase with a different interface (→ the adapter absorbs it; re-derive at
  RESEARCH; not a block).
- Clerk/JWT e2e harness cannot authenticate at all (→ known-gap + backlog stub, not a hard block —
  every AC has a mechanical backend proof).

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

Score 4/7 (S1 yes — `apps/api` + `apps/web`; S4 yes — phase program; S7 yes — 14 files; S3 no; S2/S6
no — no schema/auth/billing surface). **Recommended: parallel subagents — 2 legs**: (1) backend
search / ranking / list-builder / icp-inference (`vc-execute-agent`, **opus**), (2) web surface + e2e
(`vc-ui-ux-designer`, **fable**, applying `vc-frontend-design`). The legs share only `api-types.ts` /
`api.ts`, which leg 2 owns exclusively; no mid-run coordination is needed, so fire-and-forget
subagents are correct. PVL: 2 `vc-validate-agent` legs (**fable**) — one adversarial on
jurisdiction exclusion ("find any input that admits a DE/VN row"), one on the AC-1 "no site id
anywhere" sweep. Rejected: sequential (backend and UI are cleanly separable, ~50% slower for no
benefit); agent team (no inter-agent channel is required — the file split is static).

---

## Touchpoints

**Written:** `apps/api/routers/outbound_search.py`, `apps/api/schemas/outbound_search.py`,
`apps/api/services/outbound/{ranking,list_builder,icp_inference}.py`,
`apps/web/src/app/dashboard/outbound/{layout,page}.tsx` + `candidates/page.tsx`,
`apps/web/e2e/outbound-search.spec.ts`, `tests/integration/test_outbound_search.py`,
`tests/unit/{test_outbound_ranking,test_list_builder_jurisdiction,test_icp_inference}.py`.

**Appended (never rewritten):** `apps/api/main.py` (one mount), `apps/api/config.py` (≤3 settings
inside Phase 2's block), `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts`, and — pending
arbitration — `apps/web/src/app/dashboard/layout.tsx` (one nav group).

**Read for context, never modified:** `apps/api/services/site_content.py` (`fetch_site_content`,
`SiteContent`), `apps/api/services/site_analysis.py` (structural precedent),
`apps/api/services/gemini_client.py` (`gemini_generate_json`), `apps/api/agents/prompt_safety.py`
(`clean_text`, `wrap_untrusted`), `apps/api/services/icp_fit.py` (`estimate_icp_fit`, schema-v1
`site_profile` shape), `apps/api/services/suppression.py`, `apps/api/dependencies.py`
(`get_current_user`, `verify_site_access` as the shape precedent), `apps/api/routers/segments.py`,
`apps/web/src/app/dashboard/segments/page.tsx`, `apps/web/src/components/site-selector.tsx`
(to prove it is *absent* from outbound), `apps/web/src/middleware.ts`.

---

## Public Contracts

**New HTTP surface** (all flag-gated; 404 — never 403 — on a foreign workspace id; all under the
`/api/v1/outbound/...` prefix):

| Method + path | Min role | Request | Response |
|---|---|---|---|
| `POST /api/v1/outbound/icp/infer` | member | `{url: str}` | `{segments: IcpSegment[], v: 1}` — 3–5 segments, or `{segments: []}` with a message on fetch failure |
| `POST /api/v1/outbound/search/{workspace_id}/preview` | viewer | `{filter: IcpFilter}` | `{estimated_credits, remaining, would_exceed, total_matching?}` — **no paid call** |
| `POST /api/v1/outbound/search/{workspace_id}` | member | `{filter, page, page_size}` | `{candidates: OutboundCandidate[], page, page_size, has_more, credit_preview}` |
| `GET /api/v1/outbound/search/{workspace_id}/candidates/{candidate_id}` | viewer | — | `OutboundCandidate` with full provenance |

**New exported TS types** (appended to `api-types.ts`): `IcpSegment`, `IcpFilter`,
`OutboundProvenance`, `OutboundCandidate`, `OutboundSearchResponse`, `OutboundCreditPreview`.
**New `ApiClient` methods** (appended to `api.ts`): `inferIcp`, `previewOutboundSearch`,
`runOutboundSearch`, `getOutboundCandidate`.

**New internal:** `icp_inference.infer_icp_from_url / sanitize_icp`,
`ranking.icp_to_site_profile / rank_candidates / resolve_scorer`, `list_builder.build_list` +
the closed exclusion-reason enum (Phase 4a and Phase 6 both consume this enum — it is a contract,
not an implementation detail).

**New dashboard routes:** `/dashboard/outbound`, `/dashboard/outbound/candidates`.

**Unchanged (asserted by tests):** `is_emailable_identity`, `estimate_icp_fit` and every icp-fit
module, `site_content.py`, `site_analysis.py`, `content_reader.py`, every inbound dashboard page,
every `campaigns/` surface, `middleware.ts`, and all inbound counters and budgets.

---

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/integration/test_outbound_search.py -m integration -q` — zero-site workspace completes infer → preview → search → detail | Fully-Automated | AC-1 (backend leg) |
| `cd apps/web && npm run test:e2e -- outbound-search.spec.ts` — `/dashboard/outbound` renders with no `[data-testid="site-selector"]` in the DOM (leg F2(a), never skip-guarded) | Hybrid (needs :8000 + :3000 + demo user) | AC-1 (browser leg) |
| Same integration command — foreign-workspace 404 sweep over all four routes; viewer may search, not save | Fully-Automated | AC-3 |
| Same integration command — every candidate row carries provider + retrieval date; a pattern-inferred address is never labelled verified | Fully-Automated | AC-4 |
| `.venv/bin/python -m pytest tests/unit/test_outbound_ranking.py -m unit -q` — determinism over 100 shuffles + v1 fallback when v2 is absent | Fully-Automated | AC-4 (stable ranked list) |
| `.venv/bin/python -m pytest tests/unit/test_list_builder_jurisdiction.py -m unit -q` — exhaustive country × TLD × verification sweep admits no DE/VN row; `build_list` exposes no override parameter | Fully-Automated | AC-11 (list-build leg) |
| Same e2e command — an excluded row renders a non-empty `[data-testid="outbound-exclusion-reason"]`; EU/EEA renders as a disabled "Not available" row, not a toggle | Hybrid (needs seeded candidates) | AC-11 (visible-reason leg) |
| Same integration command — flag OFF ⇒ all routes 404; flag ON + `MOCK_EXTERNAL_APIS=true` ⇒ full journey with zero outbound network calls | Fully-Automated | AC-19 |
| Operator: real `GEMINI_API_KEY`, infer an ICP for 3 real B2B sites and judge segment plausibility | Agent-Probe | AC-4 (inference quality — judgment only, proves no mechanical criterion) |
| `node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs <this plan>` + `validate-phase-stub.mjs <this plan>` | Fully-Automated | program artifact integrity (not a SPEC AC) |

---

## Test Infra Improvement Notes

1. **Playwright has no DB-seeding harness.** `auth.setup.ts` gives a working authed session (legacy
   JWT, Clerk blanked), so "Clerk auth harness" is a partial misnomer — the real gap is **fixture
   seeding**. Three specs now degrade the same way (`visitors.spec.ts` via `E2E_PRIVACY_HOLD_VISITOR`,
   `connectors-ads-push-warning.spec.ts` via its "auth harness gap G2" probe, and now
   `outbound-search.spec.ts`). A shared seed fixture would convert roughly a dozen Hybrid legs across
   the repo into Fully-Automated ones. Recommend one shared backlog note rather than a fourth
   per-feature one.
2. **`research-b-explee-competitors_REF` §8 row 1 names the wrong module** for URL crawling
   (`ENABLE_CONTENT_READER` / `content_reader.py` instead of `site_content.py`). Worth correcting in
   the reference file at UPDATE PROCESS so no later phase repeats the mistake.
3. Consider a reusable "no site selector present" assertion helper for `apps/web/e2e/` — Phases 3,
   4a, 4b, 5 and 6 will each need the same AC-1 check.

---

## Resume and Execution Handoff

1. **Selected plan file path:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-03-icp-search-ui_PLAN_05-09-26.md`
2. **Last completed phase or step:** not started (Phase Loop Progress step 1 RESEARCH is next)
3. **Validate-contract status:** pending — no contract written; EXECUTE is blocked until PVL writes one
4. **Supporting context files loaded:** `process/context/all-context.md`,
   `process/context/tests/all-tests.md` (+ chain: `apps/web/playwright.config.ts`,
   `apps/web/e2e/auth.setup.ts`, `tests/conftest.py`, `pyproject.toml`), the program SPEC, the
   INNOVATE decisions, the umbrella plan, `phase-blast-radius-registry.md`, and the Phase 1 / 2 / 4a
   phase plans for their contracts
5. **Next step for a fresh agent:** spawn `vc-research-agent` for Phase 3 RESEARCH (loop step 1).
   Its first three questions are: (a) has Phase 1 shipped an ICP column on `workspaces` (Conflict 1)?
   (b) what are Phase 2's exact registry paging + count-only parameter names? (c) has
   `apps/api/services/icp_fit_v2.py` landed on the working branch?

---

## Validate Contract

vc-validate-agent writes this section
