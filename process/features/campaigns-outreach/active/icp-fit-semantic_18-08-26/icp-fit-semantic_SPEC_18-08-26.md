---
name: spec:icp-fit-semantic
description: "Product-discovery SPEC for icp_fit v2 — semantic ICP-fit scoring via a small local CPU embedding model (ONNX int8), a NEW flag-gated module alongside the untouched keyword-based v1, default OFF, zero paid-API calls, PII stays on-server"
date: 18-08-26
feature: campaigns-outreach
metadata:
  node_type: spec
  type: spec
---

# icp_fit v2 — Semantic ICP-Fit Scoring (Local CPU Embedding Model) — SPEC

**Status:** LOCKED pending user review
**Task folder:** `process/features/campaigns-outreach/active/icp-fit-semantic_18-08-26/`
**Predecessor:** icp_fit v1 (deterministic keyword scorer), shipped in the marketing-claims-gap program 16–17-08-26.

---

> **PIVOT AMENDMENT — USER-APPROVED (option B, 18-08-26).** The local ONNX embedder named throughout
> the pre-pivot prose is **DEAD**. Item 0b measured RSS **418.2 MB against the 300 MB cap** — the
> XLM-R 250k-entry tokenizer alone is ≈288 MB resident and is shared by EVERY fallback rung — and the
> AC-5 margin failed on all three slices (EN↔EN inverted at −0.0488; template shape beat meaning: an
> unrelated firmographics pair scored 0.9019 against 0.8316 for the canonical match). The user chose
> **option B: a hosted Gemini embedding API** (`gemini-embedding-001`) instead of a local model.
>
> **AC-6, AC-9, AC-11 and AC-12 below are AMENDED and are authoritative.** AC-1–AC-5, AC-7, AC-8,
> AC-10 and AC-13 are UNCHANGED — AC-5's margin bar in particular is model-agnostic by construction,
> which is the whole point of the calibration fixture.
>
> Prose written BEFORE the pivot — the Summary, US-4, "What The User Wants", Flow diagram,
> Constraints and Background sections — still says "runs locally on the server's CPU", "no visitor
> data leaves the server", and "zero third-party data sharing". **Where that prose conflicts with
> amended AC-9 / AC-11 / AC-12, the amended ACs win.**

## Summary

Beam scores each identified visitor against the site owner's Ideal Customer Profile (ICP) so the owner knows who is worth outreach. Today's scorer (v1) only matches literal keywords — a visitor from a "phần mềm kế toán" (accounting software) company scores zero against an ICP that says "accounting SaaS", even though they are the same thing. This SPEC defines v2: a second, independent scorer that understands *meaning*, not just spelling, by running a small open-source embedding model locally on the server's CPU. No visitor data leaves the server, no paid API is called, and nothing about v1 changes. v2 ships behind its own feature flag, default OFF, so turning it on is a deliberate operator decision after evidence is in.

---

## User Stories / Jobs To Be Done

- **US-1 (ranking):** As a site owner, I want visitors ranked by how well they *actually* fit my ICP — including when their job title or industry is phrased differently (or in a different language) from how I wrote my ICP — so that the best-fit leads surface at the top instead of scoring zero on a wording mismatch.
- **US-2 (cross-language reality):** As a site owner with Vietnamese-and-English content and visitors, I want "kế toán" and "accounting" to count as the same concept, so my fit scores reflect my real market rather than my ICP's language choice.
- **US-3 (copy accuracy):** As a site owner reading a visitor detail page or an AI-drafted outreach message, I want the fit verdict ("strong fit" / "partial fit" / "weak fit") to stay in the same trusted three-band vocabulary, so improved scoring never leaks raw profile strings or new unvetted wording into what I read or send.
- **US-4 (cost & privacy):** As the operator (solo founder), I want smarter scoring with zero marginal per-visitor cost and zero third-party data sharing, so scoring every visitor is free and GDPR exposure does not grow.
- **US-5 (safe rollout):** As the operator, I want v2 fully inert until I flip its flag — with v1 behavior byte-identical while it's off — so a bad model or bad thresholds can never silently degrade what customers see today.

---

## What The User Wants (Behavioral Outcomes)

- A visitor whose profile means the same thing as the site's ICP — even in different words or a different language — receives a meaningfully higher fit score than an unrelated visitor. ("Phần mềm kế toán" visitor vs "accounting SaaS" ICP: high; a bakery visitor vs the same ICP: low.)
- The score arrives through the same places v1's score does today: the periodic scoring sweep writes it, the visitor detail view shows it, and the conviction/draft copy uses only the fixed three verdict bands.
- Visitors with too little profile data to judge get **no score** rather than a fabricated one — same philosophy as v1's "not enough dimensions → None" rule.
- With the v2 flag OFF (the default), the product behaves exactly as it does today — same scores, same API responses, same sweep behavior, byte-for-byte.
- Scoring is deterministic: the same visitor + the same site profile + the same pinned model build always produce the same score.
- No visitor PII ever appears in logs, and no visitor data is sent off-server to compute a score.
- If v2 stores any artifact derived from PII (e.g. a vector computed from a LinkedIn headline), a GDPR erasure request for that visitor removes it — same reachability guarantee the graph-erasure precedent set.

---

## Flow / State Diagram

```
                       periodic scoring sweep (per site)
                                    |
                     +--------------+---------------+
                     |                              |
             icp_fit_enabled?                 v2 flag enabled?
              (v1, existing)                   (NEW, default OFF)
                     |                              |
               yes   |   no                   yes   |   no
                     v                              v
          v1 keyword scorer                v2 semantic scorer          [flag OFF]
          (icp_fit.py,                     (NEW sibling module,   -->  v2 does NOTHING;
           UNTOUCHED)                       local CPU embeddings)      behavior byte-
                     |                              |                  identical to today
                     |                              |
                     |            enough visitor data to judge?
                     |               yes  |            | no
                     |                    v            v
                     |              cosine-based    score = None
                     |              fit score        (no fabricated fit)
                     |                    |
                     +---------+----------+
                               v
                bulk write to visitors table (real write,
                verified — not the silent-no-op ORM path)
                               |
                               v
              +----------------+-----------------+
              |                                  |
     Visitor detail view                conviction / draft copy
     (detail schema only —              (verdict BAND only:
      P0 lesson: never the              strong / partial / weak —
      list schema)                      copy contract preserved)
```

Error/edge branches: model fails to load → v2 scoring skipped with a non-PII log event, v1 and the rest of the sweep unaffected. Visitor profile empty/NULL-heavy → score None.

---

## Acceptance Criteria (Testable Outcomes)

Scenario names are grounded in the repo's test-lane conventions (unit lane: no external deps; integration lane: real Postgres + Redis via Docker; disposable-e2e lane: alembic round-trips; per `process/context/tests/all-tests.md` routing). Max thresholds marked **[budget]** are SPEC-set caps INNOVATE/PLAN must design within.

- **AC-1 — v1 is untouched.** `apps/api/services/icp_fit.py` has zero diff, and the entire existing v1 test set (unit + integration, including the AST purity test and verdict-vocabulary tests) passes unchanged.
  - proven by: existing `test_icp_fit*` suites re-run green + `git diff --stat apps/api/services/icp_fit.py` empty in the EVL gate.
  - strategy: Fully-Automated
- **AC-2 — v2 has its own flag, default OFF.** A new independent config flag (not `icp_fit_enabled`) gates every v2 code path; its default in `config.py` is `False`.
  - proven by: unit scenario `test_icp_fit_v2_flag_default_off` asserting the settings default + flag-gate short-circuit.
  - strategy: Fully-Automated
- **AC-3 — Flag-OFF byte-identical behavior.** With the v2 flag OFF: sweep output, stored scores, and API responses are identical to a pre-v2 baseline for the same input data.
  - proven by: integration scenario `test_icp_fit_v2_flag_off_noop` — run the scoring sweep against real Postgres with flag OFF and assert stored `icp_fit` values and detail-endpoint payloads match the v1-only baseline.
  - strategy: Fully-Automated
- **AC-4 — Flag-ON evidence against real Postgres.** With the v2 flag ON, the sweep computes and **actually persists** v2 scores to the visitors table against a real Postgres instance (not create_all-only mocks for the write path). Flag-OFF-only evidence is vacuous and does not satisfy this criterion (lesson recorded twice: icp_fit v1 silent no-op; ip-org G8/G10).
  - proven by: integration scenario `test_icp_fit_v2_flag_on_persists` — flag ON, real PG, assert non-NULL scores written and row-count > 0 for scorable visitors.
  - strategy: Fully-Automated
- **AC-5 — Cross-lingual semantic matching works.** A fixture visitor whose profile text is Vietnamese ("phần mềm kế toán" domain vocabulary) scores strictly higher against an English "accounting SaaS" ICP than a semantically unrelated fixture visitor does — with a stated minimum margin — using the pinned model.
  - proven by: real-model scenario `test_icp_fit_v2_semantic_quality` (gated leg — runs where the pinned model artifact is present; skipped-with-reason in the no-model unit lane).
  - strategy: Hybrid (automated assertion; model-artifact presence is an environment precondition)
- **AC-6 — Determinism, stated honestly for a hosted model.**
  - **STUB path (mock mode / unit lane): byte-deterministic and GUARANTEED.** Vectors are seeded from `hashlib.sha256(text)`, so the same text always yields the same vector in any process.
  - **LIVE path: the model NAME is pinned** (`gemini-embedding-001` — a stable name, never a floating alias), the `output_dimensionality` is pinned, and the derived rescale constants plus per-slice margin evidence are RECORDED at Item 0b′ against that exact model name and dimensionality.
  - **Amendment (USER-APPROVED pivot, option B, 18-08-26):** the pre-pivot text claimed "same pinned model artifact → identical score across repeated runs and process restarts". That is a property of a SHA-256-pinned local binary and CANNOT be asserted of a hosted endpoint. Byte-equality of live scores across time is no longer claimed and no gate asserts it.
  - **Residual (Known-Gap, backlog stub required):** provider-side model updates behind a stable name would silently shift the cosine distribution. Accepted risk. **Re-probe recipe (written, not improvised):** re-run the 48-pair calibration fixture through `gemini_embed` at the pinned model + dimensionality, re-record per-slice min/median/max cosines, re-derive the `(lo, hi)` constants from the DERIVATION half only, and re-check the assertion-half band assignment. Because the score is SHADOW-only (v1 remains served), drift cannot reach a customer.
  - proven by: unit scenario `test_icp_fit_v2_stub_determinism_across_processes` (sha256-seeded stub vector equals a recorded constant) + the recorded Item 0b′ constants and margins in the phase report.
  - strategy: Fully-Automated
- **AC-7 — Verdict copy contract preserved.** v2 emits ONLY the existing three verdict strings (strong / partial / weak); no raw site-profile or visitor strings ever render in verdict copy; band thresholds for v2 are explicitly calibrated for cosine-score distributions (the 70/40 keyword thresholds are NOT assumed to transfer — see Deferred Decision D-5).
  - proven by: unit scenario `test_icp_fit_v2_verdict_vocabulary` asserting the output verdict set is exactly the frozen 3-string vocabulary.
  - strategy: Fully-Automated
- **AC-8 — Sparse data yields no score.** Visitors below a stated minimum-signal bar receive score None (never a fabricated low/high score), mirroring v1's `MIN_SCORED_DIMENSIONS` philosophy.
  - proven by: unit scenario `test_icp_fit_v2_insufficient_data_none` with NULL-heavy fixture visitors.
  - strategy: Fully-Automated
- **AC-9 — No PII in logs; outbound calls confined to ONE named endpoint.** v2 log events carry keys / ids / counts / exception TYPE NAMES only — never profile text, names, emails, or embedding inputs.
  - **Amendment (USER-APPROVED pivot, option B, 18-08-26):** "zero outbound network at runtime" is REPLACED by: **outbound calls go ONLY to the Gemini embedding endpoint (`generativelanguage.googleapis.com`), and only when `icp_fit_v2_enabled` is ON. No other host is reachable from the v2 path.**
  - **The embed inputs are the SAME fields already sent to Gemini today** by the segmenter and campaign/draft flows: visitor `job_title`, `seniority_level`, `industry`, `company_size` plus `site_profile.personas[].role` / `industries[]` / `size_band`. This is not a new class of data leaving the server. D-2's restriction is unchanged: **NO PII-derived text** (`linkedin_headline` / `linkedin_summary` / `twitter_bio`), no `pages_visited`, no site summary/sells.
  - **PII posture is identical to the existing Gemini flows:** never logged; `apps/api/agents/prompt_safety.py` conventions (`clean_text` / `wrap_untrusted`) apply to any embed text that could carry hostile content.
  - **UNCHANGED and still binding, verbatim:** no visitor PII ever appears in logs, and every `except` in the v2 modules logs `error=type(exc).__name__` and structural counts ONLY — NEVER `str(exc)`, because provider/transport exception messages can echo the offending input text.
  - proven by: unit scenario `test_icp_fit_v2_no_pii_logs` (structlog capture) + the single-egress grep-gate (the literal `generativelanguage.googleapis.com` appears ONLY in `apps/api/services/gemini_client.py`) + the AST purity guard on the pure scorer module.
  - strategy: Fully-Automated
- **AC-10 — Erasure reachability.** If the chosen design persists any PII-derived artifact (e.g. cached vectors from `linkedin_headline`/`twitter_bio`), the GDPR erasure path removes it for the erased visitor. If the design persists nothing PII-derived, a test proves no such artifact exists to miss.
  - proven by: integration scenario `test_icp_fit_v2_erasure_reachability` against real Postgres (shape finalized in PLAN once persistence decision D-4 lands).
  - strategy: Fully-Automated
- **AC-11 — API budget, not deployment footprint [budget].**
  - **Amendment (USER-APPROVED pivot, option B, 18-08-26):** the ≤300 MB image / ≤10 s first-call load / ≤300 MB RSS caps are **MOOT for the embedder and are DROPPED from this criterion.** Basis: Item 0b measured RSS 418.2 MB against the 300 MB cap — architectural (XLM-R 250k-vocab tokenizer ≈288 MB resident), not tunable, and common to every D-1 fallback rung. `onnxruntime`, `numpy` and `tokenizers` are dropped from scope entirely; there is **no model artifact and no new Python dependency** (`httpx` is already a direct dependency, and cosine over 768 floats at N≈107 is stdlib `math`).
  - **Replacement criteria (all binding):**
    1. **Batched calls** — texts are embedded via `batchEmbedContents` (many texts per HTTP request), never one call per text.
    2. **A per-sweep call ceiling** declared in `config.py` (`icp_fit_v2_embed_max_calls_per_sweep`) and ENFORCED in code: exceeding it stops the v2 pass for that sweep with a non-PII event rather than looping.
    3. **Timeout + bounded retry/backoff** per the house transport rules already used by `apps/api/services/gemini_client.py` (retry transient timeouts/5xx with exponential backoff; fail fast on 4xx incl. 429).
    4. **Stated free-tier posture** — the volume is a handful of batched calls per sweep at N≈25 sites / 107 enrichment profiles. Per-model free-tier embedding RPM is **not pinned in the static Gemini docs** (AI Studio is authoritative), so the design must NOT depend on a specific published number; the per-sweep ceiling in (2), not an RPM figure, is the enforcement.
  - **RETAINED verbatim:** "boot delta ≈ 0" — nothing loads or connects at import; the client is constructed on the first flag-ON scoring call.
  - proven by: `test_icp_fit_v2_no_client_at_import` (boot delta), `test_icp_fit_v2_embed_batch_ceiling` (per-sweep cap respected), `test_icp_fit_v2_embed_retry_and_timeout` (transport-seam patched), and `git diff requirements.txt` producing no output.
  - strategy: Fully-Automated
- **AC-12 — Offline test path via the HOUSE mock pattern.** The unit lane runs with no network and no API key: `MOCK_EXTERNAL_APIS=true` short-circuits **at the service layer** — the exact `gemini_agent_loop` precedent in `apps/api/services/gemini_client.py` — and returns deterministic sha256-seeded stub vectors, so dev / demo / tests work keylessly like every other provider in this repo. The unit lane never performs a network call.
  - **Amendment (USER-APPROVED pivot, option B, 18-08-26):** the "repo's first offline-local-model test pattern" novelty is GONE. This is now the repo's existing, well-precedented mock-mode convention rather than a new pattern. `StubEmbedder` survives as the injectable seam behind `EmbedderProtocol`.
  - proven by: unit scenarios `test_icp_fit_v2_stub_interface` + `test_icp_fit_v2_mock_mode_scores` + `test_icp_fit_v2_no_network` (`socket.socket` monkeypatched to raise; a full stub scoring run still succeeds).
  - strategy: Fully-Automated
- **AC-13 — Migration round-trip (conditional on schema).** Any new column/table v2 adds live-round-trips (upgrade → downgrade → upgrade) on the disposable-e2e lane; the chain head is re-derived at plan time, never assumed (prod head currently lags the marketing-claims chain — see Rollout).
  - proven by: disposable-e2e lane migration gate for the new revision (n/a-with-proof if D-4 lands on "no schema change").
  - strategy: Fully-Automated

---

## Out Of Scope

- **Rewriting, modifying, or removing v1.** `icp_fit.py` and its tests are frozen surfaces; v2 is a sibling module.
- **pgvector** (or any DB-side vector index) — unjustified at 2,355 visitors; in-Python cosine matches the existing scorer's memory pattern.
- **torch / sentence-transformers as a runtime dependency** — rejected for +200–800 MB image weight; ONNX int8 + onnxruntime/tokenizers is the viable envelope.
- **Fine-tuning, training, or TRL** — pretrained model used as-is.
- **Per-visitor LLM calls** (Gemini or otherwise) for scoring — the entire point is zero marginal API cost.
- **Any auto-send behavior** — brand guardrail; scoring informs drafts, humans send.
- **Touching the incremental aggregation path** — v2, like v1, rides only the full-recompute branch of `visitor_aggregator`.
- **Backfilling or changing historical v1 scores.**

---

## Constraints

- **Single deployed process (Railway uvicorn; Celery not deployed):** the model loads inside the serving API process — hence the hard RAM/cold-start budgets in AC-11.
- **Copy contract:** the 3-string verdict vocabulary (strong/partial/weak) is load-bearing; raw `site_profile` strings never render. v2 must not widen it.
- **P0 schema lesson:** any new detail field goes on `VisitorDetailOut`, never `VisitorOut`.
- **Write-path lesson:** bulk score writes must use the Core `executemany` pattern against `Visitor.__table__`; the ORM-entity update path is a documented silent no-op.
- **AST purity test is path-pinned to `icp_fit.py` only** — the v2 sibling module is NOT covered by it; PLAN must decide whether an equivalent guard applies to v2 (noted for INNOVATE/PLAN, not assumed).
- **PII-derived text** (`linkedin_headline`, `linkedin_summary`, `twitter_bio`) may only enter v2 if every stored derivative is erasure-reachable (AC-10) and never logged (AC-9).
- **Prod schema lag:** prod alembic head is `b7e3c9a4f215`; the chain that created `sites.site_profile` + `visitors.icp_fit` is not yet deployed to prod. v2 chains on top of an undeployed chain — re-derive the head at plan time; never trust recorded hashes.
- **Model licensing:** candidate models are MIT/Apache-licensed (bge-small-en-v1.5, multilingual-e5-small, all-MiniLM-L6-v2); the chosen model must remain permissively licensed and version-pinned for determinism (AC-6).
- **Data reality:** visitor-side structured text is thin (5 short fields, often NULL, typically <100 chars); site side is rich (`site_profile` JSONB, user-reviewed). The design must work with this asymmetry, not assume rich text on both sides.
- **Testing convention:** flag-gated features require flag-ON evidence against real infrastructure (AC-4); integration lane uses `Base.metadata.create_all` (never alembic), so migration proof lives in the disposable-e2e lane (AC-13).

---

## Decisions Deferred to INNOVATE (by design — not intent blockers)

These are *how* questions the user has explicitly deferred to the INNOVATE phase. They are recorded here so INNOVATE inherits them verbatim; none of them changes *what* the user wants above.

- **D-1 Model choice:** EN-only (bge-small-en-v1.5, ~33 MB int8) vs multilingual (multilingual-e5-small, ~120 MB int8, covers Vietnamese, needs query:/passage: prefixes) vs all-MiniLM-L6-v2 (~23 MB, dated). Note: US-2 (VI+EN) puts real weight on multilingual capability — an EN-only choice must explain how it still satisfies AC-5.
- **D-2 Embed-text composition:** which fields feed each side's embedding text (site: summary/sells/personas/pains vs the v1 slice; visitor: the 5 structured fields only, or PII-derived headline/summary/bio too — the latter triggers AC-10's stored-artifact branch, and may be deferred out of v2's first cut).
- **D-3 Score blending:** does v2 replace v1's score when ON, blend with it, or shadow-score alongside it (separate column, compare before switching)?
- **D-4 Vector persistence:** recompute embeddings per sweep (no stored artifact, AC-10 trivially satisfied) vs cached vector column (faster, but creates a PII-derived stored artifact + migration → AC-10 and AC-13 fully engage).
- **D-5 Verdict thresholds for cosine distributions:** where the strong/partial/weak cut-points land — cosine similarities cluster differently than keyword-overlap scores; 70/40 does not transfer. Calibration approach (and against what sample) is INNOVATE's to propose.

## Open Questions

None — all open items are design decisions explicitly deferred to INNOVATE (section above), per the user's confirmed intent. No unresolved intent questions remain.

---

## Rollout (operator steps, stated for the reviewer)

1. **Deploy the schema chain to prod first.** Prod (head `b7e3c9a4f215`) does not yet have even the v1 surfaces (`sites.site_profile`, `visitors.icp_fit`) — the marketing-claims chain plus any v2 revision must reach prod via the normal deploy (Railway auto-applies migrations on boot) before any flag work matters.
2. **Flag flips are separate, deliberate operator actions** — first `icp_fit_enabled` (v1, still OFF in prod), then the new v2 flag, each only after its flag-ON evidence gate (AC-4) and the footprint numbers (AC-11) have been reviewed. Schema-applied ≠ feature-enabled.
3. **Model artifact provisioning** (baking into the image vs fetch-at-build) is a PLAN detail, but the operator-visible contract is AC-11's caps and AC-12's no-runtime-download guarantee.

---

## Background / Research Findings

Key facts from RESEARCH (18-08-26 digest, treated as ground truth) that shaped this SPEC:

- **v1 mechanics:** `apps/api/services/icp_fit.py` scores 3 weighted dimensions (role 0.5, firmographics 0.3, geography 0.2) via target-normalized keyword overlap; `MIN_SCORED_DIMENSIONS=2` else None; frozen `IcpFitEstimate`; 3-string verdict vocabulary with 70/40 thresholds as a copy contract. Sole write path is `visitor_aggregator._score_icp_fit_for_site`, full-recompute branch, Core `executemany` (the ORM path was a shipped silent no-op that survived 4 PVL cycles + 2 EVL passes on flag-OFF evidence — the origin of AC-4's hard rule).
- **Data shape (prod probe 18-08-26):** 25 sites, 2,355 visitors, 107 enrichment profiles (81 with job_title/industry). Site profiles are rich and user-reviewed (summary ≤1000c, sells[], personas[]{role,pain}, firmographics, competitors[]) — v1 uses only a slice. Visitor text is thin and often NULL; richer text exists only as PII-derived fields.
- **Infra:** one deployed process (Railway uvicorn), so the model shares the API process's RAM and cold start. ONNX int8 + onnxruntime/tokenizers is the viable runtime; torch rejected on image weight. pgvector unnecessary at current N (Supabase has it available-not-enabled if ever needed; local compose lacks it).
- **User intent (verbatim essence):** semantic matching ("phần mềm kế toán" ↔ "accounting SaaS") via a small Hugging Face embedding model, local CPU, ONNX int8; nothing cut over to paid APIs; PII on-server; NEW module alongside v1, flag-gated, default OFF.
- **Testing conventions:** flag-ON-vs-real-PG evidence is mandatory for flag-gated features (lesson recorded twice); no repo precedent exists for offline-local-model testing — v2 introduces the pattern (model-stub for unit lane, gated real-model leg); integration lane never runs alembic, so migration proof needs the disposable-e2e lane.
