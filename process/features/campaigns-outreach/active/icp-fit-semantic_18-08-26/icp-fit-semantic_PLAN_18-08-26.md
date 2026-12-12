---
name: plan:icp-fit-semantic
description: "COMPLEX plan for icp_fit v2 — semantic shadow scorer via the hosted Gemini embedding API (gemini-embedding-001, task_type SEMANTIC_SIMILARITY, output_dimensionality 768) after the local-ONNX approach was measured dead; new sibling module + nullable visitors.icp_fit_v2 column, two flags default OFF, v1 untouched. PIVOT-B applied 19-08-26."
date: 18-08-26
feature: campaigns-outreach
metadata:
  node_type: plan
  type: plan
  complexity: COMPLEX
---

# icp_fit v2 — Semantic Shadow Scorer — PLAN

**Date**: 18-08-26
**Status**: PLANNED — awaiting VALIDATE
**Complexity**: COMPLEX
**Feature**: campaigns-outreach

## Overview

**TL;DR.** Build a NEW pure module `apps/api/services/icp_fit_v2.py` that scores visitor↔ICP
similarity with embeddings from the **hosted Gemini embedding API**, write its output to a NEW
nullable `visitors.icp_fit_v2` column as a *shadow* score (v1 stays the served score everywhere),
behind two new flags both default OFF. `icp_fit.py` gets ZERO diff. One live re-probe gate (Item 0b′)
runs BEFORE any integration code: measure the per-slice semantic margin against the SAME
pre-committed 0.05 bar on the SAME 48-pair calibration fixture, now via real API calls.

> **PIVOT — USER-APPROVED (option B, 18-08-26). The local ONNX embedder is DEAD.**
> EXECUTE pass 1 halted at Item 0b with two independent measured failures (full record in
> §Execution Notes): **RSS 418.2 MB against the 300 MB cap** — the XLM-R 250k-entry tokenizer alone
> is ≈288 MB resident and is shared by every fallback rung, so the D-1 ladder could not help — and
> **the AC-5 margin failed on all three slices**, EN↔EN actually inverted (−0.0488), with template
> shape beating meaning (an unrelated firmographics pair at cosine 0.9019 vs 0.8316 for the canonical
> match). The user chose **option B: a hosted Gemini embedding API**.
>
> **What survives the pivot, unchanged:** the per-dimension pair design (D-2), the shadow column +
> reserved serve flag (D-3), recompute-per-sweep (D-4), the calibrated affine rescale (D-5), the
> `EmbedderProtocol` + `StubEmbedder` seam, and the 48-pair calibration fixture
> (`tests/unit/fixtures/icp_fit_v2_calibration.json` — **already on disk** from the halted pass, with
> disjoint derivation/assertion halves) together with its per-slice ≥0.05 margin bar. The margin bar
> is model-agnostic by construction; that is exactly why the fixture was built.
>
> **What dies:** `onnxruntime` / `numpy` / `tokenizers`, the model artifact, the Docker build stage,
> the image-size and RSS caps, every SHA-256 artifact-hash guard, and the e5 prefix convention.

- **Complexity:** COMPLEX (new outbound provider surface on a shared sweep, a migration, two flags,
  a calibrated rescale, and a live-provider probe gate).
- **SPEC:** `icp-fit-semantic_SPEC_18-08-26.md` (13 ACs — binding; AC-6/AC-9/AC-11/AC-12 amended by
  the same user-approved pivot).
- **Predecessor:** icp_fit v1 (`apps/api/services/icp_fit.py`), shipped in marketing-claims-gap.
- **Scope boundary:** this plan BUILDS the shadow scorer. It does NOT cut v2 over to being the
  served score. The cutover flag is declared here and used by nothing.

---

## Locked Decisions Inherited From INNOVATE

These are settled. Do not re-litigate during EXECUTE.

| ID | Decision |
|---|---|
| D-1 | **REPLACED by the user-approved pivot (option B, 18-08-26).** Model = **`gemini-embedding-001`** via the hosted Gemini embedding REST surface (`:embedContent` / `:batchEmbedContents`), same API key, same host and same transport family as `apps/api/services/gemini_client.py`. `task_type` = **`SEMANTIC_SIMILARITY`** — this REPLACES the e5 `query: ` / `passage: ` prefix convention entirely (mapping recorded in §Gemini Embedding API below). `output_dimensionality` = **768**, pinned. There is NO model artifact, NO SHA pin, NO fallback ladder of local models: the quality ladder is now `task_type` and `output_dimensionality` VARIANTS of the same hosted model. *(Superseded text, kept for archaeology: `intfloat/multilingual-e5-small` ONNX int8 — killed by the measured RSS and margin failures in §Execution Notes.)* |
| D-2 | **UNCHANGED.** Per-dimension embedding pairs on v1's exact field slice. Role: visitor `job_title + seniority_level` vs EACH `personas[].role`, take max (embedding analogue of `_best_overlap`). Firmographics: visitor `industry + company_size` vs `industries[] + size_band`. Geography: REUSE v1's pure `score_geography` via import. Same degradation rule + `MIN_SCORED_DIMENSIONS = 2`. NO PII-derived text, NO pages_visited, NO site summary/sells. |
| D-3 | **UNCHANGED.** Shadow score. New nullable `visitors.icp_fit_v2` Float. v1's `icp_fit` remains the served score in every read path. Second flag `icp_fit_v2_serve_enabled` (default OFF) is DECLARED only — reserved for a later cutover that is out of this plan's build scope. |
| D-4 | **UNCHANGED in intent, re-expressed for a hosted client.** Recompute per sweep. NO vector persistence. No client is constructed at import; the embedder is resolved on the first flag-ON scoring call. `get_embedder()` (formerly `try_get_session()`) returns `None` on unavailability → caller logs a non-PII event, skips the v2 pass, sweep continues. |
| D-5 | **UNCHANGED.** Per-dimension affine rescale `clamp((cos − lo) / (hi − lo)) × 100`, constants pinned in-module. **The guard changes:** the artifact-hash guard is void (there is no artifact); the pinned **model NAME + `output_dimensionality` string constants** plus the recorded 0b′ margin evidence are what tie the constants to a model. Constants are derived from the DERIVATION half of the 48-pair fixture only. 70/40 three-band vocabulary applies to the RESCALED score via a v2 analogue of `icp_fit_verdict` returning the SAME frozen strings. |

---

## Goals

1. A visitor whose profile *means* the same thing as the ICP scores meaningfully higher than an
   unrelated visitor, across VI↔EN (AC-5).
2. v1 is byte-for-byte untouched and its whole test set stays green (AC-1).
3. With both v2 flags OFF, product behavior is identical to today (AC-3).
4. With `icp_fit_v2_enabled` ON, scores are actually PERSISTED against real Postgres (AC-4) — the
   silent-no-op lesson is the reason this AC exists.
5. The API-call budget is bounded and enforced, not merely hoped for (AC-11).
6. The unit lane runs offline with no key and no network (AC-12).

## Non-Goals (restating SPEC Out Of Scope, plus this plan's own boundary)

- Any edit to `icp_fit.py` or `tests/unit/test_icp_fit.py`.
- Serving v2's score anywhere (detail endpoint, conviction copy, ranking, drafts). `icp_fit_v2` is
  written and read by tests only in this plan.
- Vector persistence, pgvector, torch/sentence-transformers, fine-tuning, per-visitor LLM calls.
- Backfilling historical scores. Touching the incremental aggregation branch.

---

## Touchpoints (file by file)

### New files

| Path | What it is |
|---|---|
| `apps/api/services/icp_fit_v2.py` | Pure scorer. Public: `IcpFitV2Estimate` (frozen), `collect_embed_texts()`, `estimate_icp_fit_v2()`, `icp_fit_v2_verdict()`, `VERDICT_BANDS` (re-exported from v1), `MIN_SCORED_DIMENSIONS`, `_WEIGHTS`, `RESCALE`, `EMBED_MODEL_NAME`, `EMBED_TASK_TYPE`, `EMBED_DIM`, `EmbedderProtocol`, `DictEmbedder`. **Fully SYNC and pure — it never awaits.** It receives an ALREADY-RESOLVED text→vector seam as a parameter (F-1 hoist); it never constructs one, never reads config, never touches the network. |
| `apps/api/services/icp_fit_v2_embedder.py` | IMPURE half — a **thin async client**, not a runtime host. Owns `GeminiEmbedder` (exposing **`async def embed(texts) -> list[list[float]]`**, delegating to `gemini_embed`), `StubEmbedder` (same async `embed`, deterministic sha256-seeded vectors), the mock-mode branch, the per-scheduler-RUN call-ceiling accounting, and `get_embedder() -> Embedder \| None`. May read `apps.api.config`. **Neither embedder implements `EmbedderProtocol`** — per the F-1 hoist the async transport lives entirely on this side of the seam and never crosses into the pure scorer. |
| `apps/api/migrations/versions/{rev}_add_visitors_icp_fit_v2.py` | Additive nullable Float column. |
| `tests/unit/test_icp_fit_v2.py` | TWO AST purity guards (one path-pinned to `icp_fit_v2.py`, one to `icp_fit_v2_embedder.py`), scorer behavior, verdict vocabulary, sparse-data None, stub interface, mock-mode scores, no-PII-in-logs, no-network, key-absent event, retry/timeout, batch ceiling, no-client-at-import, single-egress grep-gate. |
| `tests/unit/fixtures/icp_fit_v2_calibration.json` | **ALREADY ON DISK** (48 labeled EN+VI pairs, disjoint derivation/assertion halves). Item 0b′ REWRITES its recorded per-pair cosines and derived constants for the new model; the pair set and labels are NOT re-authored. |
| `tests/unit/test_icp_fit_v2_live_api.py` | The GATED **live-API leg** (`test_icp_fit_v2_semantic_quality`, `test_icp_fit_v2_determinism`). Skips only when `GEMINI_API_KEY` is genuinely absent; item 22's gate command fails on skip when it is being counted as evidence. |
| `tests/integration/test_icp_fit_v2_persistence.py` | Flag-OFF no-op (non-vacuous), DSAR export payload pin, flag-ON persists, unscorable-left-NULL, null-site-profile, candidate-never-read, erasure reachability (behavioral + structural), query-count bound, sweep-resilience with planted PII. |
| `tests/e2e_disposable/test_icp_fit_v2_migration.py` | Live upgrade→downgrade→upgrade round-trip of the new revision. |

### Modified files

| Path | Change | Risk |
|---|---|---|
| `apps/api/services/gemini_client.py` | NEW `gemini_embed(texts, *, task_type, output_dimensionality, model=None) -> list[list[float]]` plus its transport seam `_post_embed(body, model, *, path)`. House transport: async `httpx`, explicit timeout, bounded retry/backoff on timeouts + 5xx, fail-fast on 4xx, `GeminiError` on exhaustion. Batches via `:batchEmbedContents`. **L2-normalizes every returned vector** (mandatory — see §Gemini Embedding API). Mock branch at the top, mirroring `gemini_agent_loop`. Never raises text-bearing errors upward — logging is type-name-only. | Medium — shared AI transport hub, but purely additive: no existing function is edited |
| `apps/api/config.py` | NEW `# ─── ICP-fit v2 (semantic) ───` block declaring `icp_fit_v2_enabled: bool = False`, `icp_fit_v2_serve_enabled: bool = False`, `icp_fit_v2_embed_dim: int = 768`, `icp_fit_v2_embed_max_calls_per_sweep: int = 64` (per-RUN aggregate — see §Free-tier posture); plus `gemini_embedding_model: str = "gemini-embedding-001"` inside the existing Gemini block. All MUST be declared (`model_config` has `extra: "ignore"` — an undeclared env var is silently dropped and every flag test runs vacuously OFF). | Low |
| `apps/api/models/visitor.py` | Add `icp_fit_v2: Mapped[float \| None] = mapped_column(Float, nullable=True)` next to `icp_fit`. No index (nothing queries or orders by it in this plan). | Low |
| `apps/api/services/visitor_aggregator.py` | NEW `_score_icp_fit_v2_for_site()` sibling of `_score_icp_fit_for_site`, plus its call site in the `since is None` branch wrapped in its own best-effort try/except + rollback. `_score_icp_fit_for_site` itself gets ZERO diff. | Medium — shared sweep path |
| ~~`requirements.txt`~~ | **DROPPED BY THE PIVOT — zero new dependencies.** `httpx` is already a direct dependency; cosine over 768 floats at N≈107 is stdlib `math`. `git diff requirements.txt` MUST be empty (it is an Item 0a gate). | — |
| ~~`Dockerfile`~~ | **DROPPED BY THE PIVOT — no model artifact, no build stage, no `COPY`.** | — |

### Read-only (context, never edited)

`apps/api/services/icp_fit.py`, `tests/unit/test_icp_fit.py`,
`tests/integration/test_icp_fit_persistence.py`, `apps/api/services/graph_erasure.py`,
`apps/api/routers/visitors.py`.

---

## Public Contracts

| Contract | Shape | Stability |
|---|---|---|
| `collect_embed_texts(*, site_profile, job_title, seniority_level, industry, company_size) -> list[str]` | **NEW, required by the F-1 hoist.** Pure and sync. Returns every raw text this visitor↔ICP comparison will need embedded, de-duplicated, order-stable. The caller unions these across all of a site's visitors and issues ONE batched embed for the whole site. Geography is excluded (it delegates to v1's pure `score_geography`). | New. |
| `estimate_icp_fit_v2(*, embedder, site_profile, job_title, seniority_level, industry, company_size, country_code) -> IcpFitV2Estimate` | **SYNC — deliberately, and it stays sync (F-1 resolution).** Mirrors v1's sync `estimate_icp_fit` keyword signature (`icp_fit.py:297`) plus a leading `embedder`, which is a text→vector RESOLVER (normally a `DictEmbedder` over the caller's precomputed map), never a transport. Returns frozen dataclass `(score: int \| None, dimensions: tuple[tuple[str, float \| None], ...], scored_dimensions: int)`. **Raises `KeyError` if a text it needs is absent from the map** — a loud failure, never a silent 0. | New. Internal to the API process. |
| `DictEmbedder(vectors: dict[str, tuple[float, ...]])` | The only `EmbedderProtocol` implementation used on the production path. Pure, sync, no I/O: `encode(texts)` is a dict lookup. Lives in the PURE module. | New. |
| `icp_fit_v2_verdict(estimate) -> str \| None` | Returns a member of v1's `VERDICT_BANDS` or `None`. **The vocabulary is imported from `icp_fit.py`, never re-declared** — that is what makes AC-7 mechanically true rather than a promise. | Frozen copy contract. |
| `EmbedderProtocol.encode(texts: list[str]) -> list[list[float]]` | **SYNC, and it is a TEXT→VECTOR RESOLUTION seam ONLY — not a transport seam** (F-1 resolution). Returns **unit-normalized** vectors, same order as input, length `EMBED_DIM`. Satisfied by `DictEmbedder` (production path) and by `StubEmbedder`'s sync facade (unit tests). **Nothing that performs I/O may implement it**, which is exactly why a sync `encode` is now safe: the async `gemini_embed` is awaited by the CALLER before the scorer is ever entered. Normalization is the embedder/transport's job, never the scorer's. | New. |
| `GeminiEmbedder.embed(texts: list[str]) -> list[list[float]]` (**async**) | The transport-side seam. Awaited ONCE per site per sweep by `_score_icp_fit_v2_for_site`, which turns the result into the `dict[str, tuple[float, ...]]` map handed to `DictEmbedder`. It is NOT an `EmbedderProtocol` and is never passed into `estimate_icp_fit_v2`. This one-await-per-site shape is what makes AC-11's batching **structural** rather than incidental. | New. |
| `get_embedder() -> Embedder \| None` | **Renamed from `try_get_session()`** by the pivot (there is no session). Never raises. Returns `StubEmbedder` under mock mode, `GeminiEmbedder` when a key is present, and `None` when the flag is ON but no key is configured — the `None` branch emits the distinct event `icp_fit_v2_embedder_unavailable` and the sweep continues. | New. |
| `gemini_embed(texts, *, task_type, output_dimensionality, model=None) -> list[list[float]]` | NEW public function in `gemini_client.py`. Batched, retried, timed out, L2-normalized, mock-aware. Raises `GeminiError` (message carries NO input text) on exhaustion; the embedder catches it. | New. Internal. |
| `visitors.icp_fit_v2` (DB column) | Nullable Float, 0–100 or NULL. NOT exposed on `VisitorOut` or `VisitorDetailOut` in this plan. | Additive. No declared-schema API change (the DSAR export DOES gain a null key — see E1). |
| API responses | **UNCHANGED for every declared Pydantic schema.** No schema field is added anywhere. | The P0 lesson (`confidence_score` on the wrong schema class) is avoided by adding nothing. |

## Blast Radius

- **Files changed:** 4 modified + 8 new = **12** (was 14 pre-pivot; `requirements.txt` and `Dockerfile`
  drop out, the footprint script and the real-model test file are replaced by the live-API test file).
- **Packages:** `apps/api` only. Zero `apps/web` changes.
- **Risk classes present:** schema/migration (additive nullable column); **outbound third-party call on
  a shared periodic sweep** (new with the pivot — replaces the old deploy/runtime footprint class).
  **Not** auth, **not** billing, **not** public API contract.
- **Highest-risk surface:** `visitor_aggregator.py`. It is the shared periodic sweep. A raise here
  propagates to the scheduler's blanket `except` and would suppress IP→company resolution for the
  whole site — and the pivot ADDS a network call inside that sweep, so a provider hang is now a real
  failure mode. Mitigations: an explicit `httpx` timeout and bounded retry inside `gemini_embed`; a
  per-run call ceiling; the v2 pass wrapped in its OWN try/except + `await db.rollback()`,
  independent of v1's wrapper, invoked AFTER v1's pass so a v2 failure cannot affect v1.
- **Worst-case wall-clock the v2 pass can add (derived from the PINNED constants of step 1, F-2).**
  With `_EMBED_TIMEOUT_S = 10.0`, `_EMBED_MAX_ATTEMPTS = 2` and the backoff capped at 1 s, a fully
  hung provider costs **≤ 10 + 1 + 10 ≈ 21 s per embed call**. The F-1 hoist makes it **ONE call per
  site per sweep**, so the per-site worst case is **≈ 21 s** and the per-sweep worst case at N ≈ 25
  sites — the sweep processes sites **strictly sequentially, one open session at a time**
  (`jobs/scheduler.py:586–599`) — is **25 × 21 s ≈ 8 min 45 s**, i.e. **≈ 15 % of the 60-minute
  `aggregation_sweep_interval_minutes` staleness contract** (`config.py:1217`), in the pathological
  case where EVERY site hangs. Sweeps therefore cannot overlap or breach the freshness bound. For
  contrast, the INHERITED `_post_generate` defaults (`timeout=120.0`, `_MAX_ATTEMPTS = 3`, backoff
  `2 ** attempt`) would cost ≈ 366 s per hung call → ≈ 2.5 h per sweep, which is why step 1 pins its
  own constants instead of reusing the generate-path values.
- **Rollback:** flip `icp_fit_v2_enabled` to False (instant, no deploy needed if env-driven). The
  column is nullable and read by nothing, so it may be left in place. Full rollback = alembic
  downgrade one revision (round-trip proven by AC-13).

---

## Gemini Embedding API — Endpoint, Params, and What Was Verified

**Verified against the live Google docs on 19-08-26** (retrieved via the `r.jina.ai` text proxy —
disclosed retrieval channel; the content is primary Google documentation):

- `https://ai.google.dev/api/embeddings` — REST reference (endpoints, request/response bodies, `TaskType` enum, `EmbedContentConfig`).
- `https://ai.google.dev/gemini-api/docs/embeddings` — guide (MRL dimensions, normalization rule, model table).
- `https://ai.google.dev/gemini-api/docs/rate-limits` — rate-limit tiers.

### Endpoints (verbatim from the reference)

| Purpose | Method + URL |
|---|---|
| One text | `POST https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:embedContent` |
| Many texts (**the one we use**) | `POST https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:batchEmbedContents` |

Auth follows the house style already in `gemini_client._post_generate`: `params={"key": settings.gemini_api_key}`.
(The docs' curl examples use the `x-goog-api-key` header; both are accepted. Do not introduce a second idiom.)

### Request / response shapes (verbatim param names)

`batchEmbedContents` request body — **each entry must repeat the model**:

```
{"requests": [
  {"model": "models/gemini-embedding-001",
   "content": {"parts": [{"text": "<one text>"}]},
   "taskType": "SEMANTIC_SIMILARITY",
   "outputDimensionality": 768}
]}
```

Response: `{"embeddings": [{"values": [number, ...]}, ...], "usageMetadata": {...}}` — **"Output only.
The embeddings for each request, in the same order as provided in the batch request"** (verbatim).
`ContentEmbedding` JSON representation is `{"values": [number], "shape": [integer]}`.

### The one param-name ambiguity — EXECUTE-time-verify

The reference marks top-level `taskType` / `title` / `outputDimensionality` **"(deprecated)"** in favor
of a nested `config` object (`EmbedContentConfig`, JSON representation:
`{"title": string, "taskType": enum, "autoTruncate": boolean, "outputDimensionality": integer, ...}`),
yet the guide's own live curl examples still send them at the TOP level — and the
`gemini-embedding-2` example uses snake_case `"output_dimensionality"` there. The docs are internally
inconsistent, so **do not guess**:

> **EXECUTE-time-verify (Item 0b′, first live call):** send the top-level camelCase form above and
> assert `len(response["embeddings"][0]["values"]) == 768`. If the dimensionality is NOT honored
> (i.e. 3072 comes back), retry with the nested `{"config": {"taskType": ..., "outputDimensionality": ...}}`
> form, then with snake_case `"output_dimensionality"`. **Record the winning shape verbatim in the
> execution notes and pin it.** A silently-ignored `outputDimensionality` is not an error — it returns
> 3072-dim vectors and every downstream gate would still pass, which is exactly the class of silent
> defect this repo has been burned by twice.

### Pinned parameter decisions

| Param | Pinned value | Rationale |
|---|---|---|
| model | `gemini-embedding-001` | Stable name (not a floating alias). It is the text-only model that still supports `task_type`; `gemini-embedding-2` explicitly does **not** support `task_type` and its embedding space is incompatible. |
| `taskType` | `SEMANTIC_SIMILARITY` | Verbatim enum member: *"Specifies the given text will be used for STS."* Our use is symmetric concept-to-concept, which is precisely STS. **This is the direct replacement for the dead e5 `query: `/`passage: ` prefix convention** — the task type is sent as a request parameter, so NO prefix string is prepended to the text and no prefix constant exists in the module. |
| `outputDimensionality` | **768** | Docs recommend 768 / 1536 / 3072 and publish the quality plateau: MTEB mean 67.99 at 768 vs 68.17 at 1536 — a 0.18-point cost for 2× smaller payloads and 2× cheaper cosine. Confirmable/adjustable at Item 0b′ if the margin is thin; the ladder is `768 → 1536 → 3072`, then `task_type` variants. |

### Landmines (both verified, both binding)

1. **`gemini-embedding-001` does NOT auto-normalize non-3072 dimensions.** Verbatim: *"If you are
   using `gemini-embedding-001`, you must manually normalize non-3072 dimensions."* (Only
   `gemini-embedding-2` auto-normalizes truncated dims.) Therefore **`gemini_embed` MUST L2-normalize
   every returned vector** before handing it to the scorer, because `EmbedderProtocol` promises
   unit-normalized vectors and the scorer computes a bare dot product. Skipping this silently turns
   cosine into an unnormalized inner product — scores would still be produced, and every structural
   gate would still pass.
2. **Input token limit is 2,048 tokens for `gemini-embedding-001`** (vs 8,192 for
   `gemini-embedding-2`). Our texts are short structured fields (<100 chars), so this is comfortable —
   but the embedder must still not concatenate unbounded text into one input.

### Free-tier posture

The static rate-limit doc no longer publishes a per-tier RPM table (it defers to AI Studio); it only
publishes batch-enqueued-token ceilings (Gemini Embedding: 500,000 free / 5,000,000 Tier 1). **The
design must therefore NOT depend on a specific published RPM number.** Enforcement is the declared
call ceiling `icp_fit_v2_embed_max_calls_per_sweep` (default 20), plus batching.

**Ceiling scope — DECIDED, not left ambiguous (C-3 / E-C).** The ceiling is a **per-SCHEDULER-RUN
AGGREGATE**: one counter, reset at the start of each `_aggregation_sweep_job()` run, decremented by
every `gemini_embed` call made anywhere in that run, across ALL sites. The name
`icp_fit_v2_embed_max_calls_per_sweep` is therefore already correct and is NOT renamed.

Why this scope is safe here, when E-C warns that a per-run cap can silently under-cover sites: the
F-1 hoist makes the normal cost exactly **ONE call per site per run** (all of a site's texts are
unioned into one `batchEmbedContents` request, and `_EMBED_BATCH_SIZE = 100` covers a site's whole
text set at N ≈ 107 enrichment profiles). So the normal run cost is **N_sites calls ≈ 25**, and the
default of 20 would clip the tail. **The default is therefore raised to `64`** — comfortably above
N_sites with headroom for multi-batch sites, while still bounding a runaway. Worst-case daily volume
is **64 calls/run × 24 runs/day = 1,536 calls/day**, well inside the free tier's token ceiling for
texts of < 100 characters.

Under-coverage is made LOUD rather than silent: when the ceiling is hit, the embedder emits
`icp_fit_v2_embed_ceiling_reached` with the count of sites left unscored, and the remaining sites are
left NULL (never 0). `test_icp_fit_v2_embed_batch_ceiling` pins the scope by driving **TWO sites** in
one test and asserting the counter is aggregate across both, not per-site.

### Accepted failure modes

- A provider outage or 429 during a sweep = the v2 pass logs `icp_fit_v2_embed_failed` (type name
  only) and skips; v1 and the rest of the sweep are unaffected. **No retry storm** — the retry budget
  is bounded inside `gemini_embed` and the call ceiling bounds the sweep.
- The embed text leaves the server. This is a deliberate, user-approved change to the SPEC's original
  "nothing leaves the server" stance; the amended AC-9 states the exact posture and the field list.

---

## Implementation Checklist

Fail-fast gates first. Item 0a and 0b′ run BEFORE any integration code. **Renumbered by the
pivot (PVL cycle 2):** the gates are `0a` and `0b′`, then steps 1–23. Read every "item N" reference
in this plan — including in the Acceptance-Criteria, Verification-Evidence and Risks tables — as a
STEP number in THIS numbering (E9's still-binding half). A 0b′ failure ladders within the recorded
quality ladder (`output_dimensionality`, then `task_type` variants) and then STOPS to the user; it
never improvises, and there is no local-model fallback ladder any more.

### Item 0 — Fail-fast feasibility gates

**0a. Assert zero new dependencies. → AC-11**
   - The pivot removed the entire footprint question. This item is now a trivial three-part assertion,
     not a measurement:
     1. `git diff requirements.txt` produces **no output** (no `onnxruntime`, no `numpy`, no `tokenizers`).
     2. `git diff Dockerfile` produces **no output** (no build stage, no model `COPY`).
     3. No model file exists anywhere in the repo or the image; nothing loads at import.
   - **The 280 MB linux/amd64 ledger from EXECUTE pass 1 is retained in §Execution Notes as a
     historical record, and the ONNX path is formally marked DEAD there.** Do not re-run it.
   - **Gate:** all three diffs empty → proceed. Any non-empty diff means dependency scope crept back
     in and is a STOP.

**0b′. LIVE re-probe: fetch real embeddings and re-run the AC-5 margin gate. → AC-5, AC-6, AC-7, AC-11**
   - **cost-class: `needs-live-provider`.** This is a billed/live third-party call. The user chose
     option B *knowing* this, but choosing the approach is NOT the same as authorizing the run:
     **explicit user confirmation that the `GEMINI_API_KEY` may be used for this probe is required
     before 0b′ executes.** Under /goal, do NOT auto-grant — surface the request.
   - **Volume:** the fixture is 48 pairs = 96 texts. At `batchEmbedContents` that is **≤ 2 batched
     calls**, plus a small number of repeat calls to record the determinism constants and to resolve
     the param-shape ambiguity — **≈ 4–6 API calls total.** Nowhere near any plausible rate limit.
   - **REUSE the existing fixture. Do NOT re-author it.**
     `tests/unit/fixtures/icp_fit_v2_calibration.json` is already on disk from the halted pass with
     48 labeled pairs spanning EN↔EN, VI↔EN and VI↔VI, labeled `match` / `near` / `unrelated`,
     including the SPEC's canonical case ("phần mềm kế toán" ↔ "accounting SaaS") and the
     bakery/unrelated counter-case. **The DISJOINT derivation/assertion split is already recorded and
     is preserved verbatim** — deriving the constants from the same pairs that later "prove" the
     margin remains a self-licking gate. 0b′ rewrites the recorded per-pair cosines, the derived
     constants, **and the fixture's HEADER block**.
   - **REPLACE the fixture's dead-ONNX header, not only its cosines (C-2 / E-B).** The file on disk
     still declares `"model_revision"`, `"model_sha256"`, `"tokenizer_sha256"` and `"prefix": "query: "`
     (verified present at contract time), plus a **degenerate** `"rescale": {"firmographics":
     [0.9194, 0.8141]}` (`hi < lo`). All of it describes the DEAD local-ONNX model and would otherwise
     silently outlive it. At 0b′: **DELETE** `model_revision`, `model_sha256`, `tokenizer_sha256` and
     `prefix`; **WRITE IN THEIR PLACE** `model_name` (`gemini-embedding-001`), `task_type`
     (`SEMANTIC_SIMILARITY`), `output_dimensionality` (the confirmed value), and `body_shape` (the
     winning `batchEmbedContents` form recorded verbatim); and **overwrite** the `rescale` block with
     the newly derived, non-degenerate intervals. The 48 pairs, their `text_a`/`text_b`, their labels,
     their `split` assignment and `margin_bar: 0.05` are **NOT re-authored**.
   - The live leg (step 21) then **asserts the fixture header equals the module's pinned constants** —
     `header["model_name"] == EMBED_MODEL_NAME`, `header["task_type"] == EMBED_TASK_TYPE`,
     `header["output_dimensionality"] == EMBED_DIM` — so the fixture and the module can never drift
     apart silently.
   - **Resolve the param-shape ambiguity on the FIRST call** and assert `len(values) == 768`
     (see §Gemini Embedding API "EXECUTE-time-verify"). Record the winning body shape verbatim.
   - **Immediately after the shape resolves, prove `taskType` is HONORED, not silently ignored (C-1 /
     E-A).** `outputDimensionality` has an observable signature (`len(values)`); `taskType` has none,
     and the reference marks BOTH deprecated in the same breath — so a silently-dropped `taskType`
     would leave `EMBED_TASK_TYPE` a pinned string with no effect, and every downstream gate would
     still pass. Embed **ONE fixed text twice** under two DIFFERENT task types
     (`SEMANTIC_SIMILARITY` and `CLASSIFICATION`) with everything else identical, and **assert the two
     returned vectors DIFFER** (compare element-wise, or assert cosine < 0.9999). ≈2 extra calls,
     inside the ≈4–6 budget. If they are IDENTICAL, `taskType` is being dropped: record that fact in
     the execution notes, and quality-ladder rung (b) (`task_type` variants) is **NOT available** —
     do not attempt it.
   - Compute raw cosines for every pair with `task_type=SEMANTIC_SIMILARITY` and the **L2-normalized**
     vectors. **No prefix string is prepended** — the task type replaces the e5 prefix convention.
   - **PRE-COMMITTED pass bar — UNCHANGED from the original plan, deliberately not renegotiated after
     the previous failure:**
     `min(cosine over matched assertion pairs) − max(cosine over unrelated assertion pairs) ≥ 0.05`
     reported **separately for each of the three slices — EN↔EN, VI↔EN, VI↔VI — and EVERY slice must
     pass independently.** A pooled/average margin does not satisfy this bar.
   - Record min / median / max cosine per label class per slice (the same table shape as the failed
     pass, so the two models are directly comparable).
   - **E2 band-sanity check (carried forward, still binding):** after the affine rescale, assert over
     the ASSERTION half that a `match` pair lands in `strong ICP fit` and an `unrelated` pair in
     `weak ICP fit`. A raw-cosine margin alone does not prove the bands; this is the check that caught
     the degenerate inverted interval last time.
   - **E7 rescale derivation (carried forward):** derive the per-dimension `(lo, hi)` constants from
     the **DERIVATION half only** and record them. A `hi < lo` interval is a hard FAIL, not something
     to clamp around.
   - Record per-pair scores into the fixture file so the live-API determinism leg has cross-process
     constants to compare against (a SEPARATE process wrote them, so equality is cross-process by
     construction).
   - **RSS spot-measure: DROPPED.** Nothing is resident — there is no model, no tokenizer, no session.
   - **Gate:** all three slices clear the bar AND the band check passes → proceed. **Any slice fails →
     STOP and surface to the user.** The quality ladder is now, in order:
     (a) `output_dimensionality` 768 → 1536 → 3072;
     (b) `task_type` variants (`RETRIEVAL_QUERY` / `RETRIEVAL_DOCUMENT` asymmetric pairing, or
         `CLASSIFICATION`);
     (c) park the feature.
     Re-running (a) or (b) is cheap and permitted within the granted key authorization; (c) is a user
     decision. **Note the firmographics diagnosis from the failed pass carries forward as a live
     hypothesis, not a settled fact:** last time both sides shared a `"<industry>, <N> employees"`
     template and shape beat meaning. If firmographics fails again on a much stronger model, the
     dimension's TEXT COMPOSITION is the suspect, not the model — surface that to the user rather
     than laddering further.

### Item 1 — Transport + scorer modules (offline, no infra)

1. Add `gemini_embed()` and its `_post_embed()` transport seam to
   `apps/api/services/gemini_client.py`. → AC-9, AC-11, AC-12
   - Signature: `async def gemini_embed(texts: list[str], *, task_type: str, output_dimensionality: int, model: str | None = None) -> list[list[float]]`.
   - **Mock branch FIRST**, mirroring `gemini_agent_loop` (`gemini_client.py:352`): when
     `settings.mock_external_apis` is true, return deterministic **`hashlib.sha256`-seeded** stub
     vectors of length `output_dimensionality`, L2-normalized. **NEVER the builtin `hash()`** — it is
     randomized per process by `PYTHONHASHSEED` and would make the stub non-deterministic across runs.
   - House transport SHAPE copied from `_post_generate`, but with its own **PINNED** budget — the
     generate-path values are deliberately NOT inherited (F-2): async `httpx` with
     `timeout=_EMBED_TIMEOUT_S`, `params={"key": settings.gemini_api_key}`, retry transient
     `httpx.TimeoutException` / `TransportError` / 5xx with exponential backoff, fail fast on 4xx
     (incl. 429), raise `GeminiError` on exhaustion.
   - **PIN these three module constants in `gemini_client.py`, beside the embed function
     (F-2 resolution):**
     ```
     _EMBED_TIMEOUT_S = 10.0      # NOT the 120.0 of the generate path
     _EMBED_MAX_ATTEMPTS = 2      # NOT the shared _MAX_ATTEMPTS = 3
     _EMBED_BACKOFF_CAP_S = 1.0   # backoff = min(2 ** attempt, _EMBED_BACKOFF_CAP_S)
     ```
     They are SEPARATE constants, not a reuse of `_MAX_ATTEMPTS` — the generate path's 120 s × 3 +
     `2 ** attempt` backoff (`gemini_client.py:32, 61, 68`) is ≈366 s per hung call, which on a
     strictly-sequential 25-site sweep (`jobs/scheduler.py:586–599`) against a 60-minute interval
     (`config.py:1217`) would stall ≈2.5 h and break the documented staleness bound. The pinned
     values bound one hung call at **≈21 s** and one whole sweep at **≈8 min 45 s** (derivation in
     §Blast Radius). Changing any of them requires re-deriving that bound in §Blast Radius and §Risks.
   - **Gate for the pins:** `test_icp_fit_v2_embed_timeout_is_pinned` imports the three constants and
     asserts `_EMBED_TIMEOUT_S == 10.0`, `_EMBED_MAX_ATTEMPTS == 2`, `_EMBED_BACKOFF_CAP_S <= 1.0`,
     AND asserts the client is CONSTRUCTED with `_EMBED_TIMEOUT_S` and that attempts stop at
     `_EMBED_MAX_ATTEMPTS`. A silent revert to the 120 × 3 house defaults fails it.
   - **`GeminiError` message containment (C-5 / E-E) — status code + FIXED reason string ONLY.**
     `_post_generate` folds `resp.json()["error"]["message"]` (falling back to `resp.text[:200]`) into
     the raised message (`gemini_client.py:74–86`). That provider string is UNTRUSTED and a provider
     MAY echo the offending request body back. `gemini_embed` therefore **must NOT interpolate the
     provider body, `error.message`, or `resp.text` into any raised or logged string** — raise
     `GeminiError(f"gemini embed failed: HTTP {status}")` and nothing more. Type-name-only logging in
     the v2 modules is the SECOND layer, not the first.
   - Batch: chunk `texts` into `:batchEmbedContents` requests (module constant `_EMBED_BATCH_SIZE = 100`);
     one text stays on `:embedContent`. Preserve input order (the API guarantees it; assert length).
   - **L2-normalize every returned vector** (the `gemini-embedding-001` non-3072 landmine).
   - `_post_embed` exists as a separate function purely so tests can patch the transport seam — the
     established house idiom (`tests/unit/test_gemini_agent_loop.py` patches `_post_generate`).
2. Create `apps/api/services/icp_fit_v2_embedder.py`: `GeminiEmbedder` (**`async def embed(texts)`**,
   delegating to `gemini_embed`), `StubEmbedder`, the per-RUN call-ceiling accounting, and
   `get_embedder()`. → AC-12, AC-9, AC-11
   - **The async seam stops HERE (F-1).** `GeminiEmbedder` exposes `async def embed(texts:
     list[str]) -> list[list[float]]` and does **NOT** implement `EmbedderProtocol`. Nothing in this
     module is ever passed into `estimate_icp_fit_v2`; the caller awaits `embed()` and builds the
     text→vector map itself (step 14). `StubEmbedder` exposes the SAME `async def embed` so the
     integration flag-ON path and the production path have identical shape, plus a sync `encode`
     facade for the pure-unit tests.
   - **`get_embedder()` replaces `try_get_session()`.** Resolution order, and it never raises:
     `settings.mock_external_apis` → `StubEmbedder`;
     else `settings.gemini_api_key` present → `GeminiEmbedder`;
     else → **`None`** plus a distinct warning event **`icp_fit_v2_embedder_unavailable`** (this
     REPLACES the void artifact-hash-mismatch event) → the caller skips the v2 pass, sweep continues.
   - **The ceiling — scope is PER-SCHEDULER-RUN AGGREGATE, decided, not ambiguous (C-3 / E-C).** ONE
     counter per `_aggregation_sweep_job()` run, reset at run start, decremented by every
     `gemini_embed` call across ALL sites in that run. Past
     `settings.icp_fit_v2_embed_max_calls_per_sweep` the embedder refuses, emits
     `icp_fit_v2_embed_ceiling_reached` (counts only — sites attempted, sites left unscored) and
     returns no further vectors rather than looping. Sites past the ceiling are left **NULL, never
     0**. Because the F-1 hoist makes the normal cost exactly **one call per site per run**, the
     normal run is ≈ N_sites ≈ 25 calls; the default is therefore **`64`, not 20** (a 20-default
     would deterministically clip the same tail sites every run by iteration order — the silent
     under-coverage class E-C warns about). **Worst-case daily volume: 64 × 24 = 1,536 calls/day.**
     Full rationale and the loudness argument: §Free-tier posture.
   - A `GeminiError` from `gemini_embed` is caught here and surfaced as `icp_fit_v2_embed_failed`
     with `error=type(exc).__name__` ONLY.
   - This module is the ONLY one of the two that may read `apps.api.config`.
3. Create `apps/api/services/icp_fit_v2.py`: import `VERDICT_BANDS` and `score_geography` from
   `icp_fit.py` (pure-function reuse per D-2); define `EMBED_MODEL_NAME = "gemini-embedding-001"`,
   `EMBED_TASK_TYPE = "SEMANTIC_SIMILARITY"`, `EMBED_DIM`, the per-dimension `RESCALE` table from
   0b′, `_WEIGHTS` (same 0.5/0.3/0.2), `MIN_SCORED_DIMENSIONS = 2`, frozen `IcpFitV2Estimate`.
   **No prefix constants** (the task type replaced them) and **no SHA-256 constants** (there is no
   artifact). → AC-7, AC-8
   - **Do NOT import v1's `normalize` for embed text.** `normalize`'s `[^a-z0-9]+` tokenizer
     (`icp_fit.py:85`) shreds Vietnamese diacritics — "phần mềm kế toán" degrades into fragments and
     the whole cross-lingual premise dies silently. Embed text is the **raw** field text, diacritics
     intact. `normalize` has **no remaining purpose in v2** and is NOT imported at all.
   - **RECORDED DECISION — embed text is sent RAW; `prompt_safety` is deliberately NOT applied
     (C-6 / E-F, resolving SPEC AC-9's `clean_text` / `wrap_untrusted` clause).** The house rule that
     visitor-derived text must pass `clean_text` / `wrap_untrusted` exists because that text lands in
     a PROMPT, where an instruction can be obeyed. **An embedding endpoint executes no instructions —
     it returns a fixed-length vector and cannot be steered — so the prompt-injection surface here is
     zero by construction.** Applying `clean_text` would additionally be actively harmful: it strips
     `<>` and would silently mutate the exact text the calibration constants were derived from,
     breaking cross-process determinism (AC-6) for no security gain. Injection defense stays where it
     is live: `test_icp_fit_v2_adversarial_injection` proves hostile persona text never reaches the
     verdict output, and no v2 text ever enters a generation prompt.
     **Write this decision, in these terms, into `icp_fit_v2.py`'s MODULE DOCSTRING** so the next
     reader cannot mistake the omission for an oversight, and restate it in the phase report.
     *(No SPEC edit is required — AC-9's clause says the conventions "apply to any embed text that
     could carry hostile content"; this decision records that the hostile-content vector does not
     exist for an embedding endpoint. The decision is plan-recorded, per E-F.)*
4. Implement `_score_role_semantic` (max cosine over `personas[].role`, embedding analogue of
   `_best_overlap`) and `_score_firmographics_semantic` (visitor `industry + company_size` vs
   `industries[] + size_band`). Geography delegates to the imported v1 `score_geography` unchanged.
   Empty `personas[]` or empty `industries[]` ⇒ that dimension is `None` (not 0.0). → AC-5, AC-8
5. Implement the D-5 affine rescale `clamp((cos − lo)/(hi − lo)) × 100` per dimension. **The
   artifact-hash guard is VOID and is not implemented** — there is no artifact to hash. Its role is
   taken by the pinned `EMBED_MODEL_NAME` / `EMBED_TASK_TYPE` / `EMBED_DIM` constants plus the
   recorded 0b′ evidence; provider-side drift behind the stable model name is the named residual in
   amended AC-6, with the re-probe recipe written there. → AC-6
6. Implement `collect_embed_texts()` and `estimate_icp_fit_v2()`, **both SYNC (F-1 hoist)**.
   `collect_embed_texts` returns the de-duplicated, order-stable list of raw texts this visitor↔ICP
   comparison needs (role sides + firmographics sides; geography excluded — it delegates to v1's pure
   `score_geography`). `estimate_icp_fit_v2` takes an `EmbedderProtocol` that is a pure RESOLVER —
   normally `DictEmbedder(vectors)` built by the caller from one awaited batch — and applies v1's
   exact degradation rule (a `None` dimension drops out of BOTH numerator and denominator) plus the
   `< MIN_SCORED_DIMENSIONS → None` floor. A text missing from the map raises `KeyError` — loud, never
   a silent 0. **The scorer contains no `await`, no `asyncio`, and no transport import**, which is
   what AST purity guard #1 mechanically enforces. → AC-8
7. Implement `icp_fit_v2_verdict` returning ONLY imported `VERDICT_BANDS` members, applying 70/40 to
   the rescaled score. → AC-7
8. Add the no-PII exception wrapper: every `except` inside both v2 modules AND inside `gemini_embed`
   logs `error=type(exc).__name__` and structural counts ONLY — NEVER `str(exc)`, because provider
   and transport exception messages frequently echo the offending request payload. This is a
   deliberate divergence from v1's `error=str(exc)` at the aggregator call site. → AC-9
9. Write `tests/unit/test_icp_fit_v2.py`:
   - **AST purity guard #1**, path-pinned to `icp_fit_v2.py` ONLY. Forbid: `apps.api.models`,
     `sqlalchemy`, `apps.api.database`, `httpx`, `requests`, `socket`, `urllib`,
     `apps.api.services.gemini_client`, `apps.api.config`. ALLOW: stdlib and
     `apps.api.services.icp_fit`. (`numpy` / `onnxruntime` / `tokenizers` are no longer in the ALLOW
     list — they are not dependencies.) → AC-1
   - **AST purity guard #2**, path-pinned to `icp_fit_v2_embedder.py`. Forbid `apps.api.models`,
     `apps.api.database`, `sqlalchemy` — the embedder needs none of them, and without this guard
     nothing structurally prevents a future edit from persisting PII-derived vectors from the impure
     half. **`httpx` is NOT forbidden here** by the pivot… but it is not needed either: the embedder
     delegates transport to `gemini_client`. Forbid direct `httpx` in the EMBEDDER too, so that the
     single-egress property below is structural. → AC-10
   - **Single-egress grep-gate (REPLACES the dead `from_pretrained` guard):** the literal
     `generativelanguage.googleapis.com` appears ONLY in `apps/api/services/gemini_client.py` —
     `grep -rn --include='*.py' "generativelanguage.googleapis.com" apps/` lists no other source file.
     **`--include='*.py'` is MANDATORY (C-7 / E-G)** — the bare form matches
     `apps/api/services/__pycache__/gemini_client.cpython-311.pyc` and prints `Binary file … matches`,
     making the gate either noisy or, read strictly, a false failure. → AC-9
   - `test_icp_fit_v2_verdict_vocabulary` (exact frozen 3-string set). → AC-7
   - `test_icp_fit_v2_insufficient_data_none` (NULL-heavy fixtures). → AC-8
   - `test_icp_fit_v2_empty_persona_list_dimension_none` — `personas: []` and `industries: []` each
     yield a `None` dimension, never 0.0. → AC-8
   - `test_icp_fit_v2_stub_interface` (full scoring path with `StubEmbedder`, no key, no network). → AC-12
   - `test_icp_fit_v2_mock_mode_scores` — `mock_external_apis=True` and NO key: assert scores are
     non-`None` and deterministic across two calls. → AC-12
   - `test_icp_fit_v2_stub_determinism_across_processes` — the stub vector for a fixed string equals a
     recorded constant, proving the `sha256` seeding (a `hash()`-seeded stub fails this). → AC-6
   - `test_icp_fit_v2_raw_vietnamese_text_reaches_encoder` — inject a spy embedder and assert the
     EXACT string `"phần mềm kế toán"` (diacritics intact, **no prefix**) is what reaches `encode()`.
     This is the only mechanical guard against re-introducing `normalize`. → AC-5
   - **NEW `test_icp_fit_v2_embedder_unavailable_event`** — flag ON, mock mode OFF, `gemini_api_key`
     empty: `get_embedder()` returns `None` AND the captured structlog events contain
     `icp_fit_v2_embedder_unavailable` (non-vacuous: assert the event fired, not merely that nothing
     crashed). → AC-9
   - **NEW `test_icp_fit_v2_embed_retry_and_timeout`** — patch the `_post_embed` transport seam (house
     idiom from `tests/unit/test_gemini_agent_loop.py`, which patches `_post_generate`; the repo has
     no `respx`/`httpx_mock` and none is introduced). Assert: a scripted `httpx.TimeoutException`
     followed by a success returns vectors; `_EMBED_MAX_ATTEMPTS` consecutive transport failures raise
     `GeminiError`; a 4xx does NOT retry. **PII containment leg (C-5 / E-E):** script a **4xx whose
     JSON body contains a PLANTED PII string** (e.g. `{"error": {"message": "invalid input:
     jane@example.com phần mềm kế toán"}}`) and assert that string appears **NEITHER in the raised
     `GeminiError`'s text NOR in any captured structlog event** — proving `gemini_embed` never folds
     the provider body into its message. → AC-11, AC-9
   - **NEW `test_icp_fit_v2_embed_batch_ceiling`** — with `icp_fit_v2_embed_max_calls_per_sweep`
     monkeypatched low, **drive TWO sites through one run** and assert the counter is the
     PER-RUN AGGREGATE across both (not per-site): the embedder stops at the ceiling, emits
     `icp_fit_v2_embed_ceiling_reached`, and makes no further seam calls. This is what pins the
     C-3 scope decision mechanically. → AC-11
   - **NEW `test_icp_fit_v2_embed_timeout_is_pinned`** (F-2) — import `_EMBED_TIMEOUT_S`,
     `_EMBED_MAX_ATTEMPTS`, `_EMBED_BACKOFF_CAP_S` from `gemini_client` and assert `== 10.0`, `== 2`,
     `<= 1.0`; assert the `httpx` client is constructed with `_EMBED_TIMEOUT_S` (capture the
     constructor kwarg) and that a permanently-failing seam stops after exactly `_EMBED_MAX_ATTEMPTS`
     attempts. **A revert to the generate path's 120 s × 3 fails this test** — that is its entire
     purpose. → AC-11
   - **NEW `test_icp_fit_v2_pinned_constants_match_config`** (C-4 / E-D) — assert
     `EMBED_MODEL_NAME == settings.gemini_embedding_model` and
     `EMBED_DIM == settings.icp_fit_v2_embed_dim`. The module constants and the config values are two
     sources of truth for the same facts, and the config values are what actually drive the request;
     without this a config override silently embeds at a dimensionality the rescale constants were
     never derived at. → AC-6
   - **NEW `test_icp_fit_v2_embed_vectors_are_unit_normalized`** — scripted seam response of
     deliberately NON-unit vectors; assert `gemini_embed` returns vectors with L2 norm ≈ 1.0. This is
     the guard for the `gemini-embedding-001` non-3072 normalization landmine. → AC-5
   - **NEW `test_icp_fit_v2_no_client_at_import`** (renamed from `no_session_at_import`, E3 carried
     forward) — import both v2 modules in a fresh interpreter and assert no `httpx` client and no
     embedder instance was constructed. → AC-11
   - `test_icp_fit_v2_no_pii_logs` (structlog capture; assert no fixture profile substring appears in
     any emitted event). → AC-9
   - `test_icp_fit_v2_no_network` (monkeypatch `socket.socket` to raise; a full **stub-embedder**
     scoring run still succeeds — this proves the stub path is socket-free, and no more than that). → AC-9
   - `test_icp_fit_v2_adversarial_injection` — v1's precedent: persona text containing
     prompt-injection / markup never reaches the verdict output. → AC-7
   - `test_icp_fit_v2_flag_default_off` (settings default is `False` for BOTH flags). → AC-2
   - **DROPPED by the pivot:** `test_icp_fit_v2_artifact_hash_mismatch_is_loud` (no artifact to
     corrupt), the real-embedder socket-raise test (a real embed call REQUIRES a socket — the
     assertion is now nonsensical), and every tokenizer/model SHA constant test.
10. **Gate:** `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` green, and the v1 file's diff is
    empty: `git diff --stat apps/api/services/icp_fit.py` produces no output. → AC-1

### Item 2 — Config, column, aggregator hook, migration

11. Add the `# ─── ICP-fit v2 (semantic) ───` block to `config.py` per house convention (mirroring the
    existing `# ─── ICP-fit scoring ───` block at `config.py:1438`): a header comment explaining what
    the flag gates, an explicit statement that flag-OFF behavior is byte-identical, the
    `extra: "ignore"` note, and ALL of:
    - `icp_fit_v2_enabled: bool = False`
    - `icp_fit_v2_serve_enabled: bool = False` — state in the comment that it is reserved for a later
      cutover and is currently read by nothing
    - `icp_fit_v2_embed_dim: int = 768` — must equal the value 0b′ validated
    - `icp_fit_v2_embed_max_calls_per_sweep: int = 64` — **per-SCHEDULER-RUN AGGREGATE**, not
      per-site (C-3 decision). State the scope in the comment. 64 sits above N_sites ≈ 25 with
      headroom for multi-batch sites; worst-case daily volume 64 × 24 = 1,536 calls
    Additionally add `gemini_embedding_model: str = "gemini-embedding-001"` inside the EXISTING
    Gemini block (`config.py:148–158`), next to `gemini_model`. → AC-2, AC-11
12. Add `icp_fit_v2` to `apps/api/models/visitor.py` with a comment mirroring v1's (written only by
    the full-recompute branch; NULL means unscored, never 0). → AC-13
13. Re-derive the alembic head live and write the migration:
    - Head measured at plan time (18-08-26): **`c5a91f3e07d4`**. Prod lags at `b7e3c9a4f215`.
    - **Re-derive at EXECUTE** — concurrent programs move heads. Command (DATABASE_URL pinned
      inline; the repo `.env` points at Supabase PROD):
      `DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5433/postgres .venv/bin/python3.11 -m alembic -c apps/api/alembic.ini heads`
    - One additive `op.add_column("visitors", sa.Column("icp_fit_v2", sa.Float(), nullable=True))`,
      downgrade drops it. No index, no backfill, no data migration. → AC-13
14. Add `async def _score_icp_fit_v2_for_site(db, site_id)` to `visitor_aggregator.py`, structurally
    mirroring `_score_icp_fit_for_site`. **This function OWNS the entire async half of the design
    (F-1 hoist)** — it is the only place an embed is awaited:
    - Early-return when `not settings.icp_fit_v2_enabled`.
    - `embedder = get_embedder()`; early-return on `None` after the non-PII
      `icp_fit_v2_embedder_unavailable` log.
    - **Collect → ONE await → map → sync scoring, in that exact order:**
      1. after the 3 reads, call `collect_embed_texts(...)` for every visitor of the site and union
         the results into ONE de-duplicated, order-stable `list[str]` (the ICP side's persona/industry
         texts are shared across all visitors, so the union is far smaller than N_visitors × k);
      2. `vectors = await embedder.embed(texts)` — **exactly ONE awaited batched call per site per
         sweep**, which is what makes AC-11's batching structural and makes the per-run call ceiling
         trivially countable (one call per site);
      3. build `mapping = dict(zip(texts, map(tuple, vectors)))` and assert `len(vectors) ==
         len(texts)` (the API guarantees order; assert it anyway);
      4. call the **SYNC** `estimate_icp_fit_v2(embedder=DictEmbedder(mapping), ...)` per visitor —
         no `await`, no loop re-entry, no `asyncio.run`.
      A `GeminiError`/ceiling refusal at step 2 skips the whole site's v2 pass (log + return); it
      never leaves a half-scored site.
    - **Why this shape and not an async `encode` (F-1):** the scorer is invoked from inside the
      aggregator's ALREADY-RUNNING event loop (`visitor_aggregator.py:585` is `async def`), so a sync
      `encode` that tried to await would need `asyncio.run()` / `loop.run_until_complete()` and would
      raise `RuntimeError: this event loop is already running` — **flag-ON in production only**, while
      every `StubEmbedder`-injected gate stayed green. Hoisting the await into this async caller keeps
      the scorer sync AND pure, and makes the failure impossible rather than merely tested-for.
    - The SAME 3 reads (site_profile, enrichment rows, visitor rows) — 3 reads + 1 write, bounded and
      independent of visitor count. **These 3 reads are deliberately DUPLICATED from v1's pass, not
      shared:** sharing would require editing `_score_icp_fit_for_site`, which violates AC-1's
      zero-diff guarantee. With both flags ON the cost is 6 bounded reads + 2 writes per site per
      sweep — accepted at N ≈ 25 sites.
    - Read `site_profile` ONLY — **never** `site_profile_candidate` (the unreviewed draft), mirroring
      v1's guarantee. Pinned by `test_icp_fit_v2_candidate_profile_is_never_read`.
    - Write with Core `executemany` against `Visitor.__table__` and `bindparam`, setting
      `icp_fit_v2`. **NEVER `update(Visitor)` on the ORM entity** — that path raises every time and
      the try/except swallows it into a silent no-op (the documented v1 defect). → AC-4
    - Skip `estimate.score is None` visitors (leave NULL, never 0). → AC-8
15. Call it in the `since is None` branch, immediately AFTER the existing v1 pass, in its OWN
    `try/except` with `await db.rollback()` and a non-PII `logger.warning("icp_fit_v2_pass_failed",
    site_id=..., error=type(exc).__name__)`. The v1 call site is not edited. → AC-1, AC-3
16. **DROPPED BY THE PIVOT.** *(Was: pin `onnxruntime` / `tokenizers` / `numpy<2.5` in
    `requirements.txt` and add the Dockerfile fetch stage.)* There is nothing to pin and nothing to
    copy. The replacement obligation is the **negative** gate in Item 0a: `git diff requirements.txt`
    and `git diff Dockerfile` must both be EMPTY. → AC-11
17. **Declared-unused hardening grep-gate:** assert `icp_fit_v2_serve_enabled` appears ONLY in
    `apps/api/config.py` and in test files for this build —
    `grep -rn --include='*.py' "icp_fit_v2_serve_enabled" apps/ tests/ scripts/` must list no other
    source file. **`--include='*.py'` is MANDATORY (C-7 / E-G)** — without it the gate matches
    `__pycache__/*.pyc` binaries and reports `Binary file … matches`. D-3 declares the cutover flag;
    this build must not read it anywhere. → AC-3

### Item 3 — Infrastructure gates

18. Write `tests/integration/test_icp_fit_v2_persistence.py` (real Postgres, `monkeypatch.setattr`
    per-test flag idiom from the v1 integration file). **Every test below is carried forward from PVL
    cycle 1 unchanged except where the pivot renames a seam:**
    - `test_icp_fit_v2_flag_off_noop` (NULL==NULL vacuity killed) — run with
      `icp_fit_enabled=True, icp_fit_v2_enabled=False` and assert ALL of:
      (a) `icp_fit` values are **non-NULL** and equal the recorded pre-v2 baseline (asserting only
      "v2 is NULL" while v1 is also NULL proves nothing);
      (b) `icp_fit_v2 IS NULL` for every row;
      (c) `GET` the visitor detail endpoint and assert the payload equals the pre-v2 baseline **and**
      `"icp_fit_v2" not in payload`;
      (d) **`get_embedder` is patched to a sentinel that RAISES** — proving the flag-OFF path never
      constructs a client or makes a call at all. → AC-3
    - `test_icp_fit_v2_flag_off_export_payload` (E1, carried forward) — the DSAR export
      (`GET .../data/export`) reflects `obj.__table__.columns` via `_row_to_dict`
      (`visitors_helpers.py:50`), so it gains `"icp_fit_v2": null` the moment the column exists,
      flags irrelevant. Assert exactly that key appears with value `None` and NO other key changed. → AC-3
    - `test_icp_fit_v2_flag_on_persists` — flag ON with `StubEmbedder` injected; assert
      `COUNT(*) WHERE icp_fit_v2 IS NOT NULL > 0` after the sweep. **This is the vacuity-killer gate.** → AC-4
    - **NEW `test_icp_fit_v2_flag_on_async_embedder` (F-1 gate — the one that would have failed on the
      wrong seam choice).** Drive the flag-ON path **inside the running event loop** with a FAKE
      **ASYNC** embedder monkeypatched at the `get_embedder` seam: an object whose `embed()` is a real
      `async def` returning deterministic unit vectors (and which `await asyncio.sleep(0)` at least
      once, so a caller that tried to drive it synchronously cannot succeed by accident). Assert
      `COUNT(*) WHERE icp_fit_v2 IS NOT NULL > 0` and that the awaited `embed` was called **exactly
      ONCE for the site** (batching is structural, not incidental). **Rationale:** every other gate
      injects the sync `StubEmbedder`, so no other gate can distinguish a workable seam from one that
      raises `RuntimeError: this event loop is already running` only in production. → AC-4, AC-11
    - `test_icp_fit_v2_flag_on_unscorable_left_null` — seed TWO visitors in one flag-ON sweep: one
      scorable, one bare (no enrichment row, unmapped country). Assert the scorable one is non-NULL
      and the bare one is `NULL`, **never 0.0** (clones the v1 precedent). → AC-8
    - `test_icp_fit_v2_null_site_profile_writes_nothing` — flag ON, `site_profile=None`: zero v2
      writes, `icp_fit_v2` stays NULL. → AC-8
    - `test_icp_fit_v2_candidate_profile_is_never_read` — set `site_profile_candidate` to a profile
      that WOULD score, leave `site_profile` unscorable; assert the score is `None`. → AC-7
    - `test_icp_fit_v2_does_not_disturb_v1` — flag ON; `icp_fit` values identical to the flag-OFF run. → AC-1
    - `test_icp_fit_v2_erasure_reachability` (behavioral + structural):
      **behavioral leg** — flag ON, score a visitor, then call the per-visitor GDPR delete endpoint
      and assert the visitor row (and therefore its score) is gone;
      **structural leg** — query `information_schema.columns` and assert the ONLY v2-owned column on
      `visitors` is `icp_fit_v2` typed `double precision` (no vector-typed column, no cached-embedding
      column, no v2-owned table anywhere in the schema). Coupled with BOTH AST guards, this is the
      "design persists nothing PII-derived" branch of AC-10. → AC-10
    - `test_icp_fit_v2_query_count_bound` — SQLAlchemy `event` counter on `test_engine.sync_engine`
      (`before_cursor_execute`, per the v1 precedent — listening on the AsyncEngine never fires);
      query count constant as visitor count grows, and equal to 4 (3 reads + 1 bulk write). → AC-4
    - `test_icp_fit_v2_embedder_unavailable_skips_pass` (**renamed** from
      `test_icp_fit_v2_model_load_failure_skips_pass`) — `get_embedder` patched to return `None`; the
      sweep completes and downstream company resolution still runs. → AC-9
    - `test_icp_fit_v2_scorer_exception_does_not_abort_sweep` — monkeypatch
      `_score_icp_fit_v2_for_site` to raise an exception whose **message contains a planted PII-like
      string** (e.g. `RuntimeError("phần mềm kế toán jane@example.com")`), with `_resolve_companies`
      spied. Assert:
      (a) `_resolve_companies` still ran (clones v1's precedent);
      (b) v1's `icp_fit` values are intact;
      (c) the captured structlog events CONTAIN `icp_fit_v2_pass_failed` and the exception **type
      name** (non-vacuous — assert the event fired, per the `test_graph_erasure` capture-logs
      precedent);
      (d) `"jane@example.com" not in str(logs)` and `"phần mềm kế toán" not in str(logs)`. → AC-1, AC-9
19. Write `tests/e2e_disposable/test_icp_fit_v2_migration.py` — disposable Postgres, live
    upgrade → downgrade → upgrade of the new revision. **UNCHANGED by the pivot** (the migration is
    untouched: still one additive nullable Float column). The integration lane uses
    `Base.metadata.create_all` and NEVER runs alembic, so this is the only lane that can prove it.
    **Command success alone is NOT proof.** The test asserts against `information_schema.columns` at
    each step:
    - after upgrade: `icp_fit_v2` **present** on `visitors`, type `double precision`, `is_nullable = YES`;
    - after downgrade: `icp_fit_v2` **absent**;
    - after re-upgrade: **present** again.
    Lane command, executable as written (E7 form — `pytest` is not on PATH and `.venv/bin/pytest`'s
    shebang is stale):
    `scripts/e2e-disposable.sh icp -- .venv/bin/python3.11 -m pytest tests/e2e_disposable/test_icp_fit_v2_migration.py -q` → AC-13
20. **DROPPED BY THE PIVOT.** *(Was: write and run `scripts/measure_icp_fit_v2_footprint.py` —
    `docker build --platform linux/amd64` image diff, timed first-call model load, RSS delta, and the
    linux/amd64 margin re-check.)* There is no image delta, no model load and no RSS delta to measure,
    and no ISA-dependent kernel: the embedding is computed by the provider, so the arm64-vs-x86-64
    caveat that motivated the re-check **does not exist**. The surviving AC-11 obligations are the
    Item 0a zero-dependency assertion plus the batch-ceiling / retry-timeout / no-client-at-import
    unit tests. → AC-11
21. Write the gated **live-API leg** `test_icp_fit_v2_semantic_quality` in
    `tests/unit/test_icp_fit_v2_live_api.py` (skip-with-reason only when `GEMINI_API_KEY` is genuinely
    absent). **It must score THROUGH `estimate_icp_fit_v2` with fixture VISITORS** — pair-level cosine
    assertions may accompany it as a secondary check, but a cosine-only test does not prove the
    scorer. Assert the VI↔EN match visitor scores strictly higher than the unrelated visitor by the
    0b′-recorded margin, per slice, using only the **assertion** half of the calibration fixture, and
    that the rescaled bands land correctly (E2). → AC-5, AC-7
22. Write `test_icp_fit_v2_determinism` in the same live leg: compare in-process scores against the
    per-pair constants recorded into the calibration fixture file at Item 0b′ (a separate process
    wrote them, so equality is cross-process by construction). **Scope this honestly per amended
    AC-6:** it proves the pinned model + dimensionality reproduce the recorded scores AT THIS TIME;
    it does not and cannot prove immunity to provider-side drift, which is the named residual with
    the written re-probe recipe. → AC-6
23. **Final gate:** unit lane green, integration lane green with no regression against the recorded
    baseline, disposable-e2e migration round-trip green (with the `information_schema` assertions),
    `git diff requirements.txt` and `git diff Dockerfile` both empty, the serve-flag grep-gate clean,
    the single-egress grep-gate clean, and
    `git diff --stat apps/api/services/icp_fit.py tests/unit/test_icp_fit.py` empty.
    - **The gated live-API leg must have RUN, NOT SKIPPED**, whenever it is being counted as evidence.
      Runner: **vc-execute-agent**, with the user-granted key from Item 0b′ still in scope. Exact
      command (fails on skip):
      ```
      .venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2_live_api.py -rs -q \
        -k "semantic_quality or determinism" 2>&1 | tee /tmp/icpv2_live.log
      grep -qE "^2 passed" /tmp/icpv2_live.log && ! grep -q "skipped" /tmp/icpv2_live.log
      ```
      A run reporting any skip for `test_icp_fit_v2_semantic_quality` or
      `test_icp_fit_v2_determinism` FAILS this gate. → AC-5, AC-6

---

## Phase Completion Rules

This plan is a single execution pass with three gated stages. Status vocabulary is honest —
code-only completion is `CODE DONE`, never `VERIFIED`.

| Stage | Contents | Completion rule |
|---|---|---|
| Item 0 — feasibility gates | 0a, 0b′ | `PASSED` only when (a) Item 0a's three diffs are empty, and (b) all three 0b′ slices clear the pre-committed 0.05 margin bar AND the E2 band check passes AND no `(lo, hi)` interval is degenerate — every number recorded in the execution notes. A failed quality gate ladders (`output_dimensionality` 768→1536→3072, then `task_type` variants) and re-runs; if it still fails, that is a hard STOP to the user. Never advances on an estimate. **0b′ additionally requires explicit user authorization to spend live provider calls before it may run at all.** |
| Item 1 — transport + scorer | steps 1–10 | `CODE DONE` when written; `VERIFIED` only when the unit lane is green AND `git diff --stat apps/api/services/icp_fit.py tests/unit/test_icp_fit.py` is empty. |
| Item 2 — wiring + migration | steps 11–17 | `CODE DONE` when written. Cannot reach `VERIFIED` without Item 3's real-Postgres flag-ON evidence — flag-OFF-only evidence is vacuous (recorded twice: icp_fit v1 silent no-op, ip-org G8/G10). |
| Item 3 — infrastructure gates | steps 18–23 | `VERIFIED` only when every row of §Verification Evidence has a recorded result: unit green, integration green with no regression, disposable-e2e migration round-trip green, the live-API leg RUN (not skipped), and both zero-dependency diffs empty. Hybrid rows blocked on a missing precondition are recorded as `known-gap` with the reason — never silently omitted. |

The whole plan reaches `✅ VERIFIED` only when all 13 SPEC ACs have a recorded green result or an
explicitly accepted known-gap AND the user has explicitly confirmed the promotion — an agent never
self-promotes a phase to VERIFIED. Neither flag is flipped by this plan in any environment; flag flips
are separate operator actions after AC-4 evidence is reviewed.

**Vacuous-green guard (explicit).** AC-6 carries a Known-Gap RESIDUAL (provider-side model drift),
not a Known-Gap GATE: AC-6's proving gates are Fully-Automated + Hybrid and are listed in
§Verification Evidence. No SPEC criterion in this plan is proven by Known-Gap alone. The residual
requires a backlog stub at closeout (see §Backlog artifacts) and keeps AC-6's gate CONDITIONAL until
that stub exists.

## Acceptance Criteria

The binding criteria are the SPEC's 13 ACs
(`icp-fit-semantic_SPEC_18-08-26.md` §Acceptance Criteria) — reproduced here by ID with the
checklist item that satisfies each and the gate that proves it.

| AC | Outcome | Satisfied by | Proven by |
|---|---|---|---|
| AC-1 | v1 untouched, v1 suite green | items 3, 9, 15, 18 | empty `git diff --stat` on `icp_fit.py` + `test_icp_fit.py`; full v1 suite re-run; `test_icp_fit_v2_scorer_exception_does_not_abort_sweep` |
| AC-2 | v2 has its own flag, default OFF | item 11 | `test_icp_fit_v2_flag_default_off` |
| AC-3 | flag-OFF byte-identical behavior (declared schemas) | items 11, 15, 17, 18 | `test_icp_fit_v2_flag_off_noop` (real PG — v1 non-NULL + detail payload + raising `get_embedder` sentinel) + `test_icp_fit_v2_flag_off_export_payload` + the `icp_fit_v2_serve_enabled` grep-gate |
| AC-4 | flag-ON actually persists against real PG, **including through a real ASYNC embedder in the running loop** | items 14, 18 | `test_icp_fit_v2_flag_on_persists` + `test_icp_fit_v2_flag_on_async_embedder` (F-1 gate) + `test_icp_fit_v2_query_count_bound` |
| AC-5 | cross-lingual semantic matching, stated margin | items 0b′, 4, 21 | `test_icp_fit_v2_semantic_quality` (gated live-API leg, scores THROUGH `estimate_icp_fit_v2`, per-slice margin, non-skipped) + `test_icp_fit_v2_raw_vietnamese_text_reaches_encoder` + `test_icp_fit_v2_embed_vectors_are_unit_normalized` |
| AC-6 | determinism — guaranteed for the stub, recorded-and-bounded for the live path | items 1, 9, 22 | `test_icp_fit_v2_stub_determinism_across_processes` (Fully-Automated) + `test_icp_fit_v2_pinned_constants_match_config` (module pins == config values) + the 0b′ fixture-header==constants assertion + `test_icp_fit_v2_determinism` (live leg vs 0b′-recorded constants). **Residual:** provider drift — named Known-Gap + backlog stub + written re-probe recipe (amended AC-6) |
| AC-7 | verdict copy contract preserved + bands calibrated | items 3, 7, 18, 21 | `test_icp_fit_v2_verdict_vocabulary` + `test_icp_fit_v2_adversarial_injection` + `test_icp_fit_v2_candidate_profile_is_never_read` + the E2 band check inside 0b′ / the live leg |
| AC-8 | sparse data yields None, never 0 | items 4, 6, 14, 18 | `test_icp_fit_v2_insufficient_data_none` + `test_icp_fit_v2_empty_persona_list_dimension_none` + `test_icp_fit_v2_flag_on_unscorable_left_null` + `test_icp_fit_v2_null_site_profile_writes_nothing` |
| AC-9 | no PII in logs (incl. no provider-echoed body); single named egress only; embed text sent RAW by recorded decision | items 1, 2, 3, 8, 9, 18 | `test_icp_fit_v2_no_pii_logs`, `test_icp_fit_v2_no_network` (stub path), single-egress grep-gate, both AST purity guards, `test_icp_fit_v2_embedder_unavailable_event`, `test_icp_fit_v2_embed_retry_and_timeout` (no input text in raised messages), `test_icp_fit_v2_scorer_exception_does_not_abort_sweep` (planted-PII message) |
| AC-10 | erasure reachability | items 9, 18 | `test_icp_fit_v2_erasure_reachability` (behavioral delete leg + `information_schema` structural leg) + AST purity guard #2 on the embedder |
| AC-11 | API budget: batched (one awaited call per site per sweep), ceilinged at a DEFINED per-run scope, timed out on PINNED constants, zero new deps, boot delta ≈0 | items 0a, 1, 2, 9, 11, 14 | `git diff requirements.txt` / `git diff Dockerfile` empty + `test_icp_fit_v2_embed_batch_ceiling` (two sites, aggregate scope) + `test_icp_fit_v2_embed_timeout_is_pinned` + `test_icp_fit_v2_embed_retry_and_timeout` + `test_icp_fit_v2_no_client_at_import` + `test_icp_fit_v2_flag_on_async_embedder` (exactly one embed per site) |
| AC-12 | offline test path — house mock pattern, no key, no network | items 1, 2, 9 | `test_icp_fit_v2_no_network` + `test_icp_fit_v2_stub_interface` + `test_icp_fit_v2_mock_mode_scores` + both AST guards |
| AC-13 | migration round-trip | items 12, 13, 19 | `tests/e2e_disposable/test_icp_fit_v2_migration.py` with `information_schema` present/absent/present assertions |

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| `git diff --stat apps/api/services/icp_fit.py tests/unit/test_icp_fit.py` empty + full v1 suite green | Fully-Automated | AC-1 |
| `test_icp_fit_v2_scorer_exception_does_not_abort_sweep` (planted-PII message; `_resolve_companies` still ran; event asserted present; PII absent from logs) | Hybrid — precondition: PG :5433 + Redis :6379 | AC-1, AC-9 |
| `test_icp_fit_v2_flag_default_off` | Fully-Automated | AC-2 |
| `test_icp_fit_v2_flag_off_noop` (real PG; v1 non-NULL == baseline; detail payload == baseline and lacks `icp_fit_v2`; raising `get_embedder` sentinel) | Hybrid — precondition: PG :5433 + Redis :6379 | AC-3 |
| `test_icp_fit_v2_flag_off_export_payload` (DSAR export gains exactly one null key; nothing else moves) | Hybrid — precondition: PG :5433 + Redis :6379 | AC-3 |
| `grep -rn --include='*.py' "icp_fit_v2_serve_enabled" apps/ tests/ scripts/` lists only `config.py` + tests (`--include='*.py'` mandatory — the bare form matches `__pycache__` binaries) | Fully-Automated | AC-3 |
| `test_icp_fit_v2_flag_on_persists` (real PG, non-NULL row count > 0) | Hybrid — precondition: PG :5433 + Redis :6379 | AC-4 |
| `test_icp_fit_v2_query_count_bound` (== 4, constant as N grows) | Hybrid — precondition: PG :5433 + Redis :6379 | AC-4 |
| `test_icp_fit_v2_flag_on_async_embedder` — flag-ON path driven by a REAL `async def` embedder inside the running event loop (not `StubEmbedder`); persists, and `embed` awaited exactly once per site | Hybrid — precondition: PG :5433 + Redis :6379 | AC-4, AC-11 |
| `test_icp_fit_v2_semantic_quality` — scores THROUGH `estimate_icp_fit_v2` with fixture visitors, per-slice margin ≥ 0.05, assertion-half fixtures only, **non-skipped run required** | Hybrid — precondition: `GEMINI_API_KEY` present + user-granted live-provider authorization | AC-5 |
| `test_icp_fit_v2_raw_vietnamese_text_reaches_encoder` (spy embedder sees `"phần mềm kế toán"` verbatim, no prefix) | Fully-Automated | AC-5 |
| `test_icp_fit_v2_embed_vectors_are_unit_normalized` (non-unit scripted seam response → L2 norm ≈ 1.0) | Fully-Automated | AC-5 |
| `test_icp_fit_v2_determinism` (live leg: in-process scores vs the 0b′ constants a separate process recorded) | Hybrid — same key precondition | AC-6 |
| `test_icp_fit_v2_stub_determinism_across_processes` (sha256-seeded stub vs recorded constant) | Fully-Automated | AC-6 |
| Live-path provider drift behind the stable model name | Known-Gap — **residual only** (backlog stub required; re-probe recipe written in amended AC-6). AC-6's own gate is Fully-Automated above, so this residual does NOT make AC-6 vacuously green | AC-6 (residual) |
| `test_icp_fit_v2_verdict_vocabulary` + `test_icp_fit_v2_adversarial_injection` | Fully-Automated | AC-7 |
| `test_icp_fit_v2_candidate_profile_is_never_read` | Hybrid — precondition: PG :5433 + Redis :6379 | AC-7 |
| E2 band check — rescaled `match` → strong, `unrelated` → weak, on the assertion half (inside 0b′ and mirrored in the live leg) | Hybrid — key precondition | AC-7 |
| `test_icp_fit_v2_insufficient_data_none` + `test_icp_fit_v2_empty_persona_list_dimension_none` | Fully-Automated | AC-8 |
| `test_icp_fit_v2_flag_on_unscorable_left_null` + `test_icp_fit_v2_null_site_profile_writes_nothing` | Hybrid — precondition: PG :5433 + Redis :6379 | AC-8 |
| `test_icp_fit_v2_no_pii_logs` + `test_icp_fit_v2_no_network` (stub path) + `test_icp_fit_v2_embedder_unavailable_event` | Fully-Automated | AC-9 |
| Single-egress grep-gate: `grep -rn --include='*.py' "generativelanguage.googleapis.com" apps/` lists ONLY `apps/api/services/gemini_client.py` (`--include='*.py'` mandatory — the bare form matches `apps/api/services/__pycache__/gemini_client.cpython-311.pyc`) | Fully-Automated | AC-9 |
| Both AST purity guards (scorer forbids config/network/DB; embedder forbids DB **and** direct `httpx`) | Fully-Automated | AC-9, AC-10, AC-12 |
| `test_icp_fit_v2_erasure_reachability` — behavioral leg (score → per-visitor delete endpoint → row gone) + structural leg (`information_schema`: only v2-owned column is a bare `double precision`; no vector/cache column, no v2 table) | Hybrid — precondition: PG :5433 + Redis :6379 | AC-10 |
| Item 0a: `git diff requirements.txt` AND `git diff Dockerfile` both empty; no model file in the repo | Fully-Automated | AC-11 |
| `test_icp_fit_v2_embed_batch_ceiling` (per-sweep call cap enforced, event emitted, no further seam calls) | Fully-Automated | AC-11 |
| `test_icp_fit_v2_embed_retry_and_timeout` (`_post_embed` seam patched: timeout→success retries; 3 failures raise `GeminiError`; 4xx does not retry; no input text in the message) | Fully-Automated | AC-11, AC-9 |
| `test_icp_fit_v2_no_client_at_import` (fresh interpreter; no client, no embedder constructed) | Fully-Automated | AC-11 |
| `test_icp_fit_v2_embed_timeout_is_pinned` — `_EMBED_TIMEOUT_S == 10.0`, `_EMBED_MAX_ATTEMPTS == 2`, backoff cap ≤ 1 s, client constructed with the pinned timeout, attempts stop at the pinned count (a revert to the 120 s × 3 generate defaults fails it) | Fully-Automated | AC-11 |
| `test_icp_fit_v2_pinned_constants_match_config` — `EMBED_MODEL_NAME == settings.gemini_embedding_model` and `EMBED_DIM == settings.icp_fit_v2_embed_dim` | Fully-Automated | AC-6 |
| Item 0b′ `taskType`-honored probe — one fixed text under `SEMANTIC_SIMILARITY` vs `CLASSIFICATION` returns DIFFERENT vectors (identical ⇒ the param is silently dropped and ladder rung (b) is unavailable) | Hybrid — precondition: `GEMINI_API_KEY` + user-granted live-provider authorization | AC-5, AC-6 |
| Item 0b′ fixture-header replacement — dead-ONNX keys (`prefix`, `model_revision`, both SHA-256s) deleted, `model_name` / `task_type` / `output_dimensionality` / `body_shape` written, and the live leg asserts header == module constants | Hybrid — same key precondition | AC-6 |
| Item 0b′ per-slice margin probe against the pre-committed 0.05 bar (derivation/assertion halves disjoint, reused verbatim from the halted pass) | Hybrid — precondition: `GEMINI_API_KEY` + user-granted live-provider authorization | AC-5 (fail-fast pre-gate) |
| `test_icp_fit_v2_stub_interface` + `test_icp_fit_v2_mock_mode_scores` (mock mode, no key, deterministic) | Fully-Automated | AC-12 |
| `tests/e2e_disposable/test_icp_fit_v2_migration.py` upgrade→downgrade→upgrade with `information_schema` present/absent/present assertions | Hybrid — precondition: Docker daemon up (disposable containers) | AC-13 |

**Note on the AC-12 "no network" row.** No lane-wide network block exists in this repo. The honest
mechanisms are: the `socket.socket`-raises monkeypatch on the STUB path, both AST purity guards, and
the single-egress grep-gate. **The pivot deletes the old "real-embedder socket-raise" row entirely** —
a real embed call REQUIRES a socket, so that assertion is now nonsensical rather than merely weak.
**Optional upgrade for EXECUTE:** add `pytest-socket` and run the unit lane with `--disable-socket`;
until then, no row claims a lane-wide guarantee.

### Lane commands

| Lane | Command |
|---|---|
| unit | `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` |
| integration (scoped) | `.venv/bin/python3.11 -m pytest tests/integration/test_icp_fit_v2_persistence.py tests/integration/test_icp_fit_persistence.py -q` |
| integration (full regression) | `.venv/bin/python3.11 -m pytest tests/ -m integration -q` |
| disposable e2e | `scripts/e2e-disposable.sh icp -- .venv/bin/python3.11 -m pytest tests/e2e_disposable/test_icp_fit_v2_migration.py -q` (E7 — the bare `scripts/e2e-disposable.sh` form only holds the stack up and waits for Ctrl-C, and `pytest` is not on PATH) |
| live-API leg (gated) | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2_live_api.py -rs -q -k "semantic_quality or determinism"` — requires `GEMINI_API_KEY` **and** explicit user authorization to spend live calls |
| alembic head re-derive | `DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5433/postgres .venv/bin/python3.11 -m alembic -c apps/api/alembic.ini heads` |

### Execution preconditions (NOT blockers — operator steps)

1. **Docker Desktop must be running** before any Item 3 gate. At plan time (18-08-26) the daemon
   socket exists at `~/.docker/run/docker.sock` but NOTHING is listening on 5433/6379 — containers
   are down. Detect with `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'`; do NOT use `which
   docker` (the CLI is off PATH at `/Applications/Docker.app/Contents/Resources/bin/docker`).
2. **Pin `DATABASE_URL` inline on every alembic/DB command.** The repo `.env` points at Supabase
   PROD and `migrations/env.py` has no local-host guard.
3. Integration runs share one test DB — do not run two pytest processes concurrently.

---

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| The hosted model ALSO fails the per-slice 0.05 margin (the previous model failed all three) | Medium | Item 0b′ probes it on the SAME labeled fixture before any integration code exists, and the bar was NOT renegotiated after the previous failure. Ladder: `output_dimensionality` 768→1536→3072, then `task_type` variants, then STOP to the user. **If firmographics fails again, the suspect is the dimension's TEXT COMPOSITION (both sides share a `"<industry>, <N> employees"` template), not the model** — surface that rather than laddering blindly. |
| **Provider-side model drift** behind the stable name `gemini-embedding-001` silently shifts the cosine distribution and invalidates the rescale constants | Medium | **Accepted, and named as a residual in amended AC-6** with a written re-probe recipe (re-run the 48-pair fixture, re-derive `(lo, hi)`, re-check bands). Bounded by D-3: the score is SHADOW-only, so drift cannot reach a customer. Backlog stub required at closeout. |
| `outputDimensionality` is silently ignored (the docs mark the top-level param deprecated and the guide's examples contradict the reference) → 3072-dim vectors, constants derived at the wrong dimensionality | Medium | The FIRST live call at 0b′ asserts `len(values) == 768` and falls back through the nested-`config` and snake_case forms; the winning shape is recorded verbatim and pinned. |
| **Vectors are not unit-normalized** (`gemini-embedding-001` does NOT auto-normalize non-3072 dims) → "cosine" silently becomes an unnormalized inner product | Medium | `gemini_embed` L2-normalizes every vector, and `test_icp_fit_v2_embed_vectors_are_unit_normalized` scripts a non-unit seam response to prove it. This is the highest-value new test the pivot adds. |
| **A provider hang or outage stalls the shared periodic sweep** (new risk class introduced by the pivot — the sweep now makes a network call) | Medium | **QUANTIFIED, not asserted (F-2).** The budget is PINNED in step 1: `_EMBED_TIMEOUT_S = 10.0`, `_EMBED_MAX_ATTEMPTS = 2`, backoff capped at 1 s ⇒ **≤ ≈21 s per hung call**. The F-1 hoist makes it **one call per site per sweep**, and the sweep is strictly sequential over sites (`jobs/scheduler.py:586–599`), so the aggregate worst case at N ≈ 25 is **≈ 8 min 45 s — about 15 % of the 60-minute `aggregation_sweep_interval_minutes` staleness contract**, even if every site hangs. *(The earlier wording "a provider hang cannot stall the sweep beyond the timeout" was arithmetically wrong under the INHERITED `_post_generate` defaults — 120 s × 3 + `2 ** attempt` ≈ 366 s/call ≈ 2.5 h/sweep — which is exactly why the constants are now pinned separately and asserted by `test_icp_fit_v2_embed_timeout_is_pinned`.)* Layered on top: the per-run call ceiling, the v2 pass in its OWN try/except + rollback placed AFTER v1's pass, and `test_icp_fit_v2_embedder_unavailable_skips_pass`. **Residual honestly stated:** no gate measures REAL wall clock — the pins bound it arithmetically, they do not observe it. |
| Rescale constants calibrated on a 48-pair mini-set do not generalize | Medium | Accepted and bounded: the scores are SHADOW-only (D-3), so nothing customer-visible depends on them in this plan. Recalibration is a hard prerequisite of any future cutover. |
| Silent no-op write path (the v1 defect, repeated) | Low | Core `executemany` against `Visitor.__table__` is mandated in Item 14, and AC-4's flag-ON row-count assertion is a direct vacuity killer. |
| API key absent in an environment where the flag is ON → v2 silently scores nothing | Low | `get_embedder()` returns `None` and emits the DISTINCT `icp_fit_v2_embedder_unavailable` event (not a generic warn), asserted present by `test_icp_fit_v2_embedder_unavailable_event`. |
| Migration chained onto an undeployed chain (prod at `b7e3c9a4f215`) | Low | Additive nullable column; Railway auto-applies on deploy; schema-applied ≠ feature-enabled since both flags default OFF. |
| ~~Image size / RSS / cold-start~~ | — | **REMOVED BY THE PIVOT.** No artifact, no dependency, nothing resident, nothing to load. |
| ~~arm64-vs-x86-64 int8 kernel divergence~~ | — | **REMOVED BY THE PIVOT.** The embedding is computed by the provider; there is no local ISA. |

## Dependencies

- **Upstream (none blocking):** the marketing-claims chain through `c5a91f3e07d4` exists locally.
  Prod deployment of that chain is an operator step orthogonal to building this.
- **New runtime deps: NONE.** `httpx` is already a direct dependency of this repo.
- **New build-time deps: NONE.** No artifact fetch, no Docker build stage.
- **New external dependency (the real one): a live Gemini API key and endpoint availability** when
  `icp_fit_v2_enabled` is ON. Absence degrades to a skipped v2 pass, never a failure.

---

## Test Infra Improvement Notes

Identified during PVL cycle 1 and re-scoped by the pivot (cycle 2):

- **No lane-wide network block exists.** The repo has no mechanism to run the unit lane with sockets
  disabled; per-test `monkeypatch` of `socket.socket` is the only tool. Candidate: add `pytest-socket`
  and run the unit lane with `--disable-socket`. Until adopted, no gate may claim a lane-wide
  guarantee. **The pivot RAISES the value of this** — the module now legitimately talks to the network,
  so "the unit lane never reaches the network" is a property worth enforcing mechanically.
- **No `httpx` mocking library in the repo** (`respx` / `pytest-httpx` are absent). The house idiom is
  patching the module's own transport seam (`tests/unit/test_gemini_agent_loop.py` patches
  `_post_generate`). This plan follows it via `_post_embed` and introduces no new library — but a
  shared seam-scripting helper would remove a third hand-rolled `_script()` fixture.
- **No shared "assert no PII substring in captured structlog events" helper.** The pattern exists
  inline in `tests/unit/test_graph_erasure.py`; v2 will be the third copy.
- **No reusable embedder stub fixture.** `StubEmbedder` should be promoted to a shared fixture if a
  second embedding feature ever lands.
- **No repo precedent for asserting a NON-SKIPPED gated test.** Item 23 hand-rolls a
  `pytest -rs | grep` guard; a reusable marker/guard would be better.
- **No `information_schema` assertion helper for the disposable-e2e lane.** Item 19 hand-rolls it.
- **No convention for gating a live-provider test on explicit user authorization.** Item 0b′ is the
  repo's first `cost-class: needs-live-provider` probe inside a plan; the authorization is currently
  prose, not a mechanism.
- **No harness for driving an async seam inside the aggregator's running loop.** The F-1 gate
  (`test_icp_fit_v2_flag_on_async_embedder`) hand-rolls a fake `async def` embedder that
  `await asyncio.sleep(0)`s specifically so a synchronously-driven caller cannot pass by accident.
  Every other sweep test in the repo injects a sync double, which is precisely why this defect class
  was invisible. A shared "async double that cannot be driven synchronously" fixture would generalize.
- **No wall-clock budget assertion exists for anything on the sweep.** F-2 is bounded ARITHMETICALLY
  (pinned constants + a stated derivation), not OBSERVED. There is no repo mechanism to assert "this
  sweep pass added ≤ N seconds"; a timing harness on `_aggregation_sweep_job` would turn every future
  network-on-sweep addition from a paper argument into a gate.

---

## Resume and Execution Handoff

1. **Selected plan file:** `process/features/campaigns-outreach/active/icp-fit-semantic_18-08-26/icp-fit-semantic_PLAN_18-08-26.md`
2. **Last completed phase/step:** EXECUTE pass 1 ran and **HALTED at Item 0b** (full record in
   §Execution Notes). The user then approved **pivot option B** (hosted Gemini embedding API);
   PLAN-SUPPLEMENT cycle 2 rewrote the plan onto it; the post-pivot re-validate returned
   **BLOCKED (2 FAILs / 7 CONCERNs)**; and **PLAN-SUPPLEMENT cycle 3 (this pass) applied all 12 gaps**
   (F-1, F-2, C-1…C-7 → P1–P9). **No v2 source code exists.** The only repo artifacts from the halted
   pass are `tests/unit/fixtures/icp_fit_v2_calibration.json` (header still dead-ONNX — 0b′ replaces
   it), a `.gitignore` entry for `var/models/`, and the `harness/*.json` E10 files.
3. **Validate-contract status:** the `## Validate Contract` in this file is the **CURRENT** one
   (`generated-by: outer-pvl`, dated 2026-08-18, `Gate: BLOCKED`). It was written against the pivoted
   design and is NOT stale. This supplement did **not** edit it — the next PVL pass owns it and must
   re-run **from V1**, re-checking F-1 and F-2 against the now-hoisted seam and the now-pinned
   constants. Do NOT hand a BLOCKED contract to EXECUTE.
4. **Supporting context loaded (this supplement):** the SPEC (same folder, amended);
   `apps/api/services/gemini_client.py` (transport hub, mock precedent at :352, retry/timeout house
   style); `apps/api/config.py` (Gemini block :147–158, ICP-fit block :1438–1449);
   `apps/api/agents/prompt_safety.py`; `process/context/all-context.md` §AI Layer + §Business
   Guardrails; `tests/unit/test_gemini_agent_loop.py` (transport-seam patching idiom); and the live
   Google embedding docs (URLs recorded in §Gemini Embedding API).
5. **Next step for a fresh agent:** **re-run PVL from V1** — cycle-3 supplement applied, gate is
   still formally BLOCKED until a validate pass says otherwise. After the contract reaches
   PASS/CONDITIONAL, EXECUTE starts at **Item 0a** (trivial zero-dependency assertion), then **Item
   0b′**, which requires **explicit user authorization to spend live Gemini API calls** before it may
   run. Do not start at Item 1.
6. **Values to fill during EXECUTE:** the winning `batchEmbedContents` body shape (top-level camelCase
   vs nested `config` vs snake_case — see §Gemini Embedding API); the confirmed
   `output_dimensionality`; the per-dimension `(lo, hi)` rescale constants (DERIVATION half only); the
   observed per-slice margins and per-label cosine stats; the recorded per-pair determinism constants;
   the re-derived alembic head.
7. **Carried risks:** (a) the hosted model may ALSO fail the 0.05 per-slice bar — the bar was
   deliberately not renegotiated, and the firmographics text composition is the standing suspect;
   (b) provider-side drift behind the stable model name is a named Known-Gap residual, tolerable only
   because the score is SHADOW-only (D-3); (c) the sweep now makes an outbound call, which is a new
   failure mode on a shared periodic path.

---

## Validate Contract

Status: BLOCKED
Date: 18-08-26
date: 2026-08-18
generated-by: outer-pvl
supersedes: 2026-08-18 (outer-pvl) — the prior contract was written against the DEAD local-ONNX design and was banner-marked STALE by the pivot supplement; this contract replaces it wholesale and re-issues the still-binding instructions under the CURRENT step numbering (0a, 0b′, 1–23).

PVL cycle: post-pivot re-validation from V1 (task-folder `results.tsv` records baseline + 4 prior cycle rows).
Result this cycle: **2 FAIL / 7 CONCERN**. Every cycle-1 CONCERN that survived the pivot is verified closed or re-issued below; both FAILs are NEW and are consequences of the pivot itself (an async transport now sits behind a sync seam, and a network call now sits on a wall-clock-bounded shared sweep).

Parallel strategy: sequential
Rationale: 3/7 signals (S2 schema surface, S6 high-risk class, S7 12 files). Dominant signal is S6, but strategy-by-fit overrides the 2–3 → parallel-subagents threshold, for the same reason as cycle 1 and one new one: Items 0a and 0b′ are hard fail-fast gates whose OUTPUTS (the winning `batchEmbedContents` body shape, the confirmed `output_dimensionality`, the per-dimension `(lo, hi)` rescale constants, the per-slice margins, the recorded determinism constants) are compile-time inputs to every later item, so no parallel leg can start before they exist; and 0b′ is `cost-class: needs-live-provider`, so fanning out would multiply billed calls for no information. One `vc-execute-agent` (opus) sequentially, then one `vc-tester` (opus) for the EVL confirmation run = 2 agents. Cost guard: not triggered (< 30).

### Source-verified plan claims (spot-checks that could have been wrong and are not)

- `VERDICT_BANDS` (`icp_fit.py:106`, exported at `:67`) and `score_geography` (`:279`) are public — the D-2 import-reuse is real and importing does not diff the file.
- `icp_fit.py:85` `_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")` genuinely shreds Vietnamese diacritics — the "do NOT import v1's `normalize`" rule (step 3) is founded, not stylistic.
- v1's `_score_icp_fit_for_site` (`visitor_aggregator.py:585`) is invoked at `:553–558` inside `if since is None`, UPSTREAM of `_resolve_companies` (`:574`), inside its own `try/except` + `await db.rollback()` that logs `error=str(exc)`. The plan's "insert the v2 call immediately after v1's pass, in its OWN try/except, with type-name-only logging" is mechanically feasible, correctly placed, and its stated divergence from v1's `str(exc)` is real.
- The Core `executemany` write pattern (`update(Visitor.__table__)` + `bindparam`, `:666–673`) exists exactly as described, including the in-source comment on why the ORM path is a silent no-op.
- `config.py:1504` carries `"extra": "ignore"` — the "every flag MUST be declared or it runs vacuously OFF" warning is real. The Gemini block is at `:147–149` and the ICP-fit block at `:1441–1449`, as cited.
- `visitors_helpers.py:48–50` `_row_to_dict` is `{c.key: getattr(obj, c.key) for c in obj.__table__.columns}` — E1's DSAR-export finding still holds verbatim after the pivot.
- `requirements.txt` contains **no** `onnxruntime` / `numpy` / `tokenizers` today and `git diff requirements.txt Dockerfile` is currently EMPTY — Item 0a's three-part assertion is presently true and is a real regression gate, not a formality.
- `scripts/e2e-disposable.sh` accepts an arbitrary lane name plus the `<lane> -- <cmd...>` form, resolves the off-PATH Docker CLI itself, and distinguishes "CLI not found" from "daemon not responding" — Item 19's command shape is correct as written.
- `tests/unit/fixtures/icp_fit_v2_calibration.json` is on disk with 48 pairs, `split: derivation|assertion` disjoint, three slices × three labels, and `margin_bar: 0.05` — the 0b′ "reuse, do not re-author" instruction is founded. (Its header metadata is stale — see C-2.)
- `generativelanguage.googleapis.com` appears in exactly one `.py` file today (`gemini_client.py:30`) — the single-egress gate is a true statement about current state. (Its grep form is defective — see C-7.)
- `aggregation_sweep_interval_minutes: int = 60` (`config.py:1217`) and the sweep processes sites **STRICTLY SEQUENTIALLY, one open session at a time** (`jobs/scheduler.py:586–599`) — this is what makes F-2 quantifiable rather than speculative.

### Verified-present check on the pivot supplement

| # | Claimed post-pivot property | Verified at | Verdict |
|---|---|---|---|
| 1 | D-1 pins `gemini-embedding-001` + `SEMANTIC_SIMILARITY` + `output_dimensionality` 768, each with a stated rationale | PLAN 62, 212–216 | PRESENT — 768 rationale is the published MTEB plateau (67.99 @768 vs 68.17 @1536), not a guess |
| 2 | e5 prefix convention purged from the LIVE plan body | PLAN 215, 290, 406–408 | PRESENT — the only surviving `query: ` strings are in the banner-marked §Execution Notes (historical) and the §Pivot Record "dies with the pivot" list. The spy test now asserts the bare `"phần mềm kế toán"`, **no prefix**. (The on-disk FIXTURE is not purged — C-2.) |
| 3 | L2-normalization landmine named, located, and gated by a test that fails if skipped | PLAN 110, 131, 220–226, 338, 421–423 | PRESENT and CORRECT — normalization is pinned to `gemini_embed`, and `test_icp_fit_v2_embed_vectors_are_unit_normalized` scripts a **deliberately non-unit** seam response, so skipping normalization fails it. Non-vacuous. |
| 4 | Param-placement EXECUTE-time-verify ladder + `len(values) == 768` + record-the-winner | PLAN 193–208, 287–288, 707, 776 | PRESENT for dimensionality; **ASYMMETRIC for `taskType`** — C-1 |
| 5 | `get_embedder()` three-way resolution + `None` branch emits `icp_fit_v2_embedder_unavailable` + sweep continues | PLAN 132, 344–348, 465–466, 528–530 | PRESENT |
| 6 | Zero-new-deps claim consistent everywhere | PLAN 114–115, 260–269, 386, 481–484, 721–722 | PRESENT — no live-body `numpy`/`onnxruntime`/`tokenizers` requirement survives; every remaining mention is a negative assertion or historical record |
| 7 | All 16 carried cycle-1 tests survive the pivot | PLAN 394–433 (unit), 496–540 (integration), 541–552 (e2e) | ALL PRESENT — flag-OFF non-vacuous w/ raising `get_embedder` sentinel, DSAR export pin, planted-PII sweep-resilience, NULL-never-0, candidate-never-read, null-site-profile, empty-personas, mock-mode scores, sha256 stub, no-client-at-import, serve-flag grep-gate, single-egress grep-gate, `information_schema` round-trip, retry/timeout seam, batch ceiling, key-absent event |
| 8 | E1–E10 each annotated still-binding / void-by-pivot **with a reason** | PLAN 957–968 | PRESENT — all 10 carry a reason; the still-binding set (E1, E2, E3-renamed, E7, E9-half, E10) is re-issued below under current step numbers |
| 9 | Checklist renumbering is internally consistent | PLAN 251–256, 596–601, 620–634 | PRESENT — 0a, 0b′, then a contiguous 1–23; the stage table (1–10 / 11–17 / 18–23) matches the body; all 13 AC-table item references resolve to real steps. E9's still-binding half is honoured. |
| 10 | AC×item coverage for all 13 amended ACs, no AC on Known-Gap alone | PLAN 620–634, 608–612 | PRESENT — AC-6's Known-Gap is a named RESIDUAL beside Fully-Automated + Hybrid proving gates, with a written re-probe recipe (SPEC 127) and a required backlog stub |

### Net gate derivation

| Layer 1 dimension | Status |
|---|---|
| Infra fit | **FAIL** — F-2 |
| Test coverage | CONCERN — C-1, C-3, C-4 |
| Breaking changes | PASS |
| Security surface | CONCERN — C-5, C-6 |

| Layer 2 section | Status |
|---|---|
| Section 0 (Items 0a / 0b′ — fail-fast gates) | CONCERN — C-1, C-2 |
| Section 1 (steps 1–10 — transport + scorer) | **FAIL** — F-1; also C-4, C-5, C-7 |
| Section 2 (steps 11–17 — config, column, aggregator hook, migration) | CONCERN — C-3 (every edit target itself verified present and uniquely matchable against live source) |
| Section 3 (steps 18–23 — infrastructure gates) | PASS — all 16 carried tests present, executable as written, Docker precondition recorded |
| Section X (cross-cutting internal consistency) | PASS — numbering contiguous, AC cross-refs resolve, Execution Notes banner-isolated from the live body, Business Guardrail #2 satisfied in kind (mock path + declared budget cap) though C-3 leaves the cap's scope undefined |

**Totals: 2 FAILs / 7 CONCERNs / 3 PASSes → Net Gate: BLOCKED**

### FAILs (must be resolved before EXECUTE)

**F-1 — `EmbedderProtocol.encode` is declared SYNC but its only real implementation must await an ASYNC transport. Every gate in the plan passes green anyway.**

- The contract table declares `EmbedderProtocol.encode(texts: list[str]) -> list[list[float]]` (PLAN 131) and `estimate_icp_fit_v2(*, embedder, ...) -> IcpFitV2Estimate` "mirrors v1's `estimate_icp_fit` keyword signature" (PLAN 129). Source-verified: v1's `estimate_icp_fit` is **sync** (`icp_fit.py:297`).
- The transport is `async def gemini_embed(...)` (PLAN 326), and `GeminiEmbedder` "implements `EmbedderProtocol` by calling `gemini_embed`" (PLAN 341–342).
- A sync `encode` cannot await `gemini_embed`. The call site `_score_icp_fit_v2_for_site` runs inside the aggregator's **already-running** event loop (`visitor_aggregator.py:585` is `async def`), so `asyncio.run()` / `loop.run_until_complete()` raise `RuntimeError: this event loop is already running`.
- **Why no gate catches it:** every unit test injects `StubEmbedder` (sync, works fine), and the integration flag-ON persistence test also injects `StubEmbedder` (PLAN 508) — so AC-4, the designated vacuity-killer, would pass. Only a real `GeminiEmbedder` inside a running loop fails, i.e. flag-ON in production. This is the exact silent-defect class this plan is otherwise built to prevent.
- **Resolution required in plan text (a decision, not a command tweak).** Either:
  (a) make the seam async — `async def encode(...)`, `async def estimate_icp_fit_v2(...)`, `StubEmbedder.encode` async too — and drop the "mirrors v1's signature" claim, which is then false; or
  (b) **preferred, and it strengthens the purity story:** keep `estimate_icp_fit_v2` sync and pure by hoisting embedding OUT of the scorer — `_score_icp_fit_v2_for_site` collects every text it needs, `await`s ONE batched `embedder.embed(texts)`, and passes a `dict[str, tuple[float, ...]]` text→vector map into the sync scorer. This also makes the per-sweep batching (AC-11) structural rather than incidental, and makes the call-ceiling scope (C-3) trivially answerable.
  Whichever is chosen, add a gate that would fail on the wrong choice: an integration test that drives the flag-ON path with a **fake async embedder inside the running loop**, not only `StubEmbedder`.

**F-2 — The embed call's timeout/retry budget is unpinned, and the house shape it is told to copy would blow the hourly sweep's documented staleness bound. No gate measures wall clock.**

- The plan says "explicit timeout", "bounded retry/backoff", "House transport, copied in shape from `_post_generate`" (PLAN 110, 148, 331–335, 709) but **names no numeric value anywhere** — `grep -i timeout` over the plan returns only prose.
- Source-verified house defaults being inherited: `_post_generate` uses `httpx.AsyncClient(timeout=120.0)`, `_MAX_ATTEMPTS = 3`, and `await asyncio.sleep(2 ** attempt)` backoff (`gemini_client.py:30–87`). Worst case per hung call ≈ 120 + 2 + 120 + 4 + 120 ≈ **366 s**.
- Source-verified sweep shape: `aggregation_sweep_interval_minutes: int = 60` (`config.py:1217`), and the sweep processes sites **strictly sequentially, one open session at a time, no parallel fan-out** (`jobs/scheduler.py:586–599`). At N ≈ 25 sites a provider hang costs up to **≈ 2.5 hours**, against a 60-minute interval — and this sweep is the ONLY writer of `avg_time_on_page` / `intent_score` when `aggregation_incremental_enabled` is ON, so its interval IS a stated freshness contract.
- The Risks row asserts "a provider hang cannot stall the sweep beyond the timeout"; with the inherited defaults the arithmetic contradicts it, and the v2 pass's own `try/except` does not help — it catches exceptions, not elapsed time.
- **Why no gate catches it:** `test_icp_fit_v2_embed_retry_and_timeout` scripts the `_post_embed` seam and asserts retry *behaviour*; it asserts no timeout *value* and no wall-clock bound. `test_icp_fit_v2_embedder_unavailable_skips_pass` covers `get_embedder() → None`, not a hang.
- **Resolution required in plan text:** pin the constants in step 1 (suggested `_EMBED_TIMEOUT_S = 10.0`, `_EMBED_MAX_ATTEMPTS = 2`, backoff capped at 1 s → worst case ≈ 21 s per call), state the **aggregate** worst-case wall-clock bound for one site's v2 pass and for a whole sweep in the Blast Radius / Risks rows, and add an assertion to `test_icp_fit_v2_embed_retry_and_timeout` that the client is constructed with the pinned timeout and that attempts stop at `_EMBED_MAX_ATTEMPTS`.

### Findings table

| Finding | Severity | Proposed fix |
|---|---|---|
| F-1 sync `encode` seam over an async transport; all gates green with `StubEmbedder` | FAIL | Plan decision (a) async seam or (b) hoist embedding into the caller; add a fake-async-embedder integration gate |
| F-2 unpinned timeout/retry on the hourly sequential sweep; ≈2.5 h worst-case stall vs a 60-min contract | FAIL | Pin `_EMBED_TIMEOUT_S` / `_EMBED_MAX_ATTEMPTS` / backoff cap in step 1; state the aggregate bound; assert the pinned values |
| C-1 `taskType` honored-ness never asserted, though the docs mark it deprecated in the SAME breath as `outputDimensionality` | CONCERN | E-A: at 0b′, after the shape resolves, embed one fixed text twice with two DIFFERENT `taskType`s and assert the vectors DIFFER (~2 extra calls, inside the ≈4–6 budget) |
| C-2 the on-disk calibration fixture still declares `prefix: "query: "`, `model_revision`, `model_sha256`, `tokenizer_sha256` and a degenerate `rescale` `firmographics: [0.9194, 0.8141]` | CONCERN | E-B: 0b′ must REPLACE the header block, not only the cosines |
| C-3 "per-sweep" call-ceiling scope is undefined — per-site or per-scheduler-run | CONCERN | E-C: define it, state the aggregate daily budget, and pin the scope in the ceiling test |
| C-4 two sources of truth for model name (`EMBED_MODEL_NAME` vs `gemini_embedding_model`) and dimensionality (`EMBED_DIM` vs `icp_fit_v2_embed_dim`) | CONCERN | E-D: one-line unit assertion that the pairs agree |
| C-5 `GeminiError` carries the provider's `error.message`, which is untrusted and may echo input | CONCERN | E-E: state the containment explicitly and keep the message provider-status-only |
| C-6 SPEC AC-9's `prompt_safety` clause has no plan decision or gate for embed text | CONCERN | E-F: decide and write down "raw, not `clean_text`-ed, because an embedding endpoint follows no instructions" |
| C-7 the single-egress grep-gate as written matches `__pycache__/*.pyc` binaries | CONCERN | E-G: `grep -rn --include='*.py'` (verified: the bare form prints `Binary file … matches` today) |
| Blast radius, touchpoints, edit targets, migration shape, DSAR-export delta, erasure branch | ✅ PASS | — |
| All 16 carried cycle-1 tests present and coherent post-pivot | ✅ PASS | — |
| AC×item coverage for all 13 amended ACs; no AC on Known-Gap alone | ✅ PASS | — |
| Internal consistency: numbering, cross-refs, historical-section isolation | ✅ PASS | — |

### Test gates

| criterion id | behavior | strategy | proving test | gap-resolution |
|---|---|---|---|---|
| AC-1 | v1 source + test file are byte-unchanged and the v1 suite still passes | Fully-Automated | `git diff --stat apps/api/services/icp_fit.py tests/unit/test_icp_fit.py` produces NO output, then `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit.py -q` | B |
| AC-1 | a v2 raise cannot suppress IP→company resolution, and its PII-bearing message never reaches logs | Hybrid — precondition: PG :5433 + Redis :6379 | `.venv/bin/python3.11 -m pytest tests/integration/test_icp_fit_v2_persistence.py -q -k scorer_exception_does_not_abort_sweep` | B |
| AC-2 | both new flags default to `False` in `config.py` | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k flag_default_off` | B |
| AC-3 | flag-OFF is a true no-op: v1 scores non-NULL and equal to baseline, `icp_fit_v2` NULL, detail payload equal to baseline and lacking the key, and `get_embedder` is never called (raising sentinel) | Hybrid — precondition: PG :5433 + Redis :6379 | `.venv/bin/python3.11 -m pytest tests/integration/test_icp_fit_v2_persistence.py -q -k flag_off_noop` | B |
| AC-3 | the reserved cutover flag is read by nothing | Fully-Automated | `grep -rn --include='*.py' "icp_fit_v2_serve_enabled" apps/ tests/ scripts/` lists only `apps/api/config.py` and this build's test files | B |
| AC-3 | DSAR export payload delta with flags OFF is exactly one null key, and that is a conscious decision | Hybrid — precondition: PG :5433 + Redis :6379 | `.venv/bin/python3.11 -m pytest tests/integration/test_icp_fit_v2_persistence.py -q -k flag_off_export_payload` (E1) | B |
| AC-4 | flag-ON actually PERSISTS to real Postgres (the silent-no-op vacuity killer) | Hybrid — precondition: PG :5433 + Redis :6379 | `.venv/bin/python3.11 -m pytest tests/integration/test_icp_fit_v2_persistence.py -q -k "flag_on_persists or query_count_bound"` — asserts `COUNT(*) WHERE icp_fit_v2 IS NOT NULL > 0` and query count == 4, constant as N grows | B |
| AC-4 | the flag-ON path works with an **async** embedder inside the running event loop, not only with the sync `StubEmbedder` | Hybrid — precondition: PG :5433 + Redis :6379 | NEW — `.venv/bin/python3.11 -m pytest tests/integration/test_icp_fit_v2_persistence.py -q -k flag_on_async_embedder` (see F-1) | B |
| AC-5 | VI↔EN semantic separation clears the pre-committed per-slice 0.05 bar, scored THROUGH `estimate_icp_fit_v2` with fixture visitors, assertion half only, and the run did NOT skip | Hybrid — preconditions: `GEMINI_API_KEY` present **AND** explicit user authorization to spend live provider calls (0b′ cost-class `needs-live-provider`) | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2_live_api.py -rs -q -k "semantic_quality or determinism" 2>&1 \| tee /tmp/icpv2_live.log` then `grep -qE "^2 passed" /tmp/icpv2_live.log && ! grep -q "skipped" /tmp/icpv2_live.log` — the grep pair IS the gate; any skip fails it | B |
| AC-5 | raw Vietnamese with diacritics and **no prefix** is what reaches `encode()` (the only mechanical guard against re-introducing `normalize` or resurrecting the e5 prefix) | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k raw_vietnamese_text_reaches_encoder` | B |
| AC-5 | a NON-unit provider response is L2-normalized before it reaches the scorer (the `gemini-embedding-001` non-3072 landmine) | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k embed_vectors_are_unit_normalized` — the scripted seam returns deliberately non-unit vectors, so a skipped normalization fails it | B |
| AC-5 / AC-6 | `taskType` is actually HONORED by the winning body shape, not silently dropped alongside the deprecated `outputDimensionality` | Hybrid — same key + authorization precondition | NEW assertion inside 0b′: same text under two different `taskType`s returns DIFFERENT vectors (see E-A) | B |
| AC-6 | the stub's determinism survives `PYTHONHASHSEED` randomization (sha256-seeded, never builtin `hash()`) | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k stub_determinism_across_processes` | B |
| AC-6 | live scores reproduce the constants a SEPARATE process recorded into the fixture at 0b′ | Hybrid — same key + authorization precondition | the same non-skip command as AC-5 (`determinism` leg) | B |
| AC-6 | the pinned constants agree with the config values that actually drive the request | Fully-Automated | NEW — `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k pinned_constants_match_config` (see E-D) | B |
| AC-6 (residual) | provider-side model drift behind the stable name `gemini-embedding-001` silently shifts the cosine distribution | Known-Gap — **residual only**; AC-6's own proving gates are Fully-Automated + Hybrid above, so this does NOT make AC-6 vacuously green. Bounded by D-3 (shadow-only score, cannot reach a customer). Backlog stub REQUIRED at closeout, with the amended-AC-6 re-probe recipe | D |
| AC-7 | the frozen 3-string verdict vocabulary is the only thing v2 can emit, and hostile persona text never reaches it | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k "verdict_vocabulary or adversarial_injection"` | B |
| AC-7 | the unreviewed `site_profile_candidate` is never read | Hybrid — precondition: PG :5433 + Redis :6379 | `.venv/bin/python3.11 -m pytest tests/integration/test_icp_fit_v2_persistence.py -q -k candidate_profile_is_never_read` | B |
| AC-7 | 70/40 applied to the RESCALED score bands sensibly — `match` → strong, `unrelated` → weak — and no `(lo, hi)` interval is degenerate | Hybrid — same key + authorization precondition | the E2 band check inside 0b′, mirrored in `test_icp_fit_v2_semantic_quality`. `hi < lo` is a hard FAIL, never clamped around | B |
| AC-8 | sparse data yields `None`, never a fabricated 0 — at unit level and end-to-end in one flag-ON sweep | Fully-Automated (unit) + Hybrid (integration) | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k "insufficient_data_none or empty_persona_list"` and `.venv/bin/python3.11 -m pytest tests/integration/test_icp_fit_v2_persistence.py -q -k "unscorable_left_null or null_site_profile"` | B |
| AC-9 | no visitor PII in any emitted structlog event, on the stub path and on the failure path | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k "no_pii_logs or no_network or embedder_unavailable_event"` | B |
| AC-9 | outbound egress is confined to ONE named host | Fully-Automated | `grep -rn --include='*.py' "generativelanguage.googleapis.com" apps/` lists ONLY `apps/api/services/gemini_client.py` (E-G — the bare form matches `__pycache__` binaries) | B |
| AC-9 | no raised or logged message carries the embed input text | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k embed_retry_and_timeout` (scripted 4xx body containing a planted PII string; assert it is absent from the raised message and from every captured event) | B |
| AC-10 | erasure reaches everything v2 owns, and v2 owns nothing beyond one plain float column | Hybrid — precondition: PG :5433 + Redis :6379 | `.venv/bin/python3.11 -m pytest tests/integration/test_icp_fit_v2_persistence.py -q -k erasure_reachability` — behavioral: score → `DELETE /api/v1/visitors/{site_id}/{visitor_id}/data` → row gone; structural: `information_schema.columns` shows the only v2-owned column is `icp_fit_v2` `double precision`, no vector column, no v2 table | B |
| AC-10 / AC-12 | neither v2 module can import DB, ORM, or direct `httpx`; the pure scorer additionally cannot import config or `gemini_client` | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k "imports_nothing_impure or embedder_imports_no_db"` | B |
| AC-11 | zero new dependencies and no model artifact — the pivot's whole premise, as a standing regression gate | Fully-Automated | `git diff requirements.txt` AND `git diff Dockerfile` both produce NO output (both verified empty at contract time) | B |
| AC-11 | the per-sweep call ceiling is enforced, emits its event, and makes no further seam calls — at a DEFINED scope | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k embed_batch_ceiling` (scope pinned per E-C) | B |
| AC-11 | the embed transport is constructed with the PINNED timeout and stops at the PINNED attempt count | Fully-Automated | NEW — `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k embed_timeout_is_pinned` (see F-2) | B |
| AC-11 | nothing loads or connects at import (the ≈0 boot-delta claim) | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k no_client_at_import` (E3, renamed) | B |
| AC-12 | the unit lane scores with no key and no network, and mock mode works keylessly | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2.py -q -k "stub_interface or mock_mode_scores"` | B |
| AC-13 | the migration genuinely round-trips against a live Postgres, asserted on schema state, not on exit codes | Hybrid — precondition: Docker daemon up (disposable containers) | `scripts/e2e-disposable.sh icp -- .venv/bin/python3.11 -m pytest tests/e2e_disposable/test_icp_fit_v2_migration.py -q` — `information_schema` present → absent → present | B |
| AC-13 | the migration chains onto the LIVE head, not a recorded hash | Fully-Automated | `DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5433/postgres .venv/bin/python3.11 -m alembic -c apps/api/alembic.ini heads` — re-derive at EXECUTE; plan-time value was `c5a91f3e07d4` (file present on disk); **never** run alembic without the inline localhost pin | B |
| — | lane regression: nothing else broke | Hybrid — precondition: PG :5433 + Redis :6379, ONE pytest process | `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` then `.venv/bin/python3.11 -m pytest tests/ -m integration -q` | B |
| AC-5 (residual) | the 48-pair calibration mini-set may not generalize to real visitor text | — | no gate can prove generalization; bounded by D-3 (shadow-only) and by the fact that recalibration is a hard prerequisite of any future cutover | D |

gap-resolution legend: A — proven now; B — gate added by this plan's checklist; C — deferred to a named later plan; D — named residual, backlog stub.

Legacy line form (for existing contract consumers):

- v1 zero-diff: [Fully-automated: `git diff --stat apps/api/services/icp_fit.py tests/unit/test_icp_fit.py` empty]
- zero new deps: [Fully-automated: `git diff requirements.txt` and `git diff Dockerfile` both empty]
- unit lane: [Fully-automated: `.venv/bin/python3.11 -m pytest tests/unit -m unit -q`]
- integration lane: [hybrid: `.venv/bin/python3.11 -m pytest tests/ -m integration -q` + precondition: Postgres :5433 and Redis :6379 listening, one pytest process only]
- disposable-e2e migration: [hybrid: `scripts/e2e-disposable.sh icp -- .venv/bin/python3.11 -m pytest tests/e2e_disposable/test_icp_fit_v2_migration.py -q` + precondition: Docker daemon responding]
- live-API leg: [hybrid: `.venv/bin/python3.11 -m pytest tests/unit/test_icp_fit_v2_live_api.py -rs -q -k "semantic_quality or determinism" 2>&1 | tee /tmp/icpv2_live.log` then `grep -qE "^2 passed" /tmp/icpv2_live.log && ! grep -q "skipped" /tmp/icpv2_live.log` + preconditions: `GEMINI_API_KEY` present AND explicit user authorization to spend live calls]
- alembic head re-derive: [Fully-automated: `DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5433/postgres .venv/bin/python3.11 -m alembic -c apps/api/alembic.ini heads`]
- serve-flag containment: [Fully-automated: `grep -rn --include='*.py' "icp_fit_v2_serve_enabled" apps/ tests/ scripts/`]
- single-egress containment: [Fully-automated: `grep -rn --include='*.py' "generativelanguage.googleapis.com" apps/`]
- provider drift: [known-gap: documented residual, shadow-only score, backlog stub required, re-probe recipe in amended AC-6]

**Docker precondition (MEASURED at contract time, 19-08-26).** `~/.docker/run/docker.sock` EXISTS, but `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` returns **NOTHING** — the containers are DOWN. Every Hybrid row above marked "PG :5433 + Redis :6379" or "Docker daemon up" is therefore **blocked-until-checked, NOT known-gap**. Re-check with that exact `lsof` command; never `which docker` (the CLI lives off PATH at `/Applications/Docker.app/Contents/Resources/bin/docker`, and `scripts/e2e-disposable.sh` already resolves it). Ports listening = run the gate. Ports absent = starting Docker Desktop is a USER action. Per `process/context/tests/all-tests.md`, "environment-blocked" is NOT a valid known-gap category in this repo — an unrun Hybrid gate must name a specific non-environmental blocker or stay open.

**Live-provider precondition (0b′ and the live-API leg).** Item 0b′ is `cost-class: needs-live-provider`. The user's approval of pivot option B was an APPROACH decision, not a spend authorization. **Explicit user authorization to use `GEMINI_API_KEY` for billed embedding calls is required before 0b′ or the live-API leg may run at all.** Under /goal this must NOT be auto-granted — surface the request. Expected volume: ≈4–6 batched calls for 96 texts, plus 2 for the C-1 taskType check.

### Failing stubs (TDD red-first — Fully-Automated rows only; Hybrid / Known-Gap rows get none)

```python
# tests/unit/test_icp_fit_v2.py
def test_icp_fit_v2_flag_default_off(): raise NotImplementedError("TDD stub: both new flags default to False")
def test_icp_fit_v2_verdict_vocabulary(): raise NotImplementedError("TDD stub: output verdict set is exactly v1's frozen 3 strings")
def test_icp_fit_v2_adversarial_injection(): raise NotImplementedError("TDD stub: hostile persona text never reaches the verdict output")
def test_icp_fit_v2_insufficient_data_none(): raise NotImplementedError("TDD stub: NULL-heavy visitor scores None, never 0")
def test_icp_fit_v2_empty_persona_list_dimension_none(): raise NotImplementedError("TDD stub: personas[]/industries[] empty yields a None dimension, not 0.0")
def test_icp_fit_v2_stub_interface(): raise NotImplementedError("TDD stub: full scoring path with StubEmbedder, no key, no network")
def test_icp_fit_v2_mock_mode_scores(): raise NotImplementedError("TDD stub: mock_external_apis=True with no key yields deterministic non-None scores")
def test_icp_fit_v2_stub_determinism_across_processes(): raise NotImplementedError("TDD stub: sha256-seeded stub vector equals the recorded constant")
def test_icp_fit_v2_raw_vietnamese_text_reaches_encoder(): raise NotImplementedError("TDD stub: spy sees exactly 'phần mềm kế toán' — diacritics intact, NO prefix")
def test_icp_fit_v2_embed_vectors_are_unit_normalized(): raise NotImplementedError("TDD stub: scripted NON-unit seam response -> gemini_embed returns L2 norm ~= 1.0")
def test_icp_fit_v2_embed_retry_and_timeout(): raise NotImplementedError("TDD stub: timeout->success retries; attempts stop at _EMBED_MAX_ATTEMPTS; 4xx does not retry; planted PII absent from message and logs")
def test_icp_fit_v2_embed_timeout_is_pinned(): raise NotImplementedError("TDD stub: the embed client is constructed with _EMBED_TIMEOUT_S, not the 120s generate default (F-2)")
def test_icp_fit_v2_embed_batch_ceiling(): raise NotImplementedError("TDD stub: ceiling stops the pass at the DEFINED scope, emits icp_fit_v2_embed_ceiling_reached, makes no further seam calls")
def test_icp_fit_v2_embedder_unavailable_event(): raise NotImplementedError("TDD stub: flag ON, mock OFF, no key -> get_embedder() is None AND icp_fit_v2_embedder_unavailable fired")
def test_icp_fit_v2_pinned_constants_match_config(): raise NotImplementedError("TDD stub: EMBED_MODEL_NAME == settings.gemini_embedding_model and EMBED_DIM == settings.icp_fit_v2_embed_dim (C-4)")
def test_icp_fit_v2_no_client_at_import(): raise NotImplementedError("TDD stub: importing both v2 modules constructs no httpx client and no embedder (E3)")
def test_icp_fit_v2_no_pii_logs(): raise NotImplementedError("TDD stub: no fixture profile substring in any emitted structlog event")
def test_icp_fit_v2_no_network(): raise NotImplementedError("TDD stub: socket.socket raises, a full StubEmbedder scoring run still succeeds")
def test_module_imports_nothing_impure_v2(): raise NotImplementedError("TDD stub: AST purity guard #1 pinned to icp_fit_v2.py")
def test_embedder_imports_no_db(): raise NotImplementedError("TDD stub: AST purity guard #2 pinned to icp_fit_v2_embedder.py — no DB, no ORM, no direct httpx")
def test_single_egress_literal(): raise NotImplementedError("TDD stub: generativelanguage.googleapis.com appears only in gemini_client.py (grep --include='*.py')")
```

### Plan updates required (this contract does NOT apply them — the plan-supplement cycle does)

| # | What must change | Where in plan | Why |
|---|---|---|---|
| P1 | Resolve the async/sync seam and restate `EmbedderProtocol.encode` + `estimate_icp_fit_v2` signatures accordingly; add the fake-async-embedder integration gate | §Public Contracts (129, 131); steps 2, 3, 6, 14; §Verification Evidence | F-1 — otherwise the flag-ON production path cannot run while every gate is green |
| P2 | Pin `_EMBED_TIMEOUT_S`, `_EMBED_MAX_ATTEMPTS` and a backoff cap; state the per-site and per-sweep worst-case wall-clock bound | step 1; §Blast Radius "Highest-risk surface"; §Risks provider-hang row | F-2 — the stated mitigation is otherwise unquantified and the inherited default breaks the 60-minute staleness contract |
| P3 | Add the `taskType`-honored assertion to Item 0b′ | Item 0b′ param-shape bullet | C-1 |
| P4 | Instruct 0b′ to replace the fixture's HEADER block, not only its cosines | Item 0b′ "REUSE the existing fixture" bullet | C-2 |
| P5 | Define the call-ceiling scope and the aggregate daily budget | step 2 ceiling bullet; §Free-tier posture | C-3 |
| P6 | Add the constants-match-config assertion | step 9 unit-test list | C-4 |
| P7 | State the `GeminiError` message containment explicitly | step 1 transport bullet | C-5 |
| P8 | Record the "embed text is raw, not `clean_text`-ed, and why" decision | step 3 or §Gemini Embedding API | C-6 |
| P9 | Correct both grep-gates to `--include='*.py'` | step 9 single-egress bullet; step 17 serve-flag bullet; §Verification Evidence rows | C-7 |

### Execute-agent instructions (binding once the plan reaches PASS/CONDITIONAL)

| # | Instruction | Trigger condition |
|---|---|---|
| E1 | **The DSAR export payload DOES change with flags OFF.** `_row_to_dict` (`apps/api/routers/visitors_helpers.py:48–50`) reflects `obj.__table__.columns`, so `GET /api/v1/visitors/{site_id}/{visitor_id}/data/export` gains `"icp_fit_v2": null` the moment the column exists — flags irrelevant. Assert exactly that key appears with value `None` and that NO other key changed vs the pre-v2 baseline. Then record in the phase report that AC-3's "API responses identical" is scoped to DECLARED Pydantic response schemas; the DSAR export reflects table columns by design and is GDPR-correct to include the new key. Do NOT try to hide the column from the export. *(Carried verbatim from cycle 1 — STILL BINDING, unaffected by the pivot.)* | step 18 |
| E2 | **Gate the band assignment, not just the raw margin.** A ≥0.05 raw-cosine separation does not prove that after the affine rescale a `match` pair lands in `strong ICP fit` and an `unrelated` pair in `weak ICP fit`. Assert it over the ASSERTION half, inside 0b′ and mirrored in `test_icp_fit_v2_semantic_quality`. A `hi < lo` interval is a hard FAIL, never something to clamp around. *(STILL BINDING and load-bearing — this is the instruction that caught the degenerate inverted firmographics interval in the halted pass.)* | Item 0b′, then step 21 |
| E3 | Keep the Fully-Automated `test_icp_fit_v2_no_client_at_import`: import both v2 modules in a fresh interpreter and assert no `httpx` client and no embedder instance was constructed. AC-11's "boot delta ≈ 0" otherwise has no cheap standing guard. *(STILL BINDING, renamed from `no_session_at_import`.)* | step 9 |
| E7 | **Use the contract's disposable-lane command form.** `pytest` is not on PATH and `.venv/bin/pytest`'s shebang points at a stale `~/Downloads/retargeting user/...` interpreter. Use `scripts/e2e-disposable.sh icp -- .venv/bin/python3.11 -m pytest tests/e2e_disposable/test_icp_fit_v2_migration.py -q`. The `<lane> -- <cmd...>` shape is what tears the containers down afterwards (verified: unconditional `trap EXIT INT TERM`). *(STILL BINDING — unrelated to the pivot.)* | step 19 |
| E9 | **"Item N" means STEP N in the CURRENT numbering (0a, 0b′, then 1–23).** The checklist was renumbered by the pivot supplement. Every reference in the Acceptance-Criteria, Verification-Evidence and Risks tables was re-checked against that numbering by this contract and resolves correctly. *(The hash-guard half of the original E9 is VOID — no artifact exists.)* | throughout |
| E10 | **High-risk evidence pack.** Two high-risk classes are present: schema/migration, and **outbound third-party call on a shared periodic sweep** (the deploy/runtime footprint class died with the pivot). Before reporting DONE, write `risk-gate.json`, `verification.json` (the measured 0a / 0b′ numbers and each gate's result), and `review-decision.json` into `process/features/campaigns-outreach/active/icp-fit-semantic_18-08-26/harness/` — all three already exist from the halted pass and must be REWRITTEN for the new risk classes, not appended to. Do NOT flip `icp_fit_v2_enabled` or `icp_fit_v2_serve_enabled` in ANY environment — flag flips are separate operator actions after the AC-4 evidence is reviewed. *(STILL BINDING, risk class changed.)* | before reporting DONE |
| E-A | **Prove `taskType` is honored, not just `outputDimensionality`.** The reference marks top-level `taskType` deprecated in the SAME breath as `outputDimensionality`, but only the latter has an observable signature (`len(values)`). After the body shape resolves at 0b′, embed ONE fixed text twice — once with `SEMANTIC_SIMILARITY`, once with `CLASSIFICATION` — and assert the two vectors DIFFER. If they are identical, `taskType` is being silently dropped: record that fact, and do NOT treat quality-ladder rung (b) ("`task_type` variants") as available. ≈2 extra calls, inside the granted budget. | Item 0b′, immediately after the shape resolves |
| E-B | **Replace the calibration fixture's HEADER, not only its cosines.** `tests/unit/fixtures/icp_fit_v2_calibration.json` on disk still declares `"prefix": "query: "`, `"model_revision"`, `"model_sha256"`, `"tokenizer_sha256"`, and a degenerate `"rescale": {"firmographics": [0.9194, 0.8141]}` — all dead-ONNX metadata. At 0b′, DELETE `prefix` / `model_revision` / `model_sha256` / `tokenizer_sha256` and write `model_name`, `task_type`, `output_dimensionality`, and the winning body shape in their place. The 48 pairs, their labels, their `split` assignment and `margin_bar: 0.05` are NOT re-authored. Then have the live leg assert the fixture header matches the module's pinned constants, so the two can never drift apart silently. | Item 0b′ |
| E-C | **Define the call-ceiling's scope before implementing it.** `icp_fit_v2_embed_max_calls_per_sweep` is ambiguous: per SITE or per scheduler RUN. Per-run at N ≈ 25 sites and a default of 20 silently leaves the last sites unscored on every sweep, deterministically the same sites by iteration order — the "silently scores nothing" class this repo has been burned by twice. Per-site makes the aggregate budget 25 × 20 = 500 calls/sweep × 24 sweeps/day. Pick one, rename the setting if the chosen scope is per-site, state the resulting worst-case daily call volume in the plan, and pin the scope in `test_icp_fit_v2_embed_batch_ceiling` (drive TWO sites in one test and assert the counter behaves as declared). | step 2, before step 14 |
| E-D | **One assertion for the duplicated pins.** `EMBED_MODEL_NAME` / `EMBED_DIM` live in the pure module; `gemini_embedding_model` / `icp_fit_v2_embed_dim` live in config and are what actually drive the request. Add `test_icp_fit_v2_pinned_constants_match_config` asserting both pairs are equal. Without it a config override silently embeds at a dimensionality the rescale constants were never derived at. | step 9 |
| E-E | **Keep the `GeminiError` message provider-status-only.** `_post_generate` (`gemini_client.py:74–86`) folds `resp.json()["error"]["message"]` (falling back to `resp.text[:200]`) into the raised message. That string is untrusted and a provider MAY echo the offending input. In `gemini_embed`, include the HTTP status and a short fixed reason ONLY — do not interpolate the provider body. The containment that already exists (every `except` in the v2 path logs `error=type(exc).__name__` and structural counts only, never `str(exc)`) is the second layer, not the first. Prove it: `test_icp_fit_v2_embed_retry_and_timeout` scripts a 4xx whose body contains a planted PII string and asserts it appears in neither the raised message nor any captured event. | step 1, step 9 |
| E-F | **Write down the `prompt_safety` decision for embed text.** SPEC AC-9 says `clean_text` / `wrap_untrusted` conventions "apply to any embed text that could carry hostile content"; the plan instead requires the RAW field text (diacritics intact, no prefix) and pins that with a spy test. These are reconcilable — an embedding endpoint follows no instructions, so prompt injection is not a live threat vector there, and `clean_text` would only strip `<>` — but the plan never states the decision. Record it explicitly in the phase report and in `icp_fit_v2.py`'s module docstring: embed text is raw; injection defense remains where it matters (`test_icp_fit_v2_adversarial_injection` proves hostile persona text never reaches verdict output). | step 3 |
| E-G | **Both grep-gates need `--include='*.py'`.** Verified: the bare `grep -rn "generativelanguage.googleapis.com" apps/` prints `Binary file apps/api/services/__pycache__/gemini_client.cpython-311.pyc matches` today, so the gate as written is either noisy or, read strictly ("lists no other source file"), a false failure. Use `grep -rn --include='*.py' …` for BOTH the single-egress gate and the `icp_fit_v2_serve_enabled` containment gate. | step 9, step 17 |

### Pivot Reconciliation of E1–E10 (carried forward)

| # | Verdict | Disposition in THIS contract |
|---|---|---|
| E1 — DSAR export gains `icp_fit_v2: null` | STILL BINDING | Re-issued verbatim above; trigger renumbered to step 18 |
| E2 — gate the rescaled BAND assignment | STILL BINDING, load-bearing | Re-issued above; trigger renumbered to Item 0b′ then step 21 |
| E3 — no-load-at-import guard | STILL BINDING, renamed | Re-issued above as `test_icp_fit_v2_no_client_at_import`; trigger step 9 |
| E4 — RSS over-cap is a hard STOP | VOID BY PIVOT | No resident model, tokenizer or session. Its spirit (a measured resource failure is a STOP, not a ladder trigger) lives in Item 0b′'s margin-failure branch. E4 is also the instruction that correctly halted EXECUTE pass 1 |
| E5 — fix the `pip download --platform` tags | VOID BY PIVOT | Item 0a installs nothing; its historical ledger is preserved in §Execution Notes |
| E6 — ISA-drift branch for the rescale constants | VOID BY PIVOT | The provider computes the embedding; there is no local ISA. **Superseded by provider-side drift**, carried in amended AC-6 with its own re-probe recipe; the backlog stub is re-scoped, not dropped |
| E7 — disposable-lane command not executable as written | STILL BINDING | Re-issued above; trigger renumbered to step 19 |
| E8 — pin the model artifact's in-image path | VOID BY PIVOT | No artifact, no `COPY`, no path; the Dockerfile is not touched |
| E9 — hash guard placement / "Item N" is a STEP number | PARTLY VOID | Hash-guard half VOID. Step-numbering half STILL BINDS and was re-verified against the renumbered checklist by this contract |
| E10 — high-risk evidence pack; do not flip either flag | STILL BINDING, risk class changed | Re-issued above: schema/migration + outbound third-party call on a shared sweep |

**Also void by the pivot:** the `from_pretrained` grep-gate (replaced by single-egress), the corrupted-artifact hash tests, the real-embedder socket-raise leg, `scripts/measure_icp_fit_v2_footprint.py` and every row referencing it, and the AC-11 image / RSS / cold-start rows. Cycle-1 concerns C-4, C-5, C-6, C-8, C-10 are void by the pivot; C-1, C-2, C-3, C-7, C-9 were CLOSED by the pivot supplement (verified present in plan text above) and are not re-raised. Every concern in THIS contract is newly identified against the pivoted plan.

### Backlog artifacts to create at closeout

| Artifact | Location | What it tracks |
|---|---|---|
| `icp-fit-v2-provider-drift_NOTE_18-08-26.md` | `process/features/campaigns-outreach/backlog/` | Provider-side drift behind the stable model name `gemini-embedding-001`; carries the amended-AC-6 re-probe recipe verbatim; recalibration is a hard prerequisite of ANY future `icp_fit_v2_serve_enabled` cutover. **This stub is what keeps AC-6's Known-Gap a recorded RESIDUAL rather than a silent terminal PASS.** (Re-scoped from the void `icp-fit-v2-rescale-isa-drift`.) |
| `pytest-socket-lane-wide-network-block_NOTE_18-08-26.md` | `process/features/campaigns-outreach/backlog/` | Adopt `pytest-socket` + `--disable-socket` so the unit lane can claim a lane-wide network guarantee instead of per-test `socket.socket` monkeypatching. Higher value after the pivot — the module now legitimately reaches the network |
| `live-provider-authorization-mechanism_NOTE_18-08-26.md` | `process/features/campaigns-outreach/backlog/` | Item 0b′ is the repo's first in-plan `cost-class: needs-live-provider` probe; the authorization gate is currently PROSE, not a mechanism. A reusable marker/guard (like the non-skip grep guard) would make it enforceable |

### Open gaps

Two FAILs, seven CONCERNs. The FAILs are BLOCKING and are NOT offered as accepted-gap candidates. The CONCERNs are enumerated as accepted-gap candidates for the orchestrator/user — this agent does not self-accept its own verdict.

- **F-1 (BLOCKING):** sync `EmbedderProtocol.encode` cannot await the async `gemini_embed`; every gate passes with `StubEmbedder`, so the defect surfaces only flag-ON in production. Resolution: P1.
- **F-2 (BLOCKING):** the embed timeout/retry budget is unpinned and the inherited house default (120 s × 3 + backoff ≈ 366 s per hung call, 25 sites strictly sequential, 60-minute sweep interval) breaks the sweep's documented staleness bound. Resolution: P2.
- C-1: `taskType` honored-ness never asserted, though the docs deprecate it alongside `outputDimensionality`. Resolution: P3 + E-A.
- C-2: the on-disk calibration fixture retains dead-ONNX header metadata (`prefix: "query: "`, both SHA-256s, the HF revision) and a degenerate `rescale` interval; the plan instructs only cosines and constants to be rewritten. Resolution: P4 + E-B.
- C-3: the call ceiling's scope (per-site vs per-scheduler-run) is undefined; one reading silently under-covers sites, the other leaves the aggregate budget unstated. Resolution: P5 + E-C.
- C-4: two sources of truth for model name and dimensionality, with no gate asserting they agree. Resolution: P6 + E-D.
- C-5: `GeminiError` folds the provider's untrusted `error.message` into the raised message; bounded by type-name-only logging, but the plan's own "must not echo input text" rule is not mechanically delivered. Resolution: P7 + E-E.
- C-6: SPEC AC-9's `prompt_safety` clause has no plan decision or gate for embed text. Resolution: P8 + E-F.
- C-7: both grep-gates match `__pycache__` binaries as written. Resolution: P9 + E-G.

`known-gap: documented` items (residuals, not blockers, each requiring a backlog stub): provider-side model drift behind the stable model name (amended AC-6, re-probe recipe written); the absence of a lane-wide network block (per-test `socket.socket` monkeypatching plus both AST purity guards plus the single-egress grep-gate is the honest substitute, and no row claims more); the 48-pair calibration mini-set's generalization to real visitor text.

### What this coverage does NOT prove

- **Nothing is proven yet.** No v2 source code exists; every row above is a gate this plan will BUILD (gap-resolution B). This contract gates EXECUTE — it does not report results.
- The unit lane proves scoring logic with a STUB embedder. It says nothing about real embedding quality, real provider latency, or real provider error shapes.
- `test_icp_fit_v2_flag_on_persists` proves the WRITE PATH persists (the silent-no-op killer) using `StubEmbedder` — it proves nothing about score quality, and (until the F-1 gate is added) nothing about whether an ASYNC embedder can run at all on that path.
- The AC-5 margin, if 0b′ clears it, proves separation on 48 hand-authored pairs at ONE point in time against a hosted endpoint. It does not prove generalization to real visitor text, does not prove the ranking is useful, and — per amended AC-6 — cannot prove immunity to provider-side drift.
- The `len(values) == 768` assertion proves the DIMENSIONALITY was honored. Until E-A lands, nothing proves the `taskType` was honored, so `EMBED_TASK_TYPE` may be a pinned string with no effect.
- The `information_schema` migration round-trip proves DDL reversibility on a disposable Postgres. It proves nothing about the PROD apply: prod alembic head is `b7e3c9a4f215`, several revisions behind local `c5a91f3e07d4`, and Railway auto-applies `alembic upgrade head` on every deploy boot — so the next push of `main` applies this migration AND every intervening one to production. Schema-applied ≠ feature-enabled; both flags stay OFF.
- The single-egress grep-gate proves a literal string appears in one file. It does not prove no other outbound call exists — a different host literal, or a URL assembled from parts, would pass it. The AST purity guards are what make that class structurally hard.
- No gate exercises the reserved `icp_fit_v2_serve_enabled` cutover path — by design, it is declared and read by nothing; the grep-gate proves only that.
- No gate measures the v2 pass's contribution to sweep wall-clock, and none will until F-2's pinned-timeout assertion lands. Query-count bound (== 4) is measured on the v2 pass in isolation; with BOTH flags ON the sweep does 6 bounded reads + 2 writes per site (deliberate duplication, required by AC-1's zero-diff guarantee), accepted at N ≈ 25 sites and not load-tested.
- No gate proves the free-tier posture holds. The static Gemini docs no longer publish a per-model embedding RPM; the per-sweep ceiling is the only enforcement, and until C-3 is resolved its scope — and therefore the real daily call volume — is undefined.
- No Hybrid row has been RUN. Docker containers are down at contract time (measured), and the live-provider legs additionally await explicit user spend authorization.

Gate: BLOCKED (2 FAILs — F-1 async/sync seam, F-2 unpinned sweep timeout budget; 7 CONCERNs routed to P3–P9 / E-A–E-G)
Accepted by: NOT APPLICABLE — the gate is BLOCKED and a BLOCKED gate cannot be accepted. This agent does not self-accept its own verdict (STOP-BLOCK). Accepted-gap candidates, offered by name for the CONCERNs only, and only once the FAILs are closed: C-1 taskType honored-ness, C-2 stale fixture header, C-3 ceiling scope, C-4 duplicated pins, C-5 provider-echoed error message, C-6 prompt_safety decision, C-7 grep-gate `__pycache__` match. The two FAILs are NOT offered for acceptance.

---

## Autonomous Goal Block

```
SESSION GOAL: Build icp_fit v2 — a semantic SHADOW ICP-fit scorer via the HOSTED Gemini embedding API (gemini-embedding-001, task_type SEMANTIC_SIMILARITY, output_dimensionality 768) as a NEW sibling module beside the untouched v1, writing a new nullable visitors.icp_fit_v2 column behind two flags that both default OFF. The local-ONNX design is DEAD (measured: RSS 418 MB vs a 300 MB cap; margin failed all 3 slices).
Charter + umbrella plan: N/A — single plan.
Autonomy: /goal autonomous execution. Self-decide at reversible gates; write reports, notes and plan updates without approval. Do NOT flip either feature flag in any environment. Do NOT push, deploy, or run alembic against any non-localhost DSN.
Hard stop conditions / safety constraints:
- CURRENT STATE IS BLOCKED (2 FAILs). Do NOT enter EXECUTE. Next action: plan-supplement (P1-P9), then PVL re-runs from V1.
- F-1: EmbedderProtocol.encode is declared sync but must await the async gemini_embed inside the aggregator's already-running loop. Every gate injects StubEmbedder, so all gates pass green while the flag-ON production path cannot run. Resolve in plan text first.
- F-2: the embed timeout/retry budget is unpinned. The house shape it copies is 120s x 3 attempts + backoff (~366s per hung call); the sweep runs sites strictly sequentially on a 60-minute interval, so a provider hang can stall it ~2.5h and break the documented staleness bound. Pin the constants and state the aggregate bound before EXECUTE.
- Item 0b' is cost-class needs-live-provider. Do NOT spend Gemini API calls without EXPLICIT user authorization to use GEMINI_API_KEY for the probe. Choosing option B was an approach decision, not a spend authorization. Under /goal this is NOT auto-granted.
- Any 0b' slice missing the 0.05 per-slice margin, a degenerate (hi < lo) rescale interval, or a failed E2 band check -> ladder (dim 768->1536->3072, then task_type variants); still failing -> STOP and ask. Never renegotiate the bar. If firmographics fails again the suspect is that dimension's TEXT COMPOSITION, not the model.
- git diff on requirements.txt or Dockerfile becoming NON-empty -> STOP. Zero new deps, no artifact, is the pivot's premise. Both empty today.
- Any alembic or DB command without DATABASE_URL pinned inline to localhost -> STOP. The repo .env points at Supabase PRODUCTION and migrations/env.py has no local-host guard.
- Editing apps/api/services/icp_fit.py or tests/unit/test_icp_fit.py -> STOP. AC-1 requires an empty git diff --stat on both.
- Flipping icp_fit_v2_enabled or icp_fit_v2_serve_enabled anywhere -> STOP. Separate operator action after AC-4 evidence review.
- Docker containers are DOWN (measured 19-08-26: sock exists, nothing on 5433/6379). Restarting Docker Desktop is a USER action; hold the Hybrid gates, never mark them known-gap.
Next phase: PLAN-SUPPLEMENT (P1-P9 in the validate-contract), then RE-RUN PVL from V1. NOT EXECUTE.
Validate contract: inline in plan (## Validate Contract) — Gate: BLOCKED, generated-by outer-pvl, dated 2026-08-18.
Execute start (only after a PASS/CONDITIONAL contract): fully-auto -> `.venv/bin/python3.11 -m pytest tests/unit -m unit -q`; `git diff --stat apps/api/services/icp_fit.py tests/unit/test_icp_fit.py`, `git diff requirements.txt`, `git diff Dockerfile` (all empty); `grep -rn --include='*.py' "generativelanguage.googleapis.com" apps/` (gemini_client.py only). Hybrid -> `.venv/bin/python3.11 -m pytest tests/ -m integration -q` (PG :5433 + Redis :6379, ONE pytest process); `scripts/e2e-disposable.sh icp -- .venv/bin/python3.11 -m pytest tests/e2e_disposable/test_icp_fit_v2_migration.py -q`. Non-skip live gate -> `... -m pytest tests/unit/test_icp_fit_v2_live_api.py -rs -q -k "semantic_quality or determinism" 2>&1 | tee /tmp/icpv2_live.log` then `grep -qE "^2 passed" /tmp/icpv2_live.log && ! grep -q "skipped" /tmp/icpv2_live.log`. High-risk pack: yes (E10).
```

---

## Execution Notes (EXECUTE pass 1 — 19-08-26) — HALTED AT ITEM 0b — **ONNX PATH FORMALLY DEAD**

> **STATUS: HISTORICAL RECORD.** Everything in this section describes the local-ONNX design that the
> user-approved pivot (option B, 18-08-26) replaced. It is retained verbatim as evidence, not as
> instructions. **Do not re-run any gate described below.** The 280 MB linux/amd64 dependency ledger,
> the SHA-256 artifact pins, the e5 prefix strings and the fallback ladder are all dead. The two
> measurements that killed the approach — RSS 418.2 MB and the three-slice margin failure — are the
> justification for the pivot and are the reason the checklist above no longer contains an ONNX step.

**Outcome: Item 0a PASSED. Item 0b FAILED on two independent gates. EXECUTE stopped before any
integration code was written, per the plan's fail-fast ordering and execute-agent instruction E4.**

### Constants produced

| Constant | Value |
|---|---|
| HF commit revision (pinned) | `614241f622f53c4eeff9890bdc4f31cfecc418b3` |
| `MODEL_ARTIFACT_SHA256` | `dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88` |
| model bytes / MiB | 118 346 824 B / 112.86 MiB (`onnx/model_qint8_avx512_vnni.onnx`) |
| `TOKENIZER_SHA256` | `0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39` |
| tokenizer bytes / MiB | 17 082 730 B / 16.29 MiB (`tokenizer.json`) |
| e5 prefix — visitor side | `"query: "` (trailing space) |
| e5 prefix — ICP side | `"query: "` (trailing space) |
| model-card source (verbatim, README.md L18452 of the pinned revision) | *"Use \"query: \" prefix for symmetric tasks such as semantic similarity, bitext mining, paraphrase retrieval."* |
| resolved deps (linux/amd64) | `onnxruntime==1.29.0`, `numpy==2.4.6`, `tokenizers==0.21.4` |

### Item 0a — measured MB ledger (linux/amd64, E5-corrected additive platform tags) — **PASS**

| Item | Measured |
|---|---|
| `onnxruntime` 1.29.0 | 61 MB |
| `numpy` 2.4.6 | 58 MB |
| `tokenizers` 0.21.4 | 11 MB |
| `huggingface_hub` 0.36.2 + `hf_xet` 1.6.0 | 16 MB (**cannot be excluded — see deviation D-1**) |
| transitive (protobuf, pyyaml, flatbuffers, requests, urllib3, certifi, idna, charset-normalizer, fsspec, filelock, packaging, tqdm, typing-extensions) | ~5 MB |
| **deps subtotal (`du -sm unpacked/`)** | **151 MB** |
| model artifact | 112.86 MB |
| `tokenizer.json` | 16.29 MB |
| **TOTAL vs the 300 MB cap** | **280.15 MB — PASS, ≈19.9 MB headroom** |

### Item 0b — AC-5 per-slice margin vs the PRE-COMMITTED 0.05 bar — **FAIL (all three slices)**

Assertion half only; the bar was written in the plan before the probe ran and was not adjusted.

| Slice | min(match) | max(unrelated) | margin | verdict |
|---|---|---|---|---|
| EN↔EN | 0.8255 | 0.8742 | **−0.0488** | FAIL (inverted) |
| VI↔EN | 0.8367 | 0.8225 | **+0.0143** | FAIL |
| VI↔VI | 0.9016 | 0.8744 | **+0.0272** | FAIL |

Per label/slice cosine stats (all 48 pairs):

| Slice | label | n | min | median | max |
|---|---|---|---|---|---|
| EN-EN | match | 8 | 0.8255 | 0.8885 | 0.9429 |
| EN-EN | near | 4 | 0.8364 | 0.8507 | 0.8898 |
| EN-EN | unrelated | 4 | 0.8177 | 0.8425 | 0.8742 |
| VI-EN | match | 8 | 0.8316 | 0.8466 | 0.8653 |
| VI-EN | near | 4 | 0.8033 | 0.8304 | 0.8391 |
| VI-EN | unrelated | 4 | 0.7850 | 0.8200 | 0.8351 |
| VI-VI | match | 8 | 0.8727 | 0.9082 | 0.9267 |
| VI-VI | near | 4 | 0.8445 | 0.8734 | 0.8847 |
| VI-VI | unrelated | 4 | 0.8057 | 0.8459 | 0.9019 |

Diagnosis: e5-small compresses every pair into a narrow 0.78–0.94 band, so *surface* parallelism
dominates *meaning*. The firmographics pairs are the clearest case — `"tiệm bánh mì, 1-10 nhân viên"`
vs `"sản xuất chất bán dẫn, hơn 1000 nhân viên"` scores **0.9019**, higher than the genuine match
`"phần mềm kế toán, 11-50 nhân viên"` ↔ `"accounting SaaS, small business"` at **0.8316**, because
both unrelated strings share the `"<industry>, <N> employees"` shape. The role dimension behaves
correctly; the firmographics dimension does not.

### Derived (lo, hi) rescale constants — derivation half only

| Dimension | min match (deriv) | max unrelated (deriv) | span | (lo, hi) |
|---|---|---|---|---|
| role | 0.8435 | 0.8207 | +0.0228 | (0.8150, 0.8492) — well formed |
| firmographics | 0.8316 | 0.9019 | **−0.0703** | (0.9194, 0.8141) — **DEGENERATE, hi < lo** |

### Item 0b (E2) — rescaled-band check on the assertion half — **FAIL (7 of 18)**

`role`: 6/6 correct (matches → 100.0, unrelated → 0.0–7.9). `firmographics`: every assignment is
noise because the interval is inverted — e.g. a VI↔VI **match** scores 16.9 (weak) while a VI↔EN
**unrelated** scores 92.1 (strong). This is precisely the failure mode E2 was added to catch.

### Item 0b (E4) — RSS spot-measure vs the 300 MB cap — **FAIL — HARD STOP**

Steady-state RSS via `ps -o rss=`, arm64, CPUExecutionProvider:

| Stage | RSS |
|---|---|
| baseline interpreter | 28.5 MB |
| after `import onnxruntime, tokenizers` | 46.7 MB |
| after `Tokenizer.from_file(...)` | **334.5 MB** |
| after ORT `InferenceSession(...)` | 475.5 MB |
| steady state after one encode | 464.9 MB |
| **delta vs post-import baseline** | **418.2 MB vs the 300 MB cap** |
| peak `maxrss` | 480.8 MB |

The dominant cost is **the tokenizer, not the model**: a 16.3 MB `tokenizer.json` inflates to roughly
288 MB resident (the XLM-R 250k-entry vocab as Rust structures). The ONNX session adds a further
≈141 MB. Per **E4** this is a hard STOP: the D-1 fallback ladder is quality-only and cannot reduce
resident memory, and every D-1 alternate (fp16 e5-small, `paraphrase-multilingual-MiniLM-L12-v2`) is
the same XLM-R architecture with the same 250k vocabulary — the ≈288 MB tokenizer cost is common to
all of them and is not addressable by swapping the ONNX weights.

### Why the D-1 fallback ladder was NOT run

Both remaining rungs share the XLM-R tokenizer that causes the RSS failure, so neither can clear E4's
cap; and E4 forbids running the ladder for a resource over-cap regardless. Running it would have
burned a further ~250 MB of downloads to re-confirm a failure the measurement already explains.

### What this pass did NOT touch

`icp_fit.py` and `tests/unit/test_icp_fit.py` have an **empty** `git diff --stat` (AC-1 intact).
No `config.py` flag, no `visitor.py` column, no migration, no `visitor_aggregator.py` hook, no
`requirements.txt` pin and no `Dockerfile` change was written. Neither feature flag exists, so
neither can be flipped.

### Deviations

| # | Deviation | Reason |
|---|---|---|
| D-1 | `huggingface_hub` **cannot** be dropped from the runtime closure, contradicting §Model Artifact Distribution and Item 0a's ledger. `tokenizers` hard-depends on it at every version. Resolved by pinning `tokenizers==0.21.4`, whose requirement is `huggingface-hub>=0.16.4,<1.0` → hub 0.36.2, which uses `requests` and therefore does NOT hit the `httpx==0.27.2` conflict. `tokenizers>=0.22` widens to `hub<2.0`, resolves to 1.28.0, and DOES conflict. Cost: +16 MB, absorbed inside the cap. | within blast radius (`requirements.txt` is a declared touchpoint); the plan's premise was factually wrong and the correction keeps the gate honest |
| D-2 | The 0b probe was run from a scratch script rather than repo code, so that no integration code existed before the fail-fast gates resolved (plan's explicit ordering). Only the fixture JSON was written into the repo. | plan ordering requirement |
| D-3 | `var/models/` added to `.gitignore` (the plan names a "gitignored `var/models/`" but the entry did not exist). | plan-sanctioned, prevents a 113 MB binary entering git |

### Files created / modified in this pass

- `tests/unit/fixtures/icp_fit_v2_calibration.json` (new — 48 labeled pairs, disjoint
  derivation/assertion halves, recorded per-pair cosines, derived rescale constants)
- `.gitignore` (modified — `var/models/`)
- `harness/risk-gate.json`, `harness/verification.json`, `harness/review-decision.json` (new, E10)
- `var/models/*` (gitignored local artifacts, not repo content)

### Decision required from the user

The measured facts, not opinions:

1. **RSS 418 MB against a 300 MB cap** — architectural, not tunable, and shared by every D-1 rung.
2. **Zero usable cross-lingual margin on this fixture** — e5-small's cosine band is too compressed
   for `"<industry>, <N> employees"`-shaped strings to separate.

Options, all of which are user decisions per the plan's hard-stop branch: raise the RSS cap
substantially (≈500 MB) AND accept a redesign of the firmographics dimension; or drop Vietnamese and
use a small English-only model with a far smaller vocabulary; or abandon the local-embedding approach
for this dimension. The plan cannot proceed on any of these without an explicit choice.

---

## Pivot Record (PLAN-SUPPLEMENT, PVL cycle 2 — 19-08-26)

**What happened.** EXECUTE pass 1 halted at Item 0b on two independent measured failures. The user
reviewed the measurements and chose **option B: replace the local ONNX embedder with the hosted
Gemini embedding API.** This supplement rewrote the plan onto that decision and amended SPEC AC-6,
AC-9, AC-11 and AC-12 accordingly. AC-5's margin bar was deliberately NOT renegotiated.

**Survives the pivot (verbatim, not re-derived):** D-2 per-dimension pairs; D-3 shadow column +
reserved serve flag; D-4 recompute-per-sweep; D-5 calibrated affine rescale; the `EmbedderProtocol` +
`StubEmbedder` seam; `tests/unit/fixtures/icp_fit_v2_calibration.json` (48 pairs, disjoint
derivation/assertion halves, already on disk); the per-slice ≥0.05 margin bar; the E2 band check; the
migration; and every strengthened integration test from PVL cycle 1.

**Dies with the pivot:** `onnxruntime` / `numpy` / `tokenizers`; the 118 MB model artifact and the
17 MB tokenizer; the Docker build stage and `requirements.txt` edit; the image-size, cold-start and
RSS caps; both SHA-256 artifact hash constants and their guard; the e5 `query: ` prefix convention;
the arm64-vs-x86-64 kernel caveat and the linux/amd64 re-check; `scripts/measure_icp_fit_v2_footprint.py`;
the `from_pretrained` grep-gate; and the D-1 local-model fallback ladder.

**Renamed seams (grep for these when reading older sections):** `try_get_session()` → `get_embedder()`;
`icp_fit_v2_artifact_hash_mismatch` → `icp_fit_v2_embedder_unavailable`;
`test_icp_fit_v2_no_session_at_import` → `test_icp_fit_v2_no_client_at_import`;
`test_icp_fit_v2_model_load_failure_skips_pass` → `test_icp_fit_v2_embedder_unavailable_skips_pass`;
`tests/unit/test_icp_fit_v2_real_model.py` → `tests/unit/test_icp_fit_v2_live_api.py`.

**Net posture change.** The plan traded a *deployment-footprint* risk class for an
*outbound-third-party-call-on-a-shared-sweep* risk class, and traded a *SHA-pinned artifact*
determinism guarantee for a *pinned-model-name + recorded-evidence* one with a named drift residual.
Both trades are user-approved and are stated explicitly in the amended SPEC rather than buried.

**Backlog stubs required at closeout (supersedes the stale list inside the Validate Contract):**

| Artifact | Location | What it tracks |
|---|---|---|
| `icp-fit-v2-provider-drift_NOTE_18-08-26.md` | `process/features/campaigns-outreach/backlog/` | **Re-scoped from `icp-fit-v2-rescale-isa-drift`.** Provider-side drift behind the stable model name `gemini-embedding-001`; carries the amended-AC-6 re-probe recipe; recalibration is a hard prerequisite of any future `icp_fit_v2_serve_enabled` cutover. This stub is what keeps AC-6's Known-Gap a recorded RESIDUAL rather than a silent terminal PASS. |
| `pytest-socket-lane-wide-network-block_NOTE_18-08-26.md` | `process/features/campaigns-outreach/backlog/` | Adopt `pytest-socket` + `--disable-socket` so the unit lane can claim a lane-wide network guarantee. **Higher value after the pivot** — the module now legitimately reaches the network. |
| ~~`icp-fit-v2-image-headroom_NOTE_18-08-26.md`~~ | — | **VOID BY PIVOT** — there is no image delta to have headroom under. |

**Immediate next action:** re-run PVL. The `## Validate Contract` above is stale.

---

## Supplement Record (PLAN-SUPPLEMENT, PVL cycle 3 — 19-08-26)

Applied every gap from the post-pivot validate (`Gate: BLOCKED` — 2 FAILs / 7 CONCERNs → P1–P9).
The `## Validate Contract` section was deliberately **NOT** edited; the next PVL pass owns it.

| Gap | Resolution applied | Where |
|---|---|---|
| **F-1** sync `encode` over an async transport | **Hoist chosen (validate's preferred option b).** The async transport stops at `GeminiEmbedder.embed()`; `_score_icp_fit_v2_for_site` collects the site's texts, awaits ONE batched embed, builds a `dict[str, tuple[float, ...]]`, and passes `DictEmbedder(mapping)` into the still-sync, still-pure `estimate_icp_fit_v2`. `EmbedderProtocol` is re-declared as a text→vector RESOLUTION seam only. New public `collect_embed_texts()` + `DictEmbedder`. | §Touchpoints, §Public Contracts, steps 2, 3, 6, 14 |
| **F-1 gate** | NEW integration test `test_icp_fit_v2_flag_on_async_embedder` — real `async def` embedder inside the running loop, asserts persistence AND exactly one awaited embed per site | step 18, §Verification Evidence, AC-4 |
| **F-2** unpinned timeout budget | Pinned `_EMBED_TIMEOUT_S = 10.0`, `_EMBED_MAX_ATTEMPTS = 2`, `_EMBED_BACKOFF_CAP_S = 1.0` as SEPARATE constants (not the generate path's 120 × 3); NEW `test_icp_fit_v2_embed_timeout_is_pinned` | step 1, step 9 |
| **F-2** aggregate bound | Worst case stated: **≈21 s/site, ≈8 min 45 s/sweep at N ≈ 25 vs the 60-min interval** (≈15 %); the contradicted "cannot stall beyond the timeout" wording replaced with the arithmetic and its residual | §Blast Radius, §Risks |
| C-1 `taskType` honored-ness | 0b′ embeds one fixed text under two task types and asserts the vectors DIFFER; identical ⇒ ladder rung (b) unavailable | Item 0b′ |
| C-2 stale fixture header | 0b′ DELETES `prefix` / `model_revision` / both SHA-256s and the degenerate `rescale`, WRITES `model_name` / `task_type` / `output_dimensionality` / `body_shape`; live leg asserts header == module constants | Item 0b′, step 21 evidence |
| C-3 ceiling scope | Decided **per-SCHEDULER-RUN AGGREGATE**; default raised 20 → **64** (a 20-default would deterministically clip the same tail sites); worst-case **1,536 calls/day**; ceiling test drives TWO sites | §Free-tier posture, steps 2, 9, 11 |
| C-4 duplicated pins | NEW `test_icp_fit_v2_pinned_constants_match_config` | step 9, AC-6 |
| C-5 provider-echoed error text | `GeminiError` = **status code + fixed reason string only**, never `error.message` / `resp.text`; retry test scripts a 4xx body carrying planted PII and asserts it is absent from the raised message and every log event | step 1, step 9 |
| C-6 `prompt_safety` for embed text | **Decision recorded plan-side:** embed text is sent RAW — an embedding endpoint executes no instructions, so the injection surface is zero by construction, and `clean_text` would mutate the exact text the constants were derived from. Written into step 3 and mandated in the module docstring. **No SPEC edit needed** — AC-9's clause is conditional on hostile content being actionable, which it is not here. | step 3 |
| C-7 grep-gates match `__pycache__` | Both gates now `grep -rn --include='*.py'` | steps 9, 17, §Verification Evidence, AC-3/AC-9 rows |

Fail-fast ordering (0a → 0b′ → 1–23) and the checklist numbering are unchanged; no step was renumbered.
