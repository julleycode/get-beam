---
name: definitions-registry-metrics-layer-pvl-iteration-001
date: 2026-10-13
domain: pvl
cycle: 1
loop_status: CONTINUE
---

# PVL iteration 001 — definitions registry + metrics layer

**Result:** all three phase plans were `Gate: BLOCKED` on the first outer-PVL pass; one supplement cycle was applied to all of them. Nothing is licensed for EXECUTE. Re-validation from V1 is the next step.

## Gap count

| Plan | FAIL before | CONCERN before | Addressed by supplement | Count after |
|---|---|---|---|---|
| Phase 1 — definitions registry | 3 | 12 | 15 | pending re-validation |
| Phase 2 — metrics layer | 3 | 12 | 15 | pending re-validation |
| Phase 3 — daily gate to successes | 1 | 10 | 11 | pending re-validation (held, see Policy) |
| Total | 7 | 34 | 41 | — |

## What was found

Six read-only agents ran in parallel: one `vc-validate-agent` (opus) per phase plan and one adversarial verifier (fable) per plan. The validators and verifiers independently agreed on every FAIL.

- **Phase 1:** the "hot contact" rename scan matched nothing today, so it passed before any rename; the threshold-scan rule matched unrelated `*_FLOOR` constants outside the blast radius and could never go green; three retired-vocabulary edits changed what users see while the plan claimed one visible change.
- **Phase 2:** the value-snapshot test asserted KPI `identified` equals the sum of trend buckets, which is false on current code; collapsing the Overview query breaks `tests/unit/test_candidate_call_sites.py`; four duplicate counting copies were not listed.
- **Phase 3:** the attempt ceiling counts distinct visitors, so per-row Retry, bulk reset + resolve and the agent sweep can repeat paid lookups on the same visitors without limit. The plan stated the opposite in four places.

Found only by the adversarial verifiers: `GET /visitors/{site_id}/stats` always returns `candidates = 0`; two numbers already differ from the Overview family (`routers/sites.py:755-758`, `services/segmentation_trigger.py:61-68`); a sixth writer through the gate (promotion sweep); success writers that bypass `resolve()`; `resolution_logs` are not immutable; the identity waterfall only ever uses Beam's provider keys.

## Plan sections modified

`vc-plan-agent` (opus), single author, PVL-supplement mode:

- Phase 1, 2 and 3 plan bodies (design, checklist, test gates, blast radius, entry gates). Each `## Validate Contract` left unchanged for the validator to rewrite.
- Umbrella: errata E8–E14, founder decisions rewritten with options and effects, `## Current Execution State`.
- `phase-blast-radius-registry.md`: widened regions appended.

Largest design addition: the Phase 3 spend rail now counts every gate pass in a per-site daily Redis counter instead of distinct visitors.

## Test gate summary

No gate command was run this cycle. All findings rest on source reading. Structural plan validators: 0 failures on all four plan files after the supplement.

## Policy decision applied

- Auto-supplement on first-pass BLOCKED (never routed to EXECUTE).
- Phase 3 re-validation is held until the founder answers decisions D1, D2, D3, D5, D6, D7, D8. Its design depends on them, and the phase-program inner loop re-runs PVL for Phase 3 before its EXECUTE regardless.
- Phases 1 and 2 are re-validated from V1 next.

## Open items carried forward

- Seven founder decisions, all provisional.
- Target files with uncommitted changes from other sessions must be committed or parked by the user before any EXECUTE.
- The supplement agent reported one mid-run truncation of the umbrella, restored from its own read; the orchestrator confirmed 24 top-level sections present afterwards. The folder is untracked, so no git diff exists to compare against.
- Residuals the supplement did not close: three duplicate counting copies left as named exceptions (`reengagement.py:325-335`, `campaign_planner.py:203-211`, `campaign_benchmark.py:186-192`); no phase routes the call sites of "enriched"; with Redis down the Phase 3 rail falls back to the distinct-visitor count.
