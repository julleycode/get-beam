---
name: report:engage-learning-agent-phase-1-evl-iteration-001
description: "EVL confirmation run for phase-1-signal-acquisition — independent vc-tester re-run of all validate-contract gates; 8/9 rows confirmed green, G5 unmeasured (environmental), zero phase-1 code failures"
date: 18-08-26
feature: campaigns-outreach
metadata:
  node_type: memory
  type: report
  feature: campaigns-outreach
  phase: phase-1
  loop: evl
  iteration: 1
---

# EVL Iteration 001 — Phase 1 Signal Acquisition

**Date:** 18-08-26
**Tester:** independent vc-tester (opus), spawned by orchestrator per EVL protocol — execute-agent's internal green never substitutes.
**Verified against:** pre-commit worktree whose exact content the user committed as `45b6da0`; migration gate re-anchored post-commit (live head still `c5a91f3e07d4`, commits `9b8dc23`/`db1a713` added no migrations).
**Fix cycles required:** 0 — no phase-1 gate failed for a code reason. This report records the confirmation run, not a fix cycle.

## Per-gate results (final)

| Gate | Executor claim | Independent EVL result | Verdict |
|---|---|---|---|
| G1a integration flag-ON | 16/16 | 16 passed on shared DB AND 16 passed on isolated container | CONFIRMED ×2 |
| G1b integration flag-OFF control | 11P/5S | 11 passed / 5 skipped ×2; all 5 skips verified by-design (F8 skip-guards) | CONFIRMED ×2 |
| G2 model unit | 7 passed | 7 passed | CONFIRMED |
| G3 scheduler config | 12 passed at 28/24 | 12 passed; asserts 28/24 | CONFIRMED |
| G3b counts re-derived from source | 28/24 | 28 `add_job` / 24 interval from live scheduler.py; no `next_run_time` on either new job | CONFIRMED |
| G4 unit-lane regression | 1970P/0F (with --ignore) | **2049 passed / 2 skipped / 0 failed, no --ignore** (KNOWN-ISSUE-1 stale — coop file imports clean since `2a0fe3b`) | CONFIRMED, stronger |
| G6 trackEngagement grep | exactly 1 hit | exactly 1 (`apps/web/src/lib/api.ts:1393`), zero component callers | CONFIRMED |
| G7 migration up→down→up | clean | clean each direction on disposable container; single head `c5a91f3e07d4`; re-anchored post-commit | CONFIRMED |
| G5 full integration-lane regression | 663-664P contended | **UNMEASURED** — attempt 1: shared :5433, 7F/664P/5S/1E, every failure peer-owned (onboarding-canary in-flight edits + documented TestLockSerialization artifact); attempt 2: own container, 95 passed then **Docker daemon died** (socket absent, :5433/:6379/:55434 all dropped) | OWED — see follow-ups |

**Zero phase-1 test failures for code reasons across every run.**

## Platform-enum collision — root-caused, attribution closed

Signature: `CREATE TYPE platform` → `UniqueViolationError` on `pg_type_typname_nsp_index`.
Investigation (read-only pg_type/pg_depend/pg_stat_activity inspection at quiet moment): type ABSENT, no dependents, 0 tables, no stale state. conftest's metadata-driven drop (`_native_enum_names`, drop_all → DROP TYPE CASCADE → create_all) is correct and self-healing single-process.

**Verdict: live multi-process race** — SQLAlchemy `checkfirst` sees type absent, a concurrent pytest process creates it between check and CREATE. All pytest runs on this machine share the single `retarget_agent_test` DB (`tests/conftest.py:26`).
**Attribution: PRE-EXISTING harness limitation. NOT phase-1** — `engage_outcome.py` declares no Enum (CHECK constraint by design); the only `Enum(Platform)` is `draft.py:41`, unchanged, pre-dating the phase. Three parties verified independently (executor blast-radius, peer grep, tester pg inspection).

## Findings beyond the gate set

1. **Own-container DSN override is necessary but NOT sufficient** for a peer-proof integration lane: the lane also needs Redis (`:6379` shared). Sanctioned workaround = disposable Postgres AND disposable Redis, both URLs pinned inline.
2. Docker daemon died mid-run 18-08 (second recorded daemon-down occurrence; distinct from the CLI-off-PATH false alarm). Restart is a user/GUI action; not performed by agents with 4 peer sessions sharing that infra.
3. Executor's unit figure (1970) was the `--ignore` variant; true lane is 2049/0.

## Known-gaps carried (accepted)

OQ-1 live X tier (needs-live-provider, double opt-in) · AC-4 real-path ROI residual · AC-4 multi-site manual-draft NULL sub-case · `attributed_visit` no run-twice dedupe gate · **G5 uncontended lane re-run OWED once Docker daemon restored (disposable PG + Redis)**.

## EVL HANDOFF SUMMARY

```yaml
gates_green: [G1a flag-ON 16/16, G1b flag-OFF 11+5 by-design skips, G2 model 7/7, G3 scheduler 12/12 at re-derived 28/24, G3b source-derived 28/24, G4 unit lane 2049/0 no-ignore, G6 grep exactly 1, G7 migration clean single head c5a91f3e07d4]
known_gaps: [OQ-1 live X tier, AC-4 real-path ROI, AC-4 multi-site NULL sub-case, attributed_visit no run-twice gate, G5 uncontended lane UNMEASURED (peer contention then Docker daemon death; zero phase-1 attribution), shared-test-DB enum race pre-existing, disposable-PG-only does not isolate the lane (Redis also required)]
follow_up_stubs: [engage-live-x-metrics-tier_NOTE_17-08-26.md, engage-reply-site-link-offer_NOTE_17-08-26.md, engage-playbook-accrual-rate-cap_NOTE_17-08-26.md, NEW: G5 re-run owed + dual-disposable (PG+Redis) sanctioned workaround]
context_partial: ["G5 full integration-lane uncontended baseline — unmeasured twice (contention, then daemon death at ~10%/95 passed)", "no post-collapse container inspection (daemon socket absent)"]
preliminary_packet_path: process/features/campaigns-outreach/active/engage-learning-agent_17-08-26/phase-1-signal-acquisition_REPORT_17-08-26.md
closeout_classification: Keep in active/testing
```

**EVL verdict: PASS-with-owed-G5.** Phase 1 advances to UPDATE PROCESS carrying the named known-gaps; the phase stays in `active/` (program continues — phases 3a/2/3b pending).
