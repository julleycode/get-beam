---
phase: phase-3a-learning
date: 2026-12-24
status: COMPLETE
feature: campaigns-outreach
plan: process/features/campaigns-outreach/active/engage-learning-agent_17-08-26/phase-3a-learning_PLAN_17-08-26.md
---

# Phase 3a — Learning — EXECUTE report

**TL;DR:** Measured outcomes can now choose the preferred reply approach, behind
`engage_outcome_learning_enabled` (default OFF). The autonomy decision exists as a pure
function that nothing calls. No unattended send is reachable.

## What Was Done

- `services/ai_reply.py`: `select_strategy_from_outcomes`, used by `determine_draft_mode` when
  the flag is ON. Highest positive rate wins once an approach has 5 distinct contacts;
  otherwise the user's approvals decide, as before.
- `services/engage_autonomy.py`: `autonomy_gate`. No evidence always means refusal, even with
  thresholds of zero.

## What Was Skipped or Deferred

Phase 3b (unattended sending) is untouched, as instructed.

## Test Gate Outcomes

| Gate | Result |
|---|---|
| Two Phase 3a unit files | Flag OFF 20 passed, 2 skipped; flag ON 22 passed |
| Learning against real Postgres | 1 passed |
| Full unit suite | Flag OFF 3274 passed, 4 skipped, 1 failed; flag ON 3276 passed, 2 skipped, 1 failed |
| Full integration suite, all engage flags ON | 773 passed, 0 failed (before the Postgres learning test was added) |

The one unit failure is the DNS test explained in the Phase 2 report; it predates this work.

## Plan Deviations

1. Added `tests/integration/test_engage_strategy_learning.py`. The planned unit tests stub the
   query, so on their own they would not prove the feature works.
2. The site is derived from the user, because `determine_draft_mode` receives no site. Owners
   with several sites resolve to none and keep the approval-based choice.
3. An approach with zero positive contacts is never chosen as the winner.

## Test Infra Gaps Found

None.

## Closeout Packet

- **State:** Keep in active/testing until an independent EVL run.
- **Needs data:** the flag has no effect unless capture and memory are also ON.

## Forward Preview

### Test Infra Found
The two flag-ON unit tests skip by default; run them with `ENGAGE_OUTCOME_LEARNING_ENABLED=true`.

### Blast Radius Changes
`test_autonomy_gate_has_no_production_caller` must be replaced when Phase 3b adds the caller.

### Commands to Stay Green
`ENGAGE_OUTCOME_LEARNING_ENABLED=true pytest tests/unit/test_engage_strategy_selection.py tests/unit/test_engage_autonomy.py`

### Dependency Changes
Phase 3b must declare the starting thresholds itself: 20 contacts and a 0.4 positive rate.
