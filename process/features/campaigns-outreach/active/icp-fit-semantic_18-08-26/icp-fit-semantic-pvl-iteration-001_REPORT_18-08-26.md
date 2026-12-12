# PVL iteration 001 — icp-fit-semantic

Date: 2026-08-18
Plan: icp-fit-semantic_PLAN_18-08-26.md
Cycle: 1 (supplement applied; re-validate pending)

## Baseline (iteration 0)

Three parallel adversarial validate legs (fable, REFUTE stance) on the first-pass plan:

- Leg A (feasibility/footprint): 3 FAIL / 6 CONCERN / 3 OK
- Leg B (write path/flags/migration): 2 FAIL / 3 CONCERN / 6 OK
- Leg C (test-tier/AC coverage): 5 FAIL / 8 CONCERN / 1 OK
- Total: 10 FAIL / 17 CONCERN

Top findings: SPEC AC-11 200MB image cap infeasible (measured linux/amd64 closure ≈288MB; fallback ladder structurally cannot reduce size); AC-12 mock-mode clause silently dropped from plan; hash-guard self-contradiction (loud raise swallowed to silent skip — identity-coop F-B defect family); AC-5 test bypassed the scorer (v1 `normalize` ASCII tokenizer shreds Vietnamese diacritics, uncaught); real-model leg could skip forever unnoticed; AC-3 test weaker than SPEC (no API payload comparison); call-site raise-path untested.

## User decision (blocking)

Cap options presented 18-08-26; user chose **(a) raise image cap to 300MB, keep Vietnamese support**. SPEC AC-11 amended accordingly (user-approved amendment recorded in SPEC).

## Supplement (cycle 1)

vc-plan-agent (opus, supplement mode) applied 24 gap fixes: S1 SPEC AC-11 amendment (300MB + cold-start rewording + 0b RSS spot-measure) + P1–P22 plan fixes (wrong-platform 0a method → pip download manylinux; full dep-closure ledger, hub dropped from runtime closure; size-over-cap = hard STOP branch; exact artifact + tokenizer.json SHA pins; pre-committed per-slice 0b margin bar with disjoint derivation/assertion pairs; hash-mismatch distinct error event + corrupted-fixture test; `normalize` dropped from v2 embed path + diacritics spy test; non-vacuous flag-OFF/mock-mode/planted-PII/NULL-never-0/candidate-never-read/null-site-profile tests; second AST guard on embedder; real-model leg non-skip final gate + socket-raise leg; migration information_schema assertions; serve-flag grep-gate; duplicated-reads note).

Plan-artifact validator after supplement: 0 failures, 1 pre-existing advisory warning.

## Carried risks (explicit in plan)

1. ~12MB headroom under the raised 300MB cap — Item 0a remains a genuine gate.
2. 0b margin evidence is arm64-kernel evidence; linux/amd64 re-check folded into the footprint item.

## Next

Re-spawn vc-validate-agent (opus) from V1 against the supplemented plan; validate-contract + gate verdict pending.
