---
name: definitions-registry-metrics-layer-pvl-iteration-002
date: 2026-10-13
domain: pvl
cycle: 2
loop_status: CONTINUE
---

# PVL iteration 002 — definitions registry + metrics layer

**Result:** re-validation after cycle 1 gave Phase 1 `Gate: CONDITIONAL` (0 FAIL, 9 CONCERN) and Phase 2 `Gate: BLOCKED` (3 FAIL, 10 CONCERN). A second supplement was applied to both. Nothing is licensed for EXECUTE. Phase 3 stays on hold pending founder decisions.

## Gap count (Phases 1 and 2 only)

| | FAIL | CONCERN | Total |
|---|---|---|---|
| First pass (iteration 0) | 6 | 24 | 30 |
| After cycle 1 supplement (this cycle's input) | 3 | 19 | 22 |
| Addressed by cycle 2 supplement | 3 | 19 | 22 |
| After cycle 2 | pending re-validation | | |

Gap count fell from 30 to 22, so no plateau. Cycle 2 of a 10-cycle cap.

## What was found

- **Phase 1:** all 15 cycle-1 gaps verified closed against code. Remaining concerns: the behaviour-neutral dashboard edits were locked in prose only, with no gate (K1); an e2e gate claimed a render leg that does not exist (K2); the production check for legacy status rows sat after the work (K3); `enriched_filter()` had no caller in any phase (K4); five low-severity wording and implementation items.
- **Phase 2:** three new FAILs in the supplemented text. N1: the value snapshot depended on the wall clock (a row near the 30-day window edge, runs crossing UTC midnight). N2: the duplicate-copy scan's allow-list was keyed per function, hiding the routed copy inside `outcomes_report`. N3: one step edited the snapshot file after the checkpoint while a gate required it byte-identical since the checkpoint.

## Plan sections modified

`vc-plan-agent` (opus), single author, PVL-supplement mode:

- Phase 1 body: new locked-string scan, entry-gate production count as an operator action with a three-outcome table, gate wording, rename region, residuals.
- Phase 2 body: clock-independent fixture (midnight guard, explicit timestamps on every row), exact per-function hit map for the copy scan, post-refactor parity moved to a new test file, fixture rows and expected values recomputed, seven isolation routes with expected status, evidence pack under `harness/phase-2/`.
- Three remaining duplicate counting copies (`reengagement.py`, `campaign_planner.py`, `campaign_benchmark.py`) read and found value-identical; now routed, so SPEC AC-10 is claimed in full with no exception.
- Phase 2 routes five of nine "enriched" sites through the Phase 1 definition; four are a named residual.
- Umbrella: errata E15–E18, Phase 2 risk class aligned (billing/credits by effect; evidence pack gates VERIFIED, not EXECUTE), `## Current Execution State`. Registry: cycle-2 section appended.
- Phase 3 plan not edited.

File-safety check by the supplement agent: section lists unchanged on all four files, no file shrank, both Validate Contract sections byte-identical.

## Test gate summary

No gate command was run. The Phase 1 validator ran `tsc --noEmit` once as a baseline: exit 0, 0 errors. Structural plan validators: 0 failures on all changed files.

## Policy decision applied

- Phase 1 CONDITIONAL after one cycle, no plateau, cap not reached: another supplement cycle rather than acceptance. No concern was accepted by anyone.
- Phase 2 BLOCKED: supplement cycle.
- Where a gap could be closed either by a founder decision or by plan work, plan work was chosen (route the copies; route "enriched" in Phase 2).

## Open items carried forward

- The Phase 2 contract is stale in three places until re-validation rewrites it (it still says "do not touch" the three routed copies, "AC-10 (partial)", and the old evidence-pack path).
- Phase 2 expected integers are hand-derived from the filters and unrun; the plan makes any disagreement at the first snapshot run a stop.
- Phase 2 blast radius grew: three more source files, one new test file, extra fixture models.
- A non-zero production count of legacy status rows now holds back all five retired-vocabulary edits in Phase 1, not only the filter-option fix.
- User actions before any EXECUTE: commit or park files dirty from other sessions; run the read-only production count.
- Seven founder decisions for Phase 3, all provisional.
