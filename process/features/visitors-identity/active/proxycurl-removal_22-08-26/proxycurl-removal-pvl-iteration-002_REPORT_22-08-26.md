# PVL Iteration 002 — proxycurl-removal

Date: 2026-08-22
Plan: `proxycurl-removal_PLAN_22-08-26.md`
Cycle: validate pass 2 (`Gate: BLOCKED`) → supplement cycle 2 (`SUPPLEMENT_APPLIED` — 5 gaps + 5 authorized residuals)

## Verdict summary (validate pass 2)

`Gate: BLOCKED` — 1 FAIL / 3 CONCERN (down from 7/4). All 11 cycle-1 fixes verified landed and correct; census re-derived complete (22 files, zero missed).

- F8 (FAIL): `api-keys-card.tsx` PROVIDERS deletion range `:26-31` → `:25-31` (`:25` is the object literal's opening `{`; orphan brace → TS parse error). Two places: Touchpoint 8 + Step 4 item 15.
- C6: "8 in-window / 7 success" assertions live at `test_costs.py:94-95`, not `:90-93` (G6 row, Step 7 item 20, R3).
- C7: item 13a premise — rejection is the imperative router allow-list at `routers/api_keys.py:45-49` → deterministic 400 (not schema 422).
- C8: item 13b seeding — must be direct ORM insert with `is_valid=True`; POST path calls `_test_key` (real HTTP, no mock) → `is_valid=False` → `is_full_byok` filters row at `:47`, "True" case falsely fails. 13a accepted-leg: monkeypatch `_test_key`.

Validator also confirmed: 13b's 3-case design sound vs `usage_limits.py:42-52`; Docker still down (needs-container gates stay deferred); OQ-1 posture unchanged.

## Supplement result

5 requested gaps applied + 5 same-class residuals flagged by plan-agent and authorized by orchestrator mid-cycle (4 stale `:90-93` cites at Touchpoint 13/Gate B/Verification Evidence/Test Infra note + 1 `422/400` hedge in Verification Evidence). Zero `:90-93`/`422/400` residuals remain outside the `## Validate Contract` record. Plan structural validator clean.

## Escalation note

Protocol step 3 (user surface at cycle 2) auto-resolved to option (a) revise-further: the sole FAIL was a one-digit range fix — descope/accept-CONDITIONAL not rational. Pass 3 still BLOCKED → hard stop, surface to user.

## Next

Re-spawn vc-validate-agent from V1 (validate pass 3).
