---
name: plan:proxycurl-removal-spec
description: "SPEC — remove the dead Proxycurl provider (shut down 2025-07-04) from waterfall, BYOK, pricing gate, UI, privacy copy, tests, and docs; zero schema change"
date: 22-08-26
feature: visitors-identity
type: spec
---

# SPEC — Proxycurl Provider Removal

## Summary

Proxycurl (Nubela), the LinkedIn-enrichment provider Beam uses for headline/summary/follower-count data, permanently shut down on 2025-07-04 after LinkedIn's January 2025 lawsuit. It can never return data again. Today Beam still treats it as alive: the enrichment waterfall calls the dead host (burning a 10-second timeout and writing a failed log row whenever a user has a Proxycurl BYOK key), the dashboard offers Proxycurl as a bring-your-own-key provider, and the published privacy policy names Proxycurl as a live data recipient — a legal-accuracy problem. This work removes every live reference to Proxycurl so the product stops pretending a dead provider works, while keeping historical data, cost records, and score comparability fully intact. No database change of any kind.

## User Stories / Jobs To Be Done

- **As a site owner adding API keys**, I want the dashboard to only offer providers that actually work, so that I never paste a key for a service that can't return data.
- **As a site owner with a stored Proxycurl key**, I want enrichment to stop wasting time calling a dead host on my behalf, so that my resolutions run faster and my logs stop filling with false failures.
- **As a site owner reading Beam's privacy policy**, I want the list of data recipients to be truthful, so that my own compliance statements built on Beam's policy are accurate.
- **As a site owner viewing the /costs page**, I want my historical Proxycurl spend to keep displaying correctly, so that past cost records don't silently change.
- **As the Beam operator**, I want internal docs and roadmaps to stop describing Proxycurl as a live capability, so that future planning isn't built on a dead dependency.

## What The User Wants (Behavioral Outcomes)

Observable, outside-in behavior after this ships:

1. **Enrichment skips the dead step.** The identity/enrichment waterfall runs its remaining providers exactly as before — Proxycurl is simply no longer attempted at either the system-key tier or the BYOK tier. No new failures, no timing penalty, no failed-resolution log rows caused by Proxycurl.
2. **The Add-Key form no longer lists Proxycurl.** The dashboard API-keys card offers only living providers; the form's default selection is a living provider and the form works exactly as before. The API rejects attempts to store a Proxycurl key.
3. **The privacy policy is truthful.** The published privacy page no longer names Proxycurl as a data recipient.
4. **History is preserved.** Old cost records that reference Proxycurl still price and display correctly on /costs. Enrichment-completeness scores computed in the past remain comparable with new ones (the scoring denominator is unchanged). Previously enriched LinkedIn headline/summary/follower-count values stay visible wherever they appear today.
5. **Users with a stored Proxycurl key are not punished.** Their stored key row simply becomes inert — nothing breaks, nothing is deleted, no migration runs.
6. **BYOK "full coverage" is now reachable without Proxycurl.** A user who brings keys for all remaining living providers qualifies for the unlimited-budget BYOK tier (locked Decision 1 below).

## Locked Decisions (user-confirmed — record, do not reopen)

These are product decisions already made by the user. They are constraints on every later phase, not open questions:

1. **BYOK gate:** REMOVE `"proxycurl"` from `BYOK_REQUIRED_PROVIDERS`. Accepted consequence: full-BYOK (unlimited budget) becomes reachable with the remaining living providers.
2. **ENRICHMENT_FIELDS:** KEEP `linkedin_headline` + `linkedin_summary` in the 10-field completeness denominator. Accepted consequence: completeness caps at 0.8 forever; historical score comparability preserved. (`_profile_completeness` untouched.)
3. **api_pricing:** KEEP `"proxycurl": 0.01` with a `# historical — provider dead 2025-07-04` style comment so old ResolutionLog rows still price correctly in /costs.

## Flow / State Diagram

Enrichment waterfall — before vs after (only step 2 removed; all other steps byte-identical):

```
BEFORE                                      AFTER
──────                                      ─────
visitor needs enrichment                    visitor needs enrichment
        │                                           │
        ▼                                           ▼
 1. PDL ── hit? ──► done                     1. PDL ── hit? ──► done
        │ miss                                      │ miss
        ▼                                           ▼
 2. Proxycurl  ◄── DEAD HOST                 2. Apollo ── hit? ──► done
    │  (BYOK key present:                           │ miss
    │   10s timeout burned,                         ▼
    │   failed log row written)              3. email-domain ──► ...
        ▼                                           ▼
 3. Apollo ── hit? ──► done                  4. Twitter ──► ...
        │ miss                                      ▼
        ▼                                    5. deep research
 4. email-domain ──► ...
        ▼
 5. Twitter ──► ...
        ▼
 6. deep research
```

BYOK Add-Key flow — after:

```
User opens API Keys card
        │
        ▼
Provider dropdown (living providers only; default = a living provider)
        │
        ▼
POST key ──► server validates provider against ALLOWED_PROVIDERS
        │
        ├─ living provider ──► key stored, probe-tested, usable
        └─ "proxycurl" ──────► rejected (not in allowed list)

Pre-existing stored proxycurl rows ──► orphan harmlessly (free-string
column, no constraint, no cleanup migration) — never read by any code path
```

## Acceptance Criteria (Testable Outcomes)

Test-scenario grounding: scenarios below come from the RESEARCH test-context-discovery pass (`process/context/tests/all-tests.md` router → unit lane `tests/unit/`, integration lane `tests/integration/`, Playwright e2e lane) and the existing covering test files named in the research census. No invented scenarios.

**AC-1 — Waterfall no longer attempts Proxycurl at either tier.**
Enrichment for a visitor with (a) no BYOK keys and (b) a stored Proxycurl BYOK key produces zero Proxycurl HTTP attempts, zero Proxycurl-attributed failed ResolutionLog rows, and no 10-second timeout penalty.
- proven by: unit lane — updated `tests/unit/test_identity_enrich_correctness.py` (proxycurl tests deleted; remaining waterfall-order assertions confirm PDL → Apollo → email-domain → Twitter → deep research with no proxycurl step)
- strategy: Fully-Automated

**AC-2 — Remaining providers' behavior is byte-identical.**
The surviving twitter enrichment test at `test_identity_enrich_correctness.py:58` and the full existing unit lane pass unchanged (baseline ~2049 passing minus exactly the 2 deleted proxycurl tests).
- proven by: unit lane full run — `.venv/bin/python3.11 -m pytest tests/unit`
- strategy: Fully-Automated

**AC-3 — API rejects storing a Proxycurl key; living providers unaffected.**
`ALLOWED_PROVIDERS` no longer contains `"proxycurl"`; POSTing a proxycurl key returns a validation error; POSTing a living-provider key succeeds as before.
- proven by: existing api_keys unit/integration coverage extended with a rejected-provider case (integration lane, `tests/integration/`)
- strategy: Fully-Automated

**AC-4 — BYOK unlimited tier reachable without Proxycurl.**
`BYOK_REQUIRED_PROVIDERS` no longer includes proxycurl; a user holding keys for all remaining required providers passes the full-BYOK gate at every caller (`dashboard.py:92`, `usage_limits.py:135,148,156,198`).
- proven by: unit lane — usage_limits gate tests updated to the new required set
- strategy: Fully-Automated

**AC-5 — Historical costs still price correctly.**
`api_pricing.py` retains `"proxycurl": 0.01` (with a historical-death comment); old ResolutionLog rows referencing proxycurl display correct cost on /costs.
- proven by: integration lane — `tests/integration/test_costs.py` with the seeded proxycurl row at :77 RE-SEEDED to a living provider for the go-forward path AND the pricing map assertion retained for the historical proxycurl entry; downstream in-window/success counts at :90-93 (8 in-window / 7 success) must still hold
- strategy: Fully-Automated

**AC-6 — Add-Key UI lists only living providers and defaults to one.**
`api-keys-card.tsx` PROVIDERS no longer contains proxycurl and the add-provider default state (`useState("proxycurl")` at :50) is moved to a living provider — the form must not silently break.
- proven by: web typecheck + component render coverage; full form interaction is a Hybrid leg pending the known Clerk Playwright auth-harness gap (same residual as privacy-hold-clear AC-1/2/3/6)
- strategy: Hybrid

**AC-7 — Privacy policy no longer names Proxycurl.**
`apps/web/public/beam/privacy.html` lines 138 and 148 no longer reference proxycurl as a data recipient.
- proven by: automated grep gate — `grep -ic proxycurl apps/web/public/beam/privacy.html` returns 0
- strategy: Fully-Automated

**AC-8 — Env templates cleaned.**
`.env.example:53` and `infra/.env.example:26` no longer reference PROXYCURL, and `config.py`'s `proxycurl_api_key` setting is removed without breaking Settings construction.
- proven by: automated grep gate on both templates + unit lane import/config tests passing
- strategy: Fully-Automated

**AC-9 — Stored Proxycurl key rows orphan harmlessly.**
With a pre-existing `user_api_keys` row where provider = "proxycurl": no code path reads it, no error surfaces anywhere (dashboard, enrichment, key listing), and no migration or cleanup job runs.
- proven by: integration lane — a seeded orphan-row test asserting key listing + enrichment + dashboard endpoints all behave normally
- strategy: Fully-Automated

**AC-10 — Docs/process references updated; one factual correction applied.**
All live doc references from the census (PRODUCT_ROADMAP.md:76,394,426,930; docs/project-roadmap.md:45,88; docs/project-overview-pdr.md:70; docs/ai-behind-solution-old-vs-new.md:52,247; docs/agent-detection-architecture.md:93,164; process/context/all-context.md:421,801; visitors-identity/_GUIDE.md:12) no longer describe Proxycurl as live, and `job-change-detection_SPEC_07-08-26.md:433` gets a one-line amendment correcting the field claim (proxycurl returned only headline/summary/follower_count, never job_title/company_name).
- proven by: automated grep sweep over the named files asserting no live-provider phrasing remains (historical/past-tense mentions allowed), reviewed at EVL
- strategy: Fully-Automated (grep gate) with Agent-Probe residual for the "phrasing reads as historical" judgment

**AC-11 — Integration lane holds at baseline.**
Full integration suite: 537 passing, 0 failures, with the re-seeded `test_costs.py`.
- proven by: integration lane full run against Docker PG+Redis (`localhost:5433`/`6379` — verify listeners via lsof first)
- strategy: Fully-Automated

## Out Of Scope

- **Dropping the three `enrichment_profiles.linkedin_*` columns** (`linkedin_headline`, `linkedin_summary`, `linkedin_follower_count`) — they have 7 live read sites plus the baseline migration; they stay, holding historical data.
- **Any replacement LinkedIn enrichment provider** — separate future decision, not this work.
- **Touching `plan/` legacy folders, `docs/journals/`, or `repomix-output.xml`** — read-only history.
- **Marketing copy beyond `privacy.html`** — only the published privacy policy is in scope on the public site.
- **Any schema change, migration, or stored-key cleanup** — zero DDL by hard constraint.
- **Changing `_profile_completeness` or the ENRICHMENT_FIELDS denominator** — locked Decision 2 keeps it as-is.

## Constraints

Hard limits every later phase must respect:

1. **Zero schema change.** No migration, no column drop, no CHECK constraint. The `user_api_keys.provider` column is a free String(50) — stored proxycurl rows orphan harmlessly with no cleanup.
2. **Remaining waterfall byte-identical.** PDL → Apollo → email-domain → Twitter → deep research behavior must not change in any way; only the Proxycurl step (tier-1 call at enricher.py:289-297 and tier-2 BYOK call at :366-372) is removed. Proxycurl is the ONLY writer of `linkedin_headline`/`linkedin_summary`/`linkedin_follower_count` repo-wide — removing `_apply_proxycurl` (:122-130) removes the only writer; the columns and their 7 read sites are untouched.
3. **Test baselines hold.** Unit lane: ~2049 passing minus exactly the 2 deleted proxycurl tests (sibling twitter test at :58 survives). Integration lane: 537 passing — `test_costs.py:77`'s proxycurl seed row must be RE-SEEDED with a living provider, not deleted, or the unrelated 8-in-window/7-success assertions at :90-93 break.
4. **Historical pricing preserved.** `"proxycurl": 0.01` stays in `api_pricing.py` with a dead-provider comment (locked Decision 3).
5. **Completeness scoring untouched.** linkedin_headline + linkedin_summary stay in the 10-field denominator; completeness caps at 0.8 forever (locked Decision 2).
6. **Mock-parity note.** `_enrich_proxycurl` (enricher.py:644-673) has NO `mock_external_apis` branch — mock parity is already absent for proxycurl, so removal closes that gap and cannot regress it.
7. **Code-only BYOK removal.** Provider column has no enum/CHECK/migration — removing proxycurl from `ALLOWED_PROVIDERS` (schemas/api_keys.py:16) and the `_test_key` probe (routers/api_keys.py:130-134) is pure code.
8. **UI default must move.** `api-keys-card.tsx:50`'s `useState("proxycurl")` default MUST be changed to a living provider in the same change that removes the PROVIDERS entry (:26-31), or the add-key form silently breaks.

## Open Questions

One question, owned by VALIDATE — it does NOT block code removal:

- **OQ-1 (owner: VALIDATE / operator):** How many stored Proxycurl BYOK keys exist in prod? Unknown this session — local dev DB was down and the prod read-only SELECT was blocked by the permission classifier. Operator command to resolve:
  `railway run -s retarget-agent -- bash -c 'psql "$DATABASE_URL" -tAc "SELECT provider, count(*) FROM user_api_keys GROUP BY provider;"'`
  If the prod count is ≥1, add a follow-up decision (leave rows orphaned silently vs surface a UI notice to affected users). Either answer changes nothing about the code removal itself.

## Background / Research Findings

Key facts from RESEARCH that shaped this SPEC (verified file:line census):

- **Provider death:** Proxycurl (Nubela) permanently shut down 2025-07-04 after LinkedIn's Jan-2025 lawsuit (https://nubela.co/blog/goodbye-proxycurl/). The provider can never return data — this is a removal, not a deprecation.
- **A. Waterfall (`apps/api/services/enricher.py`):** docstrings :1-19/:213/:351; `_apply_proxycurl` :122-130 (only repo-wide writer of the 3 linkedin fields); tier-1 call :289-297; tier-2 BYOK call :366-372 (gated `"proxycurl" in keys` — live HTTP to the dead host, burns a 10s timeout and writes a failed ResolutionLog row whenever a user BYOK key exists); `_get_system_proxycurl_key` :440-443; `_enrich_proxycurl` :644-673 (no mock branch); cache comment :111. `apps/api/config.py:146` `proxycurl_api_key`.
- **B. BYOK surface:** `apps/api/schemas/api_keys.py:16` ALLOWED_PROVIDERS + :31 description; `apps/api/routers/api_keys.py:1` docstring + :130-134 `_test_key` probe; `apps/api/models/api_key.py:19` comment. Provider column is a free String(50) — no enum, no CHECK, no migration needed.
- **C. Behavior-bearing:** `apps/api/services/usage_limits.py:28` BYOK_REQUIRED_PROVIDERS (callers: dashboard.py:92; usage_limits.py:135,148,156,198); `apps/api/services/api_pricing.py:24` `"proxycurl": 0.01`.
- **D. Web:** `apps/web/src/components/api-keys-card.tsx:26-31` PROVIDERS entry; :50 `useState("proxycurl")` default.
- **E. Legal:** `apps/web/public/beam/privacy.html:138,148` names proxycurl as a live data recipient.
- **F. Templates:** `.env.example:53`, `infra/.env.example:26`.
- **G. Tests:** `tests/unit/test_identity_enrich_correctness.py:41-56` (2 proxycurl tests to delete; twitter sibling at :58 survives); `tests/integration/test_costs.py:77` (proxycurl seed row — re-seed, don't delete; :90-93 counts depend on it).
- **H. Docs:** the census list in AC-10, plus the factual error in `job-change-detection_SPEC_07-08-26.md:433` (claims proxycurl returned job_title/company_name; it returned only headline/summary/follower_count).
- **I. Legacy read-only (no action):** `plan/` folder, `repomix-output.xml`, `docs/journals/`.
- **User decisions** were given explicitly and are recorded verbatim in §Locked Decisions.
