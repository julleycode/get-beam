# PVL iteration 003 — icp-fit-semantic (post-pivot re-validate)

Date: 2026-08-18
Plan: icp-fit-semantic_PLAN_18-08-26.md
Cycle: 3 (re-validate verdict BLOCKED; supplement pending)

## Verdict (vc-validate-agent, V1–V7, fresh contract written)

`Gate: BLOCKED` — 2 FAIL / 7 CONCERN. Pivot itself coherent: 10-item verify list passed except the two FAILs; 16 carried tests present; zero-new-deps verified live; E1–E10 annotations complete; stale ONNX contract replaced wholesale (`generated-by: outer-pvl`, 2026-08-18).

## FAILs (both "all gates green, production broken" class)

- **F-1 sync/async seam**: `EmbedderProtocol.encode` declared sync; only real implementation must await async `gemini_embed` inside the aggregator's running event loop (`asyncio.run` raises). Every gate — including AC-4 flag-ON persistence — injects the sync StubEmbedder and passes. Resolution direction: hoist embedding into `_score_icp_fit_v2_for_site` (one awaited batch, pass text→vector map into the still-sync pure scorer) + new integration test driving a fake ASYNC embedder in the running loop.
- **F-2 unpinned embed timeout**: "copied in shape from `_post_generate`" inherits 120s × 3 attempts + backoff ≈ 366s per hung call; sweep processes ~25 sites strictly sequentially on a 60-minute interval that is also the freshness bound for `intent_score`/`avg_time_on_page` → provider hang ≈ 2.5h stall. Risks row's "cannot stall beyond the timeout" contradicted by arithmetic. Resolution: pin `_EMBED_TIMEOUT_S = 10.0`, `_EMBED_MAX_ATTEMPTS = 2`, backoff cap 1s, pinned-value test, worst-case wall-clock bound stated per-site and per-sweep.

## CONCERNs (7)

taskType honored unverified (embed same text under 2 taskTypes, assert differ) · fixture retains dead-ONNX header (prefix "query: ", SHAs, degenerate firmographics interval) · call-ceiling scope per-site vs per-run undefined · EMBED_MODEL_NAME/EMBED_DIM duplicate config values with no agreement gate · GeminiError folds untrusted provider message text · SPEC AC-9 prompt_safety clause needs recorded decision (embed text is raw; embedding endpoint follows no instructions) · both grep-gates match `__pycache__` (need `--include='*.py'`).

## Routing

BLOCKED → plan-supplement cycle (vc-plan-agent opus, sequential — gaps interdependent through F-1's signature change) → PVL re-run from V1. Supplement cycle count: 3 of 10 cap.

Separately pending (not blocking supplement): user authorization for 0b′ live key spend; Docker still down (measured during validate — container gates blocked-until-checked).
