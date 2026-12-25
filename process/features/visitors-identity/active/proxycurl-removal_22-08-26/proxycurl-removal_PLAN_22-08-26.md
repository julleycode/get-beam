---
name: plan:proxycurl-removal
description: "PLAN (SIMPLE) — remove the dead Proxycurl provider from waterfall, BYOK surface, UI, privacy copy, env templates, tests and docs; zero schema change"
date: 22-08-26
feature: visitors-identity
type: plan
---

# PLAN — Proxycurl Provider Removal

**TL;DR:** Nine ordered, independently verifiable edit steps removing every live Proxycurl reference across ~15 files. No schema change, no migration. Test work: one NEW `tests/integration/test_api_keys.py` (rejected-provider + living-provider + BYOK-gate + stale-orphan-row cases, `needs-container` — written now, run in EVL), one re-seeded integration fixture (`"apollo"`), two deleted dead unit tests. Historical pricing and completeness scoring are deliberately KEPT.

**Date**: 22-08-26
**Status**: CODE DONE 24-12-26 — Steps 1-5 and 7-9 implemented, unit and integration gates green. Open: Step 6 (the operator removes `PROXYCURL_API_KEY` from the two env templates) and the AC-6 browser walkthrough of the add-key form.
**Differs from the plan**: the add-key form also picks the first provider without a stored key when it opens (a fixed `openrouter` default would have overwritten a stored OpenRouter key), and a leftover Proxycurl key no longer counts towards disabling the Add button. `job-change-detection_SPEC` was amended at its archived path under `completed/`.
**Complexity**: SIMPLE (single phase, ~20 files, zero DDL, no new public contract)
**Feature**: visitors-identity

- **Upstream SPEC:** `process/features/visitors-identity/active/proxycurl-removal_22-08-26/proxycurl-removal_SPEC_22-08-26.md` (locked)
- **INNOVATE skipped:** mechanical removal, all decisions user-locked in SPEC §Locked Decisions. No Decision Summary exists by design.

---

## Overview

Proxycurl (Nubela) shut down permanently on 2025-07-04. Beam still calls it, still offers it as a BYOK provider, and still names it in the published privacy policy. This plan deletes the live code paths while preserving three things on purpose: the historical price entry, the completeness denominator, and every `enrichment_profiles.linkedin_*` column and its 7 read sites.

## Goals

1. Enrichment waterfall never attempts Proxycurl at either the system-key or BYOK tier.
2. BYOK surface (schema allow-list, probe, UI dropdown+default, full-BYOK gate) contains no Proxycurl.
3. `privacy.html` no longer names Proxycurl as a data recipient.
4. Unit and integration test baselines hold, minus exactly the 2 deleted unit tests.
5. Docs/context stop describing Proxycurl as live; one factual error corrected.

## Scope

In scope: the file:line census in SPEC §Background A–H.
Out of scope: everything in SPEC §Out Of Scope (column drops, replacement provider, `plan/`, journals, `repomix-output.xml`, marketing copy beyond `privacy.html`, any DDL, `_profile_completeness`).

---

## Hard Guardrails (violating any = STOP)

| # | Guardrail | Enforcement check |
|---|---|---|
| G1 | Zero schema change — no migration file created, no column touched | `git status apps/api/migrations/` shows no new file |
| G2 | `ENRICHMENT_FIELDS` keeps `linkedin_headline` + `linkedin_summary` (locked Decision 2); `_profile_completeness` untouched | `grep -c 'linkedin_headline\|linkedin_summary' apps/api/services/enricher.py` — both names must still appear in the ENRICHMENT_FIELDS list; `git diff` shows no change inside `_profile_completeness` |
| G3 | `api_pricing.py` KEEPS `"proxycurl": 0.01` (locked Decision 3) | `grep -c '"proxycurl": 0.01' apps/api/services/api_pricing.py` == 1 |
| G4 | The three `enrichment_profiles.linkedin_*` columns and their 7 read sites are untouched | `git diff --stat apps/api/models/` empty for enrichment_profile |
| G5 | Remaining waterfall (PDL → Apollo → email-domain → Twitter → deep research) byte-identical | unit lane green; no diff outside the removed proxycurl blocks |
| G6 | `test_costs.py:77` proxycurl seed row is RE-SEEDED to provider `"apollo"` (never deleted, never renamed to a colliding provider) | `:94-95` still assert 8 in-window / 7 success; `:107-111` still assert `by_provider["pdl"]` calls==3 / cost==0.02 / success_rate==2/3 and `by_provider[0]=="osint-industries"`; `:123` still asserts `by_cat["enrichment"]["cost_usd"]==0.01`; `:144` still asserts 90-day `total_usd==1.13` |
| G7 | No stored-key cleanup, no `user_api_keys` row deletion | no DELETE/UPDATE against `user_api_keys` anywhere in the diff |

Mock-parity note: `_enrich_proxycurl` (`enricher.py:644-673`) never had a `mock_external_apis` branch. Removal closes that parity gap; no mock-mode edits are needed anywhere.

---

## Touchpoints

| # | File | Lines | Change |
|---|---|---|---|
| 1 | `apps/api/services/enricher.py` | 1-19, 111, 122-130, 213, 289-297, 351, 366-373, 439-443, 644-673 | Delete `_apply_proxycurl`, `_get_system_proxycurl_key`, `_enrich_proxycurl`, tier-1 call, tier-2 BYOK call; update docstrings + cache comment. **ENRICHMENT_FIELDS + `_profile_completeness` NOT touched (G2).** |
| 2 | `apps/api/config.py` | 146 | Remove `proxycurl_api_key` setting |
| 3 | `apps/api/schemas/api_keys.py` | 16, 31 | Remove `"proxycurl"` from `ALLOWED_PROVIDERS`; update field description |
| 4 | `apps/api/routers/api_keys.py` | 1, 130-135, 137 | Remove proxycurl `_test_key` probe branch (`:130-135`, `:135` is `return resp.status_code == 200`) AND promote the `elif provider == "twitter":` at `:137` to `if` — it becomes the new leading branch of the chain; update module docstring |
| 5 | `apps/api/models/api_key.py` | 19 | Comment mentions proxycurl — update |
| 6 | `apps/api/services/usage_limits.py` | 28 | Remove `"proxycurl"` from `BYOK_REQUIRED_PROVIDERS` (locked Decision 1). Reader census (corrected): `is_full_byok` callers are `dashboard.py:92` + `usage_limits.py:135,148,198`; direct `BYOK_REQUIRED_PROVIDERS` set reads are `usage_limits.py:48,52,156`. `:156` is `missing_byok_providers()` (a direct set read, NOT an `is_full_byok` caller) and has **zero callers repo-wide — dead code**. All three direct reads are shrink-safe; all unchanged. |
| 7 | `apps/api/services/api_pricing.py` | 24 | **Comment-only**: keep `"proxycurl": 0.01`, append `# historical — provider dead 2025-07-04` |
| 8 | `apps/web/src/components/api-keys-card.tsx` | 25-31, 50 | Remove PROVIDERS entry AND change `useState("proxycurl")` default to a living provider — same edit (G/constraint 8). The range starts at `:25` (the object literal's opening `  {`) and ends at `:31` (its closing `  },`) — deleting only `:26-31` orphans the opening brace and produces a TS parse error. |
| 9 | `apps/web/public/beam/privacy.html` | 138, 148 | Remove proxycurl as named data recipient |
| 10 | `.env.example` | 53 | Remove `PROXYCURL_API_KEY` line |
| 11 | `infra/.env.example` | 26 | Remove `PROXYCURL_API_KEY` line |
| 12 | `tests/unit/test_identity_enrich_correctness.py` | 41-56 | Delete 2 proxycurl tests; twitter sibling at :58 survives |
| 13 | `tests/integration/test_costs.py` | 77 | RE-SEED the row to provider `"apollo"` (do NOT delete). Invariant: category stays `"enrichment"`, cost stays `0.01`, success stays `True`, name must not collide with `pdl`/`rb2b`/`osint-industries`/`form_capture`/`svid_reconcile`. Four assertion sites depend on it: `:94-95`, `:107-111`, `:123`, `:144` |
| 14 | Docs + source comments | `apps/api/services/social_resolver.py:191,220`; `apps/api/tasks/resolution_tasks.py:136`; `apps/api/config.py:1003` (all four are **comments/docstrings only — zero live code paths**, verified); `PRODUCT_ROADMAP.md:76,394,426,930`; `docs/project-roadmap.md:45,88`; `docs/project-overview-pdr.md:70`; `docs/ai-behind-solution-old-vs-new.md:52,247`; `docs/agent-detection-architecture.md:93,164` | Re-phrase as historical / remove live-capability claims |
| 15 | `process/features/visitors-identity/active/job-change-detection_07-08-26/job-change-detection_SPEC_07-08-26.md` | 122, 315, 433 | `:433` — one-line factual amendment: proxycurl returned headline/summary/follower_count only, never job_title/company_name. `:122` and `:315` describe Proxycurl as a live provider tier → re-phrase as historical (inside AC-10's sweep) |
| 16 | `process/context/all-context.md` | 421, 801 | Remove proxycurl from live provider lists |
| 17 | `process/features/visitors-identity/_GUIDE.md` | 12 | Same |

## Public Contracts

| Contract | Change | Compat |
|---|---|---|
| `POST /api/v1/api-keys` provider field | `"proxycurl"` no longer accepted | Breaking only for a dead provider; living providers unchanged |
| `GET /api/v1/api-keys` listing | Pre-existing proxycurl rows may still be returned by the generic lister | Harmless — free `String(50)` column, no validation on read |
| `/costs` pricing map | Unchanged (`proxycurl` entry retained) | Fully backward compatible |
| Full-BYOK unlimited gate | Required-provider set shrinks by one | Strictly easier to satisfy — no user loses access |
| Enrichment output schema | Unchanged; `linkedin_*` fields simply stop being newly populated | Existing rows unaffected |

## Blast Radius

- **Files:** ~20 (**9 backend Python** — 6 code edits + 3 comment-only re-phrasings in `social_resolver.py` / `resolution_tasks.py` / `config.py`; note `config.py` takes both a code edit at `:146` and a comment edit at `:1003`; 2 web, 2 env templates, 3 test files incl. the new `tests/integration/test_api_keys.py`, 5+ docs/context)
- **Packages/surfaces:** `apps/api` (services, routers, schemas, models, config, tasks), `apps/web` (one component + one static HTML), `tests/` (unit + integration), docs/process
- **Risk class:** LOW-MEDIUM. Touches an API contract (allow-list) and a quota gate (`BYOK_REQUIRED_PROVIDERS`) → both are in the SPEC-locked, tested set. No auth, no billing math, no schema, no migration.
- **Rollback:** single revert commit; nothing persisted, nothing deployed-stateful.

---

## Implementation Checklist

Steps are ordered so behavior-bearing edits are isolated and independently verifiable. Run the named gate at the end of each step before starting the next.

### Step 1 — Enrichment waterfall removal
1. Delete `_apply_proxycurl` (`enricher.py:122-130`).
2. Delete the tier-1 Proxycurl call block (`enricher.py:289-297`).
3. Delete the tier-2 BYOK Proxycurl call block (`enricher.py:366-373`, the `"proxycurl" in keys` branch). **The range ends at `:373` (`updated = True`) — deleting only `:366-372` orphans `:373` at 16-space indent after `updated = False` → IndentationError.** The following `if "twitter" in keys` at `:375` is a separate leading `if`, not an `elif` — no chain promotion is needed here.
4. Delete `_get_system_proxycurl_key` (`enricher.py:439-443`). **The range starts at `:439` (`@staticmethod`) — deleting only `:440-443` leaves an orphan decorator that stacks onto `_get_system_twitter_key` (which has its own at `:445`) → double-decoration.**
5. Delete `_enrich_proxycurl` (`enricher.py:644-673`).
6. Update waterfall docstrings (`:1-19`, `:213`, `:351`) and the cache comment (`:111`) to describe the 5-step waterfall.
7. Remove `proxycurl_api_key` from `apps/api/config.py:146`.
8. **Do NOT touch `ENRICHMENT_FIELDS` or `_profile_completeness` (G2).**
- Gate: `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` (2 proxycurl tests still present here will fail — expected; they are deleted in Step 7. Confirm no OTHER unit failure appears.) Plus G2 grep and `python -c "import apps.api.config"`-equivalent via the unit lane import.

### Step 2 — BYOK surface + full-BYOK gate
9. Remove `"proxycurl"` from `ALLOWED_PROVIDERS` (`schemas/api_keys.py:16`); update the field description at `:31`.
10. Remove the proxycurl branch from `_test_key` (`routers/api_keys.py:130-135` — `:135` is `return resp.status_code == 200`); update module docstring at `:1`.
10a. **In the SAME edit, promote `elif provider == "twitter":` at `:137` to `if provider == "twitter":`.** The deleted proxycurl branch is the LEADING `if` of the chain; removing it without this promotion is a SyntaxError.
11. Update the provider comment in `models/api_key.py:19`.
12. Remove `"proxycurl"` from `BYOK_REQUIRED_PROVIDERS` (`services/usage_limits.py:28`) — locked Decision 1. Leave all five callers untouched.
13. Grep for any existing test hardcoding the old required-provider set: `grep -rn 'BYOK_REQUIRED_PROVIDERS\|proxycurl' tests/` — verified today to return **no** api_keys/BYOK test, so expect nothing to update. Record the grep output either way.
13a. **CREATE `tests/integration/test_api_keys.py`** (no api_keys test file exists anywhere in `tests/` today — verified). Two cases: (i) `POST /api/v1/api-keys` with `provider="proxycurl"` is REJECTED by the router allow-list check at `routers/api_keys.py:45` — `ApiKeyCreate.provider` is a bare `str` with no validator, so this is imperative router logic raising `HTTPException(400)`, never schema validation and never 422. Assert exactly `assert resp.status_code == 400`; (ii) a living provider (`"openrouter"`) is ACCEPTED and stored — monkeypatch `_test_key` for this leg (do NOT accept a live outbound call). Proves AC-3.
13b. **ADD a BYOK-gate case** asserting `is_full_byok` semantics against the new 5-provider `BYOK_REQUIRED_PROVIDERS` set: a user holding exactly the 5 living required providers returns `True`; a user missing one returns `False`; a user holding the 5 **plus** a stale `proxycurl` row still returns `True`. Natural home: the same new `tests/integration/test_api_keys.py` (keeps the whole BYOK/api-key contract in one file; `tests/integration/test_usage_limits.py` has zero BYOK assertions today). Seeding is mandatory-by-method: every `UserApiKey` row MUST be created by **direct ORM insert with `is_valid=True`** (the `tests/integration/test_costs.py` `_log` pattern) and NEVER through `POST /api/v1/api-keys` — `save_api_key` calls `_test_key` at `routers/api_keys.py:52` (real outbound HTTP, no `mock_external_apis` branch), which yields `is_valid=False`, and `is_full_byok` filters those rows out at `usage_limits.py:47`, so the "True" case would falsely fail. Proves AC-4 (and doubles as AC-9's orphan-row evidence).
- Gate A (unit): `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` — proves only that `usage_limits.py` / `schemas/api_keys.py` still import and no existing unit test regressed. It does **not** prove AC-3 or AC-4.
- Gate B (`needs-container`, proves AC-3/AC-4/AC-9): `.venv/bin/python3.11 -m pytest tests/integration/test_api_keys.py -q` — precondition PG 5433 + Redis 6379 (check with the lsof command in §Verification Evidence). Docker is DOWN this session; **writing** these tests is in scope now, **proving** them lands in EVL once the container lane is up. If unrunnable, record as `needs-container` deferred — never PASS.

### Step 3 — api_pricing comment-only edit
14. In `services/api_pricing.py:24`, KEEP `"proxycurl": 0.01` and append the comment `# historical — provider dead 2025-07-04`.
- Gate: `grep -c '"proxycurl": 0.01' apps/api/services/api_pricing.py` == 1 (G3).

### Step 4 — Web UI
15. Remove the proxycurl entry from `PROVIDERS` in `api-keys-card.tsx:25-31` — `:25` is the object literal's opening `  {` and `:31` its closing `  },`; deleting only `:26-31` orphans the opening brace (TS parse error).
16. In the SAME edit, change `useState("proxycurl")` at `:50` to the literal `useState("openrouter")` — `"openrouter"` is `PROVIDERS[0]` (verified at `api-keys-card.tsx:18-19`).
- Gate A (mechanical, proves the default — this is the ONLY gate that does):
  `grep -c 'useState("proxycurl")' apps/web/src/components/api-keys-card.tsx` must return `0` AND
  `grep -c 'useState("openrouter")' apps/web/src/components/api-keys-card.tsx` must return `1`.
- Gate B (compile hygiene only): `cd apps/web && npm run lint` + `npx tsc --noEmit` — no unresolved-reference errors. **This gate proves nothing about the default**: `useState("proxycurl")` infers plain `string` and `PROVIDERS` is an untyped array literal, so no type error is produced by the stale default.
- Nice-to-have (not required): type `PROVIDERS` `as const` and the state as the derived id union so the compiler would enforce it.

### Step 5 — Privacy policy
17. Edit `apps/web/public/beam/privacy.html:138,148` to remove Proxycurl as a named live data recipient.
- Gate A (Fully-Automated): `grep -ic proxycurl apps/web/public/beam/privacy.html` returns `0`.
- Gate B (Agent-Probe, REQUIRED): after the edit, read back both sentences at `:138` and `:148` in full and confirm sentence integrity — no dangling comma, no empty parenthesis. Both sites are parenthesised lists today (`(people data labs, proxycurl)` at `:138`; `(people data labs, proxycurl, fullcontact)` at `:148`); a token-only delete leaves `(people data labs, )` in published legal copy. Record the read-back verdict explicitly.

### Step 6 — Env templates
18. Remove `PROXYCURL_API_KEY` from `.env.example:53` and `infra/.env.example:26`.
- Gate: `grep -ic proxycurl .env.example infra/.env.example` returns `0` for both.

### Step 7 — Tests
19. Delete the 2 proxycurl tests at `tests/unit/test_identity_enrich_correctness.py:41-56`. Leave the twitter test at `:58` untouched.
20. RE-SEED the proxycurl row at `tests/integration/test_costs.py:77` to provider **`"apollo"`** — exactly `_log(site_id, "apollo", "enrichment", True, 0.01, now)`. Do NOT delete the row (G6). Invariant: category MUST stay `"enrichment"`, cost MUST stay `0.01`, success MUST stay `True`, and the name MUST NOT collide with `pdl` / `rb2b` / `osint-industries` / `form_capture` / `svid_reconcile`. (Choosing `"pdl"` satisfies "a living provider" but breaks `:107-109`, which assert `by_provider["pdl"]` calls==3 / cost==0.02 / success_rate==2/3.) Four dependent assertion sites: `:94-95` (8 in-window / 7 success), `:107-111` (pdl rollup + `by_provider[0]=="osint-industries"` cost-desc ordering), `:123` (`by_cat["enrichment"]["cost_usd"]==0.01`), `:144` (90-day `total_usd==1.13`).
- Gate A (unit): `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` — expect baseline (~2049) minus exactly 2, zero failures.
- Gate B (integration, `needs-container`): detect listeners first with `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'`; if present run `.venv/bin/python3.11 -m pytest tests/ -m integration -q` — expect 537 passing plus the new `test_api_keys.py` cases, 0 failures, with all four `test_costs.py` assertion sites (`:94-95`, `:107-111`, `:123`, `:144`) intact.

### Step 8 — Docs + factual correction
21. Update the doc census in Touchpoint 14 so no file describes Proxycurl as a live capability (past-tense/historical phrasing is allowed).
22. In `process/features/visitors-identity/active/job-change-detection_07-08-26/job-change-detection_SPEC_07-08-26.md` (visitors-identity, NOT campaigns-outreach): apply the one-line amendment at `:433` (proxycurl returned only headline/summary/follower_count, never job_title/company_name), and re-phrase `:122` and `:315` — both describe Proxycurl as a live provider tier.
- Gate: `grep -rin proxycurl PRODUCT_ROADMAP.md docs/ apps/api/services/social_resolver.py apps/api/tasks/resolution_tasks.py apps/api/config.py process/features/visitors-identity/active/job-change-detection_07-08-26/` — every remaining hit must read as historical (Agent-Probe judgment).

### Step 9 — Process context
23. Update `process/context/all-context.md:421,801` and `process/features/visitors-identity/_GUIDE.md:12` to drop proxycurl from live-provider lists.
- Gate: `grep -rin proxycurl process/context/ process/features/visitors-identity/_GUIDE.md` — remaining hits historical only.

---

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| Unit lane full run `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` — baseline minus exactly 2 | Fully-Automated | AC-1, AC-2 |
| Waterfall-order assertions in updated `tests/unit/test_identity_enrich_correctness.py` (no proxycurl step; twitter sibling green) | Fully-Automated | AC-1 |
| NEW `tests/integration/test_api_keys.py` — rejected-provider (`"proxycurl"` → 400, router allow-list check at `routers/api_keys.py:45`) + living-provider (`"openrouter"`) accepted | Hybrid (`needs-container`) — test WRITTEN by Step 2 item 13a; RUN deferred to EVL (Docker down this session) | AC-3 |
| NEW BYOK-gate case in `tests/integration/test_api_keys.py` — `is_full_byok` True on the 5 living providers, False when one is missing, still True with a stale `proxycurl` row present | Hybrid (`needs-container`) — WRITTEN by Step 2 item 13b; RUN deferred to EVL | AC-4, AC-9 |
| `grep -c '"proxycurl": 0.01' apps/api/services/api_pricing.py` == 1 + `tests/integration/test_costs.py` green with re-seeded row and `:94-95` counts intact | Fully-Automated | AC-5, G3, G6 |
| `grep -c 'useState("proxycurl")' apps/web/src/components/api-keys-card.tsx` == 0 AND `grep -c 'useState("openrouter")' …` == 1 | Fully-Automated | AC-6 (automated half — default correctness) |
| `cd apps/web && npm run lint` + `npx tsc --noEmit` clean | Fully-Automated | AC-6 (compile hygiene only — proves nothing about the default; see R2) |
| Manual add-key form interaction (dropdown lists living providers only, default preselected, submit works) | Hybrid — blocked on the known Clerk Playwright auth-harness gap; carried as residual | AC-6 (interaction half) |
| `grep -ic proxycurl apps/web/public/beam/privacy.html` == 0 | Fully-Automated | AC-7 (token absence) |
| Agent-Probe read-back of the edited sentences at `privacy.html:138,148` — no dangling comma / empty parenthesis in published legal copy | Agent-Probe | AC-7 (sentence integrity) |
| `grep -ic proxycurl .env.example infra/.env.example` == 0 each; unit lane config import green | Fully-Automated | AC-8 |
| Seeded orphan `user_api_keys` proxycurl row behaves harmlessly — covered by the stale-row case in the NEW `tests/integration/test_api_keys.py` BYOK-gate test (Step 2 item 13b) | Hybrid (`needs-container`) — WRITTEN now, RUN in EVL | AC-9 |
| `grep -rin proxycurl` sweep over the doc census **incl. the 4 source comments** (`social_resolver.py:191,220`, `resolution_tasks.py:136`, `config.py:1003`) and `job-change-detection_SPEC_07-08-26.md:122,315,433` | Fully-Automated (grep) | AC-10 |
| Agent-Probe read of remaining doc hits: phrasing genuinely reads as historical | Agent-Probe | AC-10 (judgment residual) |
| Integration lane full run `.venv/bin/python3.11 -m pytest tests/ -m integration -q` — 537 passing, 0 failures | Fully-Automated (`needs-container`) | AC-11 |
| G2 grep: both `linkedin_headline` and `linkedin_summary` still present in ENRICHMENT_FIELDS; `_profile_completeness` diff empty | Fully-Automated | Locked Decision 2 |
| `git status apps/api/migrations/` shows no new file | Fully-Automated | Constraint 1 (zero DDL) |

**Container preconditions (`needs-container` gates):** Docker was DOWN during SPEC/PLAN this session. Before running any integration gate, detect listeners with:
```
lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'
```
If neither port is listening, bring them up with `docker compose -f infra/docker-compose.yml up -d postgres redis` (Docker CLI is at `/Applications/Docker.app/Contents/Resources/bin/docker`, off PATH). If Docker cannot start, mark AC-3/AC-5/AC-9/AC-11 as `needs-container` deferred and record in the EVL known-gaps — do NOT mark them PASS.

**Pixel / web e2e:** not in scope. AC-6's interaction leg carries the same Clerk Playwright auth-harness residual as privacy-hold-clear AC-1/2/3/6 (`backlog/privacy-hold-clear-e2e-auth-harness_NOTE_09-08-26.md`).

## Acceptance Criteria

Inherited verbatim from the locked SPEC (AC-1 … AC-11). Each is mapped to a gate in §Verification Evidence.

| AC | Testable outcome | Strategy |
|---|---|---|
| AC-1 | Waterfall attempts Proxycurl at neither tier — no HTTP call, no failed ResolutionLog row, no 10s timeout | Fully-Automated |
| AC-2 | Remaining providers byte-identical; unit lane = baseline minus exactly the 2 deleted tests | Fully-Automated |
| AC-3 | API rejects storing a proxycurl key; living-provider keys still store | Hybrid (`needs-container`) — new test written by this plan |
| AC-4 | Full-BYOK unlimited tier reachable without proxycurl at every reader (`is_full_byok` callers `dashboard.py:92` + `usage_limits.py:135,148,198`; direct set reads `usage_limits.py:48,52,156`) | Hybrid (`needs-container`) — new test written by this plan |
| AC-5 | Historical proxycurl cost rows still price correctly on /costs | Fully-Automated |
| AC-6 | Add-Key UI lists only living providers and defaults to one; form works | Hybrid (auth-harness residual) |
| AC-7 | `privacy.html` no longer names Proxycurl as a data recipient, and the surrounding sentences stay grammatical | Fully-Automated (grep) + Agent-Probe (sentence read-back) |
| AC-8 | Env templates and `config.py` cleaned; Settings still constructs | Fully-Automated |
| AC-9 | Pre-existing stored proxycurl key rows orphan harmlessly everywhere | Hybrid (`needs-container`) — stale-row case in the new test |
| AC-10 | Doc/context census updated; `job-change-detection_SPEC:433` factually corrected | Fully-Automated + Agent-Probe residual |
| AC-11 | Integration lane holds at 537 passing, 0 failures | Fully-Automated (`needs-container`) |

## Phase Completion Rules

Single-phase plan. The phase is complete only when ALL of the following hold:

1. All 9 checklist steps are applied and each step's own gate ran green at the time it was run.
2. Every Fully-Automated row in §Verification Evidence is green.
3. Every Hard Guardrail G1–G7 check passes.
4. `needs-container` gates (AC-3, AC-4, AC-5, AC-9, AC-11) either ran green against live PG+Redis, or are explicitly recorded as deferred known-gaps with the lsof evidence — never silently marked PASS.
5. The AC-6 Hybrid interaction leg, the AC-7 sentence-integrity read-back, and the AC-10 Agent-Probe residual are each recorded with an explicit outcome (green / deferred-with-reason).

Status vocabulary: `CODE DONE` when 1–3 hold but container gates were deferred; `✅ VERIFIED` only when 1–5 all hold with container gates actually run AND the result is user-confirmed (user confirmed working).

## Test Infra Improvement Notes

- The AC-6 Hybrid leg is unprovable until the Clerk Playwright auth harness lands — this is the fourth plan to carry that residual. Candidate for its own test-infra task.
- `test_costs.py:77`'s coupling between a named provider seed and four unrelated assertion sites (`:94-95`, `:107-111`, `:123`, `:144`) is fragile; a follow-up could decouple the fixture. Not in scope here.
- **No api_keys test file existed anywhere in `tests/` before this plan** (verified: `grep -rln 'api_keys|ALLOWED_PROVIDERS|UserApiKey' tests/` returned only `conftest.py`), and `tests/integration/test_usage_limits.py` had zero BYOK assertions. This plan creates `tests/integration/test_api_keys.py` to close AC-3/AC-4/AC-9. Its RUN is `needs-container` and deferred to EVL because Docker was down at PLAN time — writing is in scope, proving is not.
- `apps/web` has zero component tests (all vitest files live under `src/lib/`), which is why AC-6's default correctness is gated by grep rather than a component test.

---

## Dependencies, Risks, Rollback

| Item | Note |
|---|---|
| Dependencies | None. No other active plan touches `enricher.py`'s proxycurl blocks, `api_pricing.py`, or `api-keys-card.tsx`. |
| Risk R1 | Removing the tier-2 BYOK branch could disturb adjacent provider branches in the same `if/elif` chain → mitigated by Step 1's isolated gate before Step 2 begins. |
| Risk R2 | Forgetting the `useState("proxycurl")` default silently breaks the add-key form. **The typecheck does NOT catch this** — `useState("proxycurl")` infers plain `string` and `PROVIDERS` is an untyped array literal, so there is no compile-time link between them and removing the PROVIDERS entry produces zero type errors. Mitigation: (a) the literal replacement value is named in Step 4 item 16 — `useState("openrouter")`, `PROVIDERS[0]` verified at `api-keys-card.tsx:18-19`; (b) mechanical grep gate — `grep -c 'useState("proxycurl")' …` == 0 AND `grep -c 'useState("openrouter")' …` == 1. Optional hardening (not required): `PROVIDERS as const` + state typed as the derived id union. |
| Risk R3 | Deleting — or naively re-seeding to a colliding provider such as `"pdl"` — at `test_costs.py:77` breaks four unrelated assertion sites (`:94-95`, `:107-111`, `:123`, `:144`) → mitigated by naming `"apollo"` literally in Step 7 item 20 plus the extended G6 invariant. |
| Risk R5 | Deleting a leading `if` from an if/elif chain (`routers/api_keys.py:130-135` → `:137`) yields a SyntaxError → mitigated by explicit Step 2 item 10a promotion. The analogous enricher tier-2 block is NOT a chain (its neighbour at `:375` is a separate leading `if`) — verified. |
| Risk R4 | Over-eager grep-and-delete removing the historical `api_pricing` entry → G3 grep gate asserts it is still present. |
| Rollback | Single `git revert` of the removal commit. No migration, no deployed state, no data mutation. |

## Open Questions / Validate Notes

- **OQ-1 (owner: VALIDATE / operator, non-blocking):** how many stored Proxycurl BYOK keys exist in prod? Unresolved — local dev DB down, prod read blocked by the permission classifier. Operator command:
  `railway run -s retarget-agent -- bash -c 'psql "$DATABASE_URL" -tAc "SELECT provider, count(*) FROM user_api_keys GROUP BY provider;"'`
  If count ≥1, a follow-up decision is needed (leave rows silently orphaned vs surface a UI notice). Either answer changes nothing about the code removal — do NOT block EXECUTE on this.
- VALIDATE should confirm the exact "first living provider" chosen for the `api-keys-card.tsx` default matches the new `PROVIDERS[0]`.

## Resume and Execution Handoff

1. **Selected plan file:** `process/features/visitors-identity/active/proxycurl-removal_22-08-26/proxycurl-removal_PLAN_22-08-26.md`
2. **Last completed phase/step:** PLAN complete (INNOVATE skipped — mechanical removal, decisions locked in SPEC). No implementation started.
3. **Validate-contract status:** written (cycle 1, 22-08-26) — verdict `Gate: BLOCKED`, 7 FAILs + 5 CONCERNs. **PVL supplement applied (this revision) closing F1–F7 and C1/C2/C3/C5.** C4 (stale `schemas/api_keys.py:31` field description text) was out of the supplement scope fence and remains a pre-existing nit. Awaiting PVL re-run from V1.
4. **Supporting context loaded:** `proxycurl-removal_SPEC_22-08-26.md` (locked), `process/context/all-context.md`, `process/context/tests/all-tests.md`.
5. **Next step for a fresh agent:** re-run VALIDATE (PVL) from V1 on this supplemented plan. After a PASS/accepted-CONDITIONAL gate, EXECUTE Steps 1→9 in order, running each step's gate before advancing. Docker must be up before any integration gate — check with the lsof command in §Verification Evidence.

## Validate Contract

Status: CONDITIONAL
Date: 22-08-26
date: 2026-08-22
generated-by: outer-pvl
supersedes: 2026-08-22 (outer-pvl, pass 2 — Gate: BLOCKED, 1 FAIL / 3 CONCERN) — pass 3 has current evidence after supplement cycle 2

Parallel strategy: sequential
Rationale: 2/7 signals (S2 API-contract surface, S7 5+ files). Single mechanical plan, one blast-radius domain, no cross-agent coordination needed. Unchanged across all three passes.

**Net gate: CONDITIONAL — 0 FAILs, 2 CONCERNs, both resolvable as execute-agent instructions rather than plan edits.** Every supplement-2 edit landed and was re-verified against source, not trusted from the supplement summary. The pass-2 FAIL (F8) is closed. C6, C7 and C8 are closed. Two CONCERNs remain: C4 (carried, pre-existing stale field-description text) and C9 (new — line-number drift across multi-range deletions, un-fixable by re-numbering). Recommended for acceptance; see §Routing.

### Pass-2 fix verification (all 5 gaps + 5 authorized residuals re-verified against source)

| Pass-2 gap | Landed? | Re-verified against source (this pass) |
|---|---|---|
| F8 `api-keys-card.tsx` range `:26-31` → `:25-31` | ✅ | Read `api-keys-card.tsx:16-55`. `:25` is the object literal's opening `  {`; `:26` is `id: "proxycurl",`; `:31` is the closing `  },`; `:32` opens the twitter object. Deleting `:25-31` leaves `:24` (`},`) adjacent to `:32` (`{`) — syntactically valid. Both occurrences corrected (Touchpoint 8 → `25-31, 50`; Step 4 item 15), each carrying the orphan-brace warning prose. |
| C6 stale `:90-93` cites → `:94-95` (3 requested + 4 residual) | ✅ | Read `test_costs.py:70-100`. `:94` is `assert body["total_calls"] == 8`, `:95` is `assert body["success_calls"] == 7`. All 7 sites (G6 row, Step 7 item 20, R3, Touchpoint 13, Step 7 Gate B, §Verification Evidence, §Test Infra note) now read `:94-95` — 10 occurrences total. Repo-wide grep confirms **zero** `:90-93` residuals outside this contract's own historical record. |
| C7 item 13a pinned to 400 | ✅ | Read `routers/api_keys.py:40-60`. `:45` is `if body.provider not in ALLOWED_PROVIDERS:` → `:46-49` raises `HTTPException(status_code=400, ...)`, before any schema path. `schemas/api_keys.py:31` confirms `provider: str = Field(...)` with no validator. Item 13a now reads "router allow-list check at `routers/api_keys.py:45`", "never 422", `assert resp.status_code == 400`. The 422 hedge is gone from §Verification Evidence too. |
| C8 item 13b seeding → direct ORM insert `is_valid=True` | ✅ | Read `routers/api_keys.py:52` (`is_valid = await _test_key(...)`, executed before the upsert) and `usage_limits.py:47` (`UserApiKey.is_valid == True` filter). Item 13b now states seeding is "mandatory-by-method: … direct ORM insert with `is_valid=True` … and NEVER through `POST /api/v1/api-keys`", with the full causal chain spelled out. Correct. |
| 13a accepted-leg → monkeypatch `_test_key` | ✅ | Present in item 13a: "monkeypatch `_test_key` for this leg (do NOT accept a live outbound call)". Avoids the 10s live probe. One implementation detail left open — see E2. |

### Drift guard — 3 spot-checked previously-PASSed touchpoints (shared worktree)

| Touchpoint | Spot-check | Result |
|---|---|---|
| TP1 / Step 1 — `enricher.py`, all five deletion ranges re-read line-by-line | `:122-130` `_apply_proxycurl` (`:131-132` blank, `:133` next def); `:289-297` tier-1 (`:289` comment header, `:298` blank, `:299` next header); `:366-373` tier-2 (`:373` = `updated = True`, `:375` a separate leading `if`); `:439-443` (`:439` `@staticmethod`, `:445` twitter's own); `:644-673` `_enrich_proxycurl` (`:673` `return {}`, `:675` next def) | ✅ no drift — all five exact |
| TP6 / TP3 — `usage_limits.py:28` + `is_full_byok`; `schemas/api_keys.py:16` | `:28` is `"proxycurl",` inside the 6-entry set closing at `:31`; `is_full_byok` at `:42-52` with the `is_valid == True` filter at `:47` and `.in_(BYOK_REQUIRED_PROVIDERS)` at `:48`; `schemas/api_keys.py:16` is `"proxycurl",` under the `# Enrichment` header at `:15`, which still governs `hunter`/`apollo`/`ipinfo`/`people_data_labs` | ✅ no drift |
| TP7 / TP9 — `api_pricing.py:24` + `privacy.html:138,148` | `:24` is `"proxycurl": 0.01,       # LinkedIn profile`; privacy.html hits are exactly `:138` and `:148`, both parenthesised lists (`(people data labs, proxycurl)` / `(people data labs, proxycurl, fullcontact)`) — the AC-7 read-back probe remains justified | ✅ no drift |

**Census re-derivation (independent of pass 2).** A repo-wide case-insensitive `proxycurl` file grep over `apps/`, `tests/`, `docs/`, `process/context/`, `process/features/visitors-identity/`, `PRODUCT_ROADMAP.md`, `README.md` and both env templates returns 29 files. Subtracting this task folder's own 5 artefacts (PLAN, SPEC, 2 iteration reports, results.tsv) and the SPEC-out-of-scope `docs/journals/260730-1126-*` leaves **23 files, every one mapped to a touchpoint** (pass 2's "22" used a narrower grep scope that excluded the two env templates). **Zero missed files** — now confirmed by two independent derivations.

### Dimension findings

- Infra fit: PASS — re-confirmed this session: `.venv/bin/python3.11` exists (the `.venv/bin/pytest` shebang is known-broken and correctly avoided); `"lint": "next lint"` exists at `apps/web/package.json:9`; the lsof detection command and the off-PATH Docker path are correct. Container listeners re-measured: none.
- Test coverage: CONCERN — unchanged in substance from pass 2, now with both premises corrected. Coverage is non-vacuous: items 13a/13b create the only api_keys test file in the repo, covering AC-3, AC-4 and AC-9. Residual: those three gates plus AC-5 and AC-11 are `needs-container` and cannot run this session — named residuals, never silent passes.
- Breaking changes: PASS — the required-provider set shrinks 6 → 5; all three direct set reads are shrink-safe; `missing_byok_providers()` verified dead code. No downstream contract change.
- Security surface: PASS — strictly restrictive (an allow-list can only narrow accepted input). `models/api_key.py:19` confirms `provider` is a free `String(50)` with no enum/CHECK, so pre-existing rows orphan harmlessly. G7 sound. No auth, billing math, schema, migration, or secret handling.
- Section Step 1 (Enricher): PASS — five ranges re-read line-by-line this pass (see drift guard). Subject to E1.
- Section Step 2 (BYOK surface): PASS (was CONCERN) — C7 and C8 both closed against source. The `elif`→`if` promotion at `:137` re-verified necessary and correctly instructed.
- Section Step 3 (api_pricing): PASS — G3 grep returns 1 today.
- Section Step 4 (Web UI): PASS (was FAIL) — F8 closed; range `:25-31` verified exact at both occurrences. Subject to C9/E1 (item 15's deletion shifts item 16's `:50` to `:43`).
- Section Step 5 (Privacy policy): PASS — both sites re-read; still parenthesised lists; the Agent-Probe read-back is correctly marked REQUIRED.
- Section Step 6 (Env templates): PASS — both files confirmed present in the census with proxycurl hits; line-level content not re-read (a privacy hook blocks env-template reads), carried from pass 1.
- Section Step 7 (Tests): PASS (was CONCERN) — C6 closed; all four dependent assertion sites re-read verbatim (`:94-95`, `:107-111`, `:123`, `:144`); `"apollo"` re-confirmed non-colliding against every seeded provider at `:70-79`.
- Section Step 8 (Docs): PASS — census complete; Touchpoint 15 path resolves.
- Section Step 9 (Process context): PASS — carried from pass 1/2.

### Net gate derivation

| Layer 1 dimensions | Status |
|---|---|
| Infra fit | PASS |
| Test coverage | CONCERN |
| Breaking changes | PASS |
| Security surface | PASS |

| Layer 2 sections | Status |
|---|---|
| Step 1 — Enricher | PASS |
| Step 2 — BYOK surface | PASS |
| Step 3 — api_pricing | PASS |
| Step 4 — Web UI | PASS |
| Step 5 — Privacy policy | PASS |
| Step 6 — Env templates | PASS |
| Step 7 — Tests | PASS |
| Step 8 — Docs | PASS |
| Step 9 — Process context | PASS |

**Totals: 0 FAILs / 2 CONCERNs (1 dimension + 1 cross-cutting) / 12 PASSes**

**→ Net Gate: CONDITIONAL**

Classification note (net-gate vacuous-green ban): no developed behavior rests on a Known-Gap alone — every AC carries a Fully-Automated or Hybrid proving strategy. The one behavior whose only automated proxy is a grep — AC-6's end-to-end form interaction — is named explicitly as a D residual below rather than silently counted green. That named residual, plus the two open CONCERNs, is why this gate is CONDITIONAL and not PASS.

### FAIL list

**None.** The pass-2 FAIL (F8) is closed and re-verified against source.

### CONCERN list (neither is gate-blocking; both resolve as execute-agent instructions)

| # | Location | Concern | Suggested handling |
|---|---|---|---|
| C9 (new) | Plan-wide — Step 1 items 1-5 and Step 4 items 15-16 | **Line-number drift across multi-range deletions.** Deletion ranges are listed in ASCENDING line order, so each applied deletion invalidates every later citation in the same file. Concretely: Step 1 deletes `:122-130` (9 lines) before `:289-297`, which by then sits at `:280-288`; by item 5, `:644-673` has moved up ~52 lines. In Step 4, item 15 deletes `:25-31` (7 lines) and item 16 then names `useState("proxycurl")` "at `:50`" — post-deletion it is at `:43`. Literal line-number execution in the stated order produces wrong-region edits. This is **not** fixable by re-numbering (any fixed number goes stale after the first edit), so it is an execution-method constraint, not a plan-text defect. Mitigating: every target is also named by unique quoted text (function names, the literal `useState("proxycurl")`), and Step 4's grep gate plus Step 1's unit-lane gate would surface a mis-applied edit. | Execute-agent instruction E1: anchor every edit on the quoted code text, never the line number; re-derive line numbers after each applied edit. No plan edit required. |
| C4 (carried) | `apps/api/schemas/api_keys.py:31` | Unchanged and pre-existing. The description `"API provider: 'proxycurl', 'twitter', or 'openrouter'"` is already stale independent of this work (`ALLOWED_PROVIDERS` holds 15 entries, 14 after removal). Step 2 item 9 instructs "update the field description at `:31`" without naming the replacement text, leaving the outcome to execute-agent judgment. Verified still stale in source this pass. | Execute-agent instruction E3: replace with `description="API provider (see ALLOWED_PROVIDERS)"`. Does not gate. |

### Execute-agent instructions

| # | Instruction | Trigger condition |
|---|---|---|
| E1 | **Anchor every deletion and replacement on the quoted code text, not the line number.** Line numbers in Touchpoints and the Implementation Checklist are pre-edit navigational aids; they go stale the moment an earlier deletion in the same file is applied. After each applied edit, re-derive line numbers before using any later citation for that file. Applies most sharply to `enricher.py` (5 ascending ranges) and `api-keys-card.tsx` (item 15's `:25-31` deletion shifts item 16's `:50` to `:43`). | Step 1 entry; Step 4 entry |
| E2 | When monkeypatching `_test_key` for item 13a leg (ii), the replacement **must be an async callable** — `_test_key` is `async def` at `routers/api_keys.py:126` and is awaited at `:52`. Patch the module attribute (`apps.api.routers.api_keys._test_key`), not an imported name. A sync stub raises `TypeError: object bool can't be used in 'await' expression`. | Step 2 item 13a |
| E3 | In `schemas/api_keys.py:31`, replace the stale description with `description="API provider (see ALLOWED_PROVIDERS)"` — closes carried C4. | Step 2 item 9 |
| E4 | `needs-container` gates (AC-3, AC-4, AC-5, AC-9, AC-11) must NOT be marked PASS without a real run. Detect listeners first with the lsof command in §Verification Evidence; if none, bring up with `docker compose -f infra/docker-compose.yml up -d postgres redis` (Docker CLI off PATH at `/Applications/Docker.app/Contents/Resources/bin/docker`). If still unavailable, record as `needs-container` deferred with the lsof evidence in the EVL known-gaps. | Step 2 Gate B; Step 7 Gate B |
| E5 | Record `_test_key`'s missing `mock_external_apis` branch (`routers/api_keys.py:126-176`) as a pre-existing mock-parity gap in the phase report. Do not fix it here — out of scope. | Phase report |

### Test gates

| criterion id | behavior | strategy | proving test | gap-resolution |
|---|---|---|---|---|
| AC-1 | Waterfall attempts Proxycurl at neither tier | Fully-Automated (runnable now) | `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` | A |
| AC-2 | Remaining providers byte-identical; baseline minus exactly 2 | Fully-Automated (runnable now) | `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` — expect ~2049 → ~2047, 0 failures | A |
| AC-3 | API rejects storing a proxycurl key; living providers still store | Hybrid (needs-container) | `.venv/bin/python3.11 -m pytest tests/integration/test_api_keys.py -q` — file WRITTEN by Step 2 item 13a; precondition PG 5433 + Redis 6379 listening. Rejection leg asserts exactly `400` | B |
| AC-4 | Full-BYOK tier reachable without proxycurl at every reader | Hybrid (needs-container) | Same file, 3-case BYOK gate from item 13b; rows seeded by direct ORM insert with `is_valid=True` | B |
| AC-5 | Historical proxycurl cost rows still price correctly on `/costs` | Hybrid (needs-container) | `.venv/bin/python3.11 -m pytest tests/integration/test_costs.py -q` — row re-seeded to `"apollo"`; assertion sites `:94-95`, `:107-111`, `:123`, `:144` intact | A when container up |
| AC-5 / G3 | Historical pricing entry retained | Fully-Automated (runnable now) | `grep -c '"proxycurl": 0.01' apps/api/services/api_pricing.py` == 1 (verified == 1 today) | A |
| AC-6 (default) | Add-key default points at a living provider | Fully-Automated (runnable now) | `grep -c 'useState("proxycurl")' apps/web/src/components/api-keys-card.tsx` == 0 AND `grep -c 'useState("openrouter")' apps/web/src/components/api-keys-card.tsx` == 1 | A |
| AC-6 (compile) | Web still compiles / lints after PROVIDERS + default change | Fully-Automated (runnable now) | `cd apps/web && npm run lint` then `npx tsc --noEmit` — clean | A |
| AC-6 (interaction) | Add-key form submits end-to-end with the new default | Agent-Probe | Manual dropdown + submit walkthrough; the automated leg is blocked on the absent Clerk Playwright auth harness | D |
| AC-7 (token) | `privacy.html` no longer names Proxycurl | Fully-Automated (runnable now) | `grep -ic proxycurl apps/web/public/beam/privacy.html` == 0 | A |
| AC-7 (sentence) | Edited legal sentences stay grammatical | Agent-Probe | Read back `privacy.html:138` and `:148` in full; confirm no dangling comma / empty parenthesis. Both are parenthesised lists today | A |
| AC-8 | Env templates + config cleaned; Settings still constructs | Fully-Automated (runnable now) | case-insensitive `proxycurl` grep over both env templates returns 0 each; unit-lane config import green | A |
| AC-9 | Stored proxycurl key rows orphan harmlessly | Hybrid (needs-container) | Stale-row case in item 13b — verified non-tautological (the `.in_(BYOK_REQUIRED_PROVIDERS)` filter at `usage_limits.py:48` excludes the row post-removal) | B |
| AC-10 (census) | Doc/context census updated; `job-change-detection_SPEC:433` corrected | Fully-Automated (runnable now) | `grep -rin proxycurl PRODUCT_ROADMAP.md docs/ process/context/ apps/api/services/social_resolver.py apps/api/tasks/resolution_tasks.py apps/api/config.py process/features/visitors-identity/` | A |
| AC-10 (judgment) | Remaining phrasing genuinely reads as historical | Agent-Probe | Read-back of every remaining hit | A |
| AC-11 | Integration lane holds at 537 passing, 0 failures | Hybrid (needs-container) | `.venv/bin/python3.11 -m pytest tests/ -m integration -q` | A when container up |
| G1 | Zero DDL | Fully-Automated (runnable now) | `git status apps/api/migrations/` shows no new file | A |
| G2 | Completeness denominator untouched | Fully-Automated (runnable now) | `grep -c 'linkedin_headline\|linkedin_summary' apps/api/services/enricher.py` — both present; `_profile_completeness` diff empty | A |
| G6 | test_costs re-seed preserves all four dependent assertion sites | Hybrid (needs-container to actually run) | `:94-95`, `:107-111`, `:123`, `:144` — all four re-read verbatim this pass; plan citations now exact | A when container up |
| G7 | No stored-key mutation | Fully-Automated (runnable now) | no DELETE/UPDATE against `user_api_keys` anywhere in the diff | A |

gap-resolution legend: A — proven now (or by a named gate this cycle) · B — gate added by this plan · C — deferred to a named later phase · D — backlog test-building stub (named residual; keep-active; continue)

Legacy line form:
- Enrichment waterfall: `Fully-automated: .venv/bin/python3.11 -m pytest tests/unit -m unit -q`
- BYOK API contract + quota gate + orphan row: `hybrid: .venv/bin/python3.11 -m pytest tests/integration/test_api_keys.py -q + precondition: PG 5433 & Redis 6379 listening (verify with lsof)`
- Costs / integration lane: `hybrid: .venv/bin/python3.11 -m pytest tests/ -m integration -q + precondition: PG 5433 & Redis 6379 listening`
- Web add-key default: `Fully-automated: grep -c 'useState("proxycurl")' == 0 AND grep -c 'useState("openrouter")' == 1`
- Web compile hygiene: `Fully-automated: cd apps/web && npm run lint && npx tsc --noEmit`
- Web add-key form interaction: `agent-probe: manual walkthrough — Clerk Playwright auth harness absent`
- Privacy sentence integrity: `agent-probe: read back privacy.html:138 and :148 after the edit`
- Doc phrasing: `agent-probe: read every remaining proxycurl hit and confirm past-tense framing`

### Container precondition — re-measured this session

`lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` returned **no listeners on 2026-08-22** — third consecutive pass, same result. Every `needs-container` gate (AC-3, AC-4, AC-5, AC-9, AC-11) remains legitimately deferred: **not** runnable-now, **not** PASS. Bring the lane up before EVL with `docker compose -f infra/docker-compose.yml up -d postgres redis`.

### Known gaps (excluded from the gate count)

- **OQ-1 — prod stored-Proxycurl-key count.** User-accepted as non-blocking; re-confirmed this pass. Neither answer changes the code removal. Operator command recorded in §Open Questions.
- **AC-6 interaction leg** — Clerk Playwright auth-harness gap; fourth plan to carry this residual. Backlog: `process/features/visitors-identity/backlog/privacy-hold-clear-e2e-auth-harness_NOTE_09-08-26.md`.
- **AC-10 phrasing judgment** — Agent-Probe by nature, not mechanisable.
- **`_test_key` mock-parity gap** — `routers/api_keys.py:126-176` has no `mock_external_apis` branch. Pre-existing; out of scope (see E5).
- **`needs-container` deferral** — AC-3/AC-4/AC-5/AC-9/AC-11 are written-but-unrun this session; they run in EVL (see E4).

### What this coverage does NOT prove

- The unit lane (`tests/unit -m unit`) does **not** prove: that the API rejects a proxycurl key; that the BYOK gate behaves correctly with the shrunken set; that any HTTP-level behavior changed; anything about the web bundle. All four depend on `tests/integration/test_api_keys.py`, which this plan writes but cannot run this session.
- `npm run lint` / `tsc --noEmit` do **not** prove the add-key default is valid — `useState("proxycurl")` infers plain `string` with no compile-time link to `PROVIDERS`. They prove syntax and unresolved references only.
- The AC-6 grep gate proves the default *string literal* matches `PROVIDERS[0].id`. It does **not** prove the dropdown renders, the form submits, or that a key round-trips through the UI. That is the D residual.
- A zero-hit `proxycurl` grep on `privacy.html` does **not** prove the surrounding sentences remain grammatical or legally coherent — only that the token is gone. Hence the REQUIRED AC-7 Agent-Probe read-back.
- G3's `grep -c '"proxycurl": 0.01' == 1` does **not** prove old ResolutionLog rows render correct costs on `/costs`; that needs AC-5's integration run, container-blocked today.
- `test_api_keys.py`, when it runs, proves nothing about **production** — no prod DB read was performed (OQ-1 open), no flag or deploy step is in scope, and it does not exercise `_test_key`'s live probe for any provider.
- The integration lane does **not** prove the three `enrichment_profiles.linkedin_*` columns keep rendering at their 7 read sites; G4 asserts an empty diff, which proves absence of change, not continued correctness.
- Nothing in this pass proves the doc/context re-phrasings read well to a human — only that every proxycurl-bearing file is accounted for in the touchpoint census (23 files, zero missed, derived twice).
- This validation reasoned over **pre-edit** source state. It does not prove the *applied* edits are correct — that is EXECUTE's per-step gates plus EVL's independent confirmation run.

Gate: CONDITIONAL
Accepted by: PENDING — not self-accepted. Two concerns are on record for acceptance: **C9** (line-number drift across multi-range deletions; resolved by execute-agent instruction E1) and **C4** (stale `schemas/api_keys.py:31` field description; resolved by E3). Five named known-gaps are on record above. The validator recommends acceptance; the orchestrator or user must record that acceptance here before EXECUTE.

**Routing:** recommended path is **accept this CONDITIONAL and proceed to EXECUTE**. Rationale: 0 FAILs; both remaining CONCERNs are execution-method / text-nit class and are fully addressed by instructions E1 and E3 already written into this contract; neither is fixable by a further plan supplement (C9 cannot be fixed by re-numbering; C4 is a one-string replacement that is already instructed). A fourth PVL cycle would add no new evidence. A SUPPLEMENT REQUEST for C4/C9 is emitted alongside this contract for protocol completeness — running it is optional and not recommended.

## Autonomous Goal Block

```
SESSION GOAL: Remove the dead Proxycurl provider (shut down 2025-07-04) from the enrichment waterfall, BYOK surface, web UI, privacy policy, env templates, tests, docs and process context — zero schema change, zero migration.
Charter + umbrella plan: N/A — single plan
Autonomy: Autonomous execution permitted across all 9 checklist steps. Apply each step, run that step's named gate before advancing, and self-decide on reversible in-scope corrections. Blocked items go to backlog and execution continues. Per feedback_autonomous_phase_execution.md: approval pauses are removed; subagent delegation is not.
Hard stop conditions / safety constraints:
- Never create a migration file and never touch a column (G1). If a step appears to need DDL, stop.
- Keep "proxycurl": 0.01 in apps/api/services/api_pricing.py (G3) — historical pricing, comment-only edit.
- Keep linkedin_headline and linkedin_summary in ENRICHMENT_FIELDS; leave _profile_completeness untouched (G2).
- Never DELETE or UPDATE any user_api_keys row (G7). Stale proxycurl rows are left to orphan harmlessly by design.
- Never mark a needs-container gate PASS without a real run against live PG 5433 + Redis 6379. Record deferral with lsof evidence instead.
- Do not run any DB or alembic command without pinning DATABASE_URL to localhost — the repo env file points at Supabase PRODUCTION.
- Anchor every edit on quoted code text, not line numbers (contract instruction E1).
Next phase: EXECUTE: process/features/visitors-identity/active/proxycurl-removal_22-08-26/proxycurl-removal_PLAN_22-08-26.md
Validate contract: inline in plan (## Validate Contract) — Gate: CONDITIONAL, generated-by outer-pvl, pass 3 of 3
Execute start:
  fully-auto: .venv/bin/python3.11 -m pytest tests/unit -m unit -q
  fully-auto: grep -c '"proxycurl": 0.01' apps/api/services/api_pricing.py    (expect 1)
  fully-auto: grep -c 'useState("proxycurl")' apps/web/src/components/api-keys-card.tsx    (expect 0)
  fully-auto: grep -c 'useState("openrouter")' apps/web/src/components/api-keys-card.tsx   (expect 1)
  fully-auto: cd apps/web && npm run lint && npx tsc --noEmit
  fully-auto: case-insensitive proxycurl grep over apps/web/public/beam/privacy.html and both env templates    (expect 0 each)
  hybrid (needs-container): .venv/bin/python3.11 -m pytest tests/integration/test_api_keys.py -q
  hybrid (needs-container): .venv/bin/python3.11 -m pytest tests/ -m integration -q
  e2e spec: none — apps/web has zero component tests and the Clerk Playwright auth harness is absent
  probe scenario: after editing, read back privacy.html:138 and :148 in full; confirm no dangling comma or empty parenthesis
  high-risk pack: no — LOW-MEDIUM risk class; no auth, billing math, schema, migration or secret handling
```
