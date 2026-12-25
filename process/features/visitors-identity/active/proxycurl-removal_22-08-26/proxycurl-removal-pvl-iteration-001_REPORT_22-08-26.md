# PVL Iteration 001 — proxycurl-removal

Date: 2026-08-22
Plan: `proxycurl-removal_PLAN_22-08-26.md`
Cycle: validate pass 1 (`Gate: BLOCKED`) → supplement cycle 1 (`SUPPLEMENT_APPLIED` — 11 gaps)

## Verdict summary (validate pass 1)

`Gate: BLOCKED` — 7 FAIL / 4 CONCERN. All line-level; no re-design.

- F1 tier-2 BYOK deletion range `:366-372` → actual `:366-373` (`:373` `updated = True` orphaned → IndentationError)
- F2 `_get_system_proxycurl_key` `:440-443` → `:439-443` (orphan `@staticmethod`)
- F3 `api_keys.py` probe `:130-134` → `:130-135` + leading-`if` chain: `:137` `elif "twitter"` must promote to `if`
- F4 `test_costs.py:77` re-seed under-specified ("pdl" breaks `:107-109`; `:111/:123/:144` coupled)
- F5 Touchpoint 15 wrong feature folder (job-change SPEC is visitors-identity); `:122`/`:315` uncensused
- F6 AC-3/AC-4/AC-6 cited nonexistent tests (no api_keys test file; zero BYOK assertions anywhere)
- F7 R2 typecheck mitigation impossible (`useState` infers plain `string`)
- C8 4 comment-only sites uncensused; C9 BYOK caller census wrong (`:156` dead `missing_byok_providers`); C10 privacy.html dangling-comma risk; C11 AC-9 mislabeled Fully-Automated

## Orchestrator decisions (locked into supplement)

- F4 re-seed provider = `"apollo"` (invariant: category "enrichment", cost 0.01, success True, no name collision)
- F6 = WRITE the tests: `tests/integration/test_api_keys.py` (item 13a) + BYOK-gate 3-case (item 13b, includes AC-9 orphan-row case) — run gates `needs-container`
- Web default = `"openrouter"` (verified `PROVIDERS[0]`)

## Supplement result

All 11 gaps applied by vc-plan-agent (supplement mode); plan structural validator clean; cycle-1 validate-contract left intact as record. Out-of-scope nit recorded in plan handoff: stale `schemas/api_keys.py:31` description text (C4, pre-existing).

## Next

Re-spawn vc-validate-agent from V1 (validate pass 2).
