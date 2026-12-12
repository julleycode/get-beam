# PVL iteration 002 — icp-fit-semantic (pivot B)

Date: 2026-08-18
Plan: icp-fit-semantic_PLAN_18-08-26.md
Cycle: 2 (pivot supplement applied; re-validate from V1 pending)

## Trigger

EXECUTE halted at Item 0b (fail-fast, by design — zero integration code written, v1 byte-identical, unit lane 2049 green):
- RSS 418.2MB > 300MB cap (E4 hard STOP). Architectural: XLM-R 250k-vocab tokenizer ≈288MB resident; every D-1 fallback rung shares it.
- AC-5 per-slice margin failed all 3 slices (EN-EN −0.0488, VI-EN +0.0143, VI-VI +0.0272 vs ≥0.05). Measured cause: e5-small cosine compression 0.78–0.94 — template shape beat semantics (unrelated "<industry>, <N> employees" pair 0.9019 > canonical VI↔EN match 0.8316). Firmographics rescale degenerate (hi<lo).

User decision 18-08-26: **option B — pivot embedder to Gemini hosted embedding API** (vs park / vs raise-RSS+redesign).

## Supplement (cycle 2)

vc-plan-agent (opus) rewrote D-1 to `gemini-embedding-001` (task_type SEMANTIC_SIMILARITY replaces e5 prefixes; output_dimensionality pinned 768 on published MTEB plateau). Architecture carried verbatim: D-2 per-dimension pairs, D-3 shadow column + serve flag, D-4 recompute per sweep, D-5 affine rescale + recorded constants, EmbedderProtocol/StubEmbedder, 48-pair fixture + per-slice ≥0.05 bar (deliberately NOT renegotiated — if firmographics fails on a stronger model, suspect is the dimension's text composition, not the model).

SPEC ACs amended (user-approved via option B): AC-11 → API budget (zero new deps, call ceiling, timeout/retry); AC-9 → single-egress to Gemini only, PII posture = existing Gemini flows; AC-12 → house MOCK_EXTERNAL_APIS pattern; AC-6 → stub byte-deterministic, live path pins model name + constants, provider drift = named residual with re-probe recipe.

Docs-verified landmines now load-bearing plan content:
1. gemini-embedding-001 does NOT auto-normalize non-3072 dims — gemini_embed must L2-normalize; dedicated non-unit-seam test; silent skip turns cosine into unnormalized inner product with all gates green.
2. Docs self-contradict on param placement (top-level "(deprecated)" vs nested config vs snake_case) — EXECUTE-time-verify: first live call asserts len(values)==768, falls back through forms, records winner.

E1–E10 annotated still-binding / void-by-pivot. Item 0b′ cost-class needs-live-provider: explicit user key authorization required before the probe runs (option B was not spend authorization). Validate-contract marked stale with do-not-hand-to-EXECUTE banner.

## Next

Re-spawn vc-validate-agent (opus) from V1 against the pivoted plan; fresh contract + gate verdict pending. Probe 0b′ blocked on user key go-ahead (separate).
