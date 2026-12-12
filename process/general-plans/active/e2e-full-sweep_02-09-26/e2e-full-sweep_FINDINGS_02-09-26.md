---
name: e2e-full-sweep-findings
description: "Consolidated, orchestrator-verified findings from the 02-09-26 full e2e + edge-case sweep — ranked, each checked against source"
date: 02-09-26
metadata:
  node_type: report
  type: findings
  status: DRAFT — lane results (web/extension e2e, integration, disposable) still landing
---

# E2E Full Sweep — Consolidated Findings (02-09-26)

Every finding in §1 was **independently re-verified by the orchestrator against current
source** after the hunter reported it; the hunter reports in `reports/` carry the full
traces and proposed tests. §2 lists high-value hunter findings not yet re-verified. §3 is
lane results. Verification method: read the cited lines, confirm the control flow, confirm
the flag default in `apps/api/config.py`, confirm the existing test does not cover it.

## 1. Verified defects (orchestrator-confirmed)

Ranked by blast radius. "Auto-send" items violate the repo's first business guardrail
(AI drafts, human approves and sends — never auto-send). **#1 and #5 were additionally
executed live by the integration lane** (real ASGI app, real Postgres): the archived campaign
sent, and the held visitor was identified. Those two are no longer static-analysis claims.

| # | Finding | Location | Class | Flag state |
|---|---|---|---|---|
| 1 | `POST /campaigns/{id}/start` rejects only `completed`; status mutation is gated to `draft/approved/paused` but `send_campaign_emails` runs unconditionally → an **archived** campaign sends real email, then flips to `completed` | `apps/api/routers/campaigns.py:579-620` | auto-send | always on |
| 2 | `start_linkedin_outreach` never reads `campaign.status` — real connection requests with unreviewed AI copy fire from a `draft` campaign; the fixture hardcodes `status="draft"`, so the suite encodes the gap | `apps/api/routers/campaigns.py:832-895` | auto-send | always on |
| 3 | `EmailSender.send` has **no `mock_external_apis` branch** (19 other services do); with a real SendGrid key present, `MOCK_EXTERNAL_APIS=true` still sends live mail. Every campaign test monkeypatches `send` itself | `apps/api/services/email_sender.py:109-114` | live side-effect in mock mode | n/a |
| 4 | `?_bid=` URL identification bypasses a **persisted consent Decline** and transmits on the next non-gated pageload — reproduced live: one queue holds `utm_identify … optout:false` beside `pageview … optout:true`, and `flush()` has no `OPTOUT` guard | `apps/pixel/src/tracker.js:384-393` vs `:526`, `:614`, `:621` | GDPR consent | shipped pixel |
| 5 | Manual `POST /visitors/{site}/{visitor}/identify` never reads `visitor.do_not_resolve` — the GPC/DNT sticky hold that `/resolve` honours at `:949` is walked past by the dashboard Identify button; result is `provider="manual"`, confidence 1.0, `is_emailable_identity("manual")` True. Contradicts two docstrings in the same file. (Distinct from `909c665`, which added an erasure-*suppression* guard to the same route.) | `apps/api/routers/visitors.py:1150-1234` | privacy hold | `identity_write_erasure_guard_enabled=True` covers only erasure |
| 6 | `CF-Connecting-IP` is trusted from **any peer**, independent of `trusted_proxy_hops` (=0) and with no Cloudflare-range check — a direct-to-origin caller chooses the IP that ingest stores, that agent verification judges, and that company resolution converts into a real lead | `apps/api/services/ip_resolution.py:52-65`; `config.py:264,274` | IP forgery | `ingest_trust_cf_connecting_ip=True` |
| 7 | `DELETE /visitors/{site}/{visitor}/data` returns `erasure_request.status="queued"` **unconditionally** — the `except Exception` at +32 swallows an `enqueue_erasure` failure, then the local deletes destroy the match keys, so the platform-wide erasure can never be retried | `apps/api/routers/visitors.py:410-489` | false GDPR receipt | always on |
| 8 | Gumroad webhook derives the plan from `price_cents` alone (`1900→pro`, `4900→max`); `gumroad_product_permalink` is only used to build the checkout URL, never checked on inbound pings — any $19/$49 product in the seller's account grants a plan | `apps/api/routers/billing.py:486-498, 545-660` | wrong entitlement | `gumroad_seller_id` optional |
| 9 | `check_usage_allowed` → `increment_usage` is a plain TOCTOU: read-compare-return, then a separate unconditional `+1` UPDATE; no `FOR UPDATE`, no conditional update. N concurrent requests at `limit-1` all pass | `apps/api/services/billing.py:117-171` | quota overrun | always on |
| 10 | Lazy monthly reset assigns `user.monthly_identified_count = 0` on the in-session ORM object after the UPDATE, so a later commit on that session flushes a stale zero over concurrent increments | `apps/api/services/billing.py:141-149` | lost usage | always on |
| 11 | Unknown/absent Gumroad `recurrence` silently grants a 31-day period (`dict.get(..., 31)`); soft-cancel writes `cancelled_at` verbatim into `current_period_end` with no `max()` guard | `apps/api/routers/billing.py:513, 639` | entitlement window | always on |
| 12 | `ads_push.push_segment_to_ads` contains the `.delay()` dispatch branch, and the Celery task's `_run` calls `push_segment_to_ads` again → **infinite self-enqueue, never pushes**. CRM correctly keeps that branch in the router; the ads docstring claims to mirror it. `test_celery_worker_gate.py` asserts the buggy shape | `apps/api/services/ads_push.py:253-266`; `apps/api/tasks/ads_tasks.py:24-30` | silent no-op | `ads_async_push` AND `celery_worker_enabled` |
| 13 | Beacon writes pass `ip_address=""`; persistence stores `ip_address or None` in the `ON CONFLICT` set → every beacon **NULLs the rollup row's real IP**, and both sweeps skip NULL-IP rows (`agent_verification.py:182`, `agent_company_resolution.py:113`) | `apps/api/services/agent_fetch_beacon.py:102`; `agent_visit_persistence.py:143` | silent disable | `agent_fetch_beacon_enabled` |
| 14 | Verification sweep selects only `verification_method == "ua-only"`, so `ip-verified`/`ip-mismatch` are terminal, while the rollup overwrites `ip_address` on every visit — one genuine vendor hit launders every later spoof under that vendor/token | `apps/api/services/agent_verification.py:172-186`; `agent_visit_persistence.py:143` | verification laundering | `agent_detection_enabled` |
| 15 | `is_emailable_identity` has five call sites; `hot_alert.py:88` and `outcome_digest.py:226` pass 1 of 3 args (defaulting `source_agent_visit_id=None`), and the `_GUARDED_FILES` tripwire lists only the other four files. Owner-facing digests name an agent-origin identity by email instead of "A high-intent visitor" | `apps/api/services/hot_alert.py:88`; `outcome_digest.py:226`; `tests/unit/test_agent_origin_exclusion.py:235` | guard drift | always on |
| 16 | Outcomes and Campaigns pages destructure only `data`/`isLoading` — no `isError` branch (Visitors/Segments/Agents have one). A backend outage renders **"Attributed revenue $0.00"** and "No campaigns yet" as truthful results | `apps/web/src/app/dashboard/outcomes/page.tsx:98-108, 259, 283`; `campaigns/page.tsx:60, 212` | outage shown as data | n/a |
| 17 | `-m unit` **deselects 963 of 3030** tests in `tests/unit/` — every security file (`test_prompt_safety`, `test_ssrf_guard`, `test_ssrf_pinning`, `test_pii_crypto`, `test_csv_injection`, `test_bot_filter`, `test_outbound_identity_gate`) is unmarked. Historical "1324"/"2049" gate figures measured the subset. Full tree: **3028 passed / 2 skipped / 0 failed** | `tests/unit/*` markers; `pyproject.toml` | vacuous gate | n/a |
| 18 | Web e2e is structurally blind to auth: `playwright.config.ts:53` blanks the Clerk publishable key, so `middleware.ts:36` takes its no-op branch and `auth().protect()` never runs in any spec; `isPublicRoute` has zero coverage | `apps/web/playwright.config.ts:53`; `apps/web/src/middleware.ts:36-38` | untested auth boundary | n/a |
| 19 | `ai_reply.py` is the only prompt builder in `apps/api` with **zero** `prompt_safety` references; its private `_sanitize_content` is a single-pass regex, so `ignore ignore all previous instructions all previous instructions` → `ignore  all previous instructions` reaches the model. `auto_drafter.py:170-184` feeds enrichment-provider `full_name`/`job_title` through it | `apps/api/services/ai_reply.py:111-119` | prompt injection | always on |
| 20 | `useSiteRole` **fails open**: `data?.find(...)?.role ?? "owner"` maps loading, fetch error, and site-not-found all to `"owner"`, so viewers see every write CTA on first paint. Its doc comment claims a shared `["sites"]` cache; `site-selector.tsx:36` fetches with a raw `useEffect` + `api.listSites()`, so it is a second request, not a shared cache | `apps/web/src/lib/use-site-role.ts:17-23`; `components/site-selector.tsx:36-37` | authz UI fail-open | n/a |

**Partially refuted after re-read:** the hunter claim that `csv_exporter.py:111` "checks only
`do_not_sell` while unsubscribe writes `do_not_email`" is narrower than stated — the
`do_not_sell` suppression lookup sits *on top of* an explicit `do_not_email` column filter
(comment at `:110`), and `suppression.py:63` cascades `do_not_email` onto matching
`IdentifiedVisitor` rows. The residual gap is an `IdentifiedVisitor` row created *after* the
suppression entry (no cascade target existed) whose export then relies on the `do_not_sell`
scope alone. Kept in §2 as a narrowed MEDIUM, not promoted.

## 2. Hunter findings not yet orchestrator-verified (high value)

Traces and proposed tests are in the named report. Treat as PLAUSIBLE until re-read.

- **identity-privacy** — fingerprint-only erasure writes no tombstone (`graph_erasure.py:225, :392` both `if bidx:`) so the cross-tenant graph row is re-created on the next visit; a merged visitor's erasure collects zero email blind indexes (`_collect_match_keys` does not follow `canonical_visitor_id`); `_save_identified`'s `IntegrityError` upsert branch never re-stamps `is_abuse_flagged`; `corroborate_identity` has **zero production callers** while context docs list it shipped.
- **pixel-ingest** — any non-2xx ingest response either bricks the queue in a 5s retry loop or silently drops data (the 413 from `IngestBodySizeLimitMiddleware` is registered *outside* `PixelCORSMiddleware`, so it fails CORS on the `withCredentials` XHR); `ingest_velocity` reissues `EXPIRE` on every write so the window never expires on any busy site — and `test_ttl_refreshed_on_every_write` asserts the bug as the contract; the no-scrape guard never reads `isTrusted`; `_rta_vid` and the canvas/WebGL hash are minted before the consent gate and survive Decline.
- **billing-quota** — Leadpipe push webhook creates identities outside quota accounting; `DELETE …/data` resets the daily budget and the 30-day no-retry rule; `resolution_tasks.py` passes a `str` user id that defeats the ORM's in-session sync; `increment_osint_paid_usage` swallows every exception so the paid-credit cap can go unbounded; no ordering/dedup guard on Gumroad pings so a replay re-activates a revoked plan; `_gumroad_find_user`'s email fallback can raise `MultipleResultsFound`.
- **ai-campaigns** — `ai_reply.py:111-119` is the only prompt builder that never imports `prompt_safety` (its denylist is single-pass: `ignore ignore all previous instructions all previous instructions` → `ignore  all previous instructions`); `campaign_planner.py:268` `json.dumps(segment.recommended_channels)` is the one segment field neither cleaned nor fenced; `csv_exporter.py:111` checks only the `do_not_sell` scope while unsubscribe writes `do_not_email`; `campaigns.py:733-778` wraps every guard in `if iv is not None:` but the `linkedin_url` append sits outside it.
- **dashboard-web** — three real `api-types.ts` ↔ Pydantic drifts (`DashboardOverview.outcomes` missing from the TS type so the page re-fetches per site — the N+1 the endpoint exists to collapse; `VisitorStatsResponse.candidates` absent; `resolution_provider` absent web-wide); `useSiteRole` fails open to `"owner"` on loading/error/not-found; `tracking_enabled` and `auto_paused_at` invisible in the UI; `pricing/page.tsx` duplicates `PLANS` instead of importing `lib/plans.ts` (numbers agree today, copy already drifts); **no zod and no react-hook-form exist anywhere in `apps/web/src`** despite the stated convention.
- **agents-connectors** — no test at any tier performs a real gateway write (`record_gateway_visit` is patched out everywhere) and the real path has no `agent_detection_enabled` gate and no dedup key; orphaned Meta/Google audiences on create-succeeds/upload-fails; `Event.page_path` unbounded vs `String(500)` so one agent table writes and the other silently drops; MCP `await request.body()` buffers before the cap and `_GUARDED_PATHS` covers only `/ingest`; EEA exclusion applied on the Google API push but not `export_google_csv`; `num_received: 0` reported as a successful push.

## 3. Lane results

| Lane | Result | Report |
|---|---|---|
| pytest unit (full tree) | **3028 passed / 2 skipped / 0 failed** in 34.9s; `-m unit` subset 2065/2/0; loose top-level 68 passed; Redis live vs closed identical | `reports/unit-lane_REPORT_02-09-26.md` |
| Pixel e2e | **72/72 passed** (24 specs × chromium/webkit/firefox, all directly observed); `tracker.min.js` 6043 B gzip vs 6144 budget (**101 B headroom**), source 35800 vs 36000 (**200 B**); new probe `apps/pixel/e2e/bid-persisted-decline.spec.ts` (`test.fail()`) encodes finding #4 | `reports/pixel-e2e_REPORT_02-09-26.md` |
| Web + extension e2e | **Extension: 10/10 e2e + 13/13 node unit** — the committed `timeout: 30_000` is a proven false red (0/10; MV3 persistent-context launch alone exceeds it on this host; 10/10 at 120 s). **Web dashboard: INCOMPLETE — 20 passed / 16 failed / 3 skipped of 39 run; 31 never ran** (`onboarding`, `social`, `visitors` entirely). Terminated by the orchestrator on RAM exhaustion (14 MB free, load peak 203.97; baseline run had already aborted at `auth.setup.ts` with `Tearing down "context" exceeded 60000ms`). The 16 reds are **unattributed** — Playwright's `list` reporter emits failure bodies only at run end. Harness gap found and repaired: `blog.spec.ts` needs `admin@getbeam.fyi` with `is_admin=true`, which no seed script creates. DB: decoy confirmed (stamped `a9f2c1e7b4d6`, 1 table) → `stamp base` + `upgrade head` applied 25 revisions in 278 s → `a2d5f9c31e07`, 57 tables; forward-only, no round-trip. Ports 3000/8000/3999 released | `reports/web-extension-e2e_REPORT_02-09-26.md` |
| pytest integration | **Partial, bounded by the orchestrator — not a lane pass.** Collection: 733 marked + **7 unmarked** in `tests/integration/` (3838 repo-wide). Chunk `aa` (18 files): **86 passed / 0 failed / 0 errors** in 3026 s; chunk `ab` killed at 47 passes, no failure marker; **68 files never ran** (`reports/chunks/_not_run.txt`). All top-10 slowest entries are `setup` — function-scoped `test_engine` (`conftest.py:81`) rebuilds 56 tables per test; Postgres was never the queue (no blocked statement at any sample). Load hit **203**; the same 2 tests take 90 s idle vs ~1.5 min/test under contention — **discard every wall-clock number from this session**. **Two executed probes confirm verified findings #1 and #5 live** (`tests/integration/test_sweep_probes_02_09_26.py`, strict xfail, 2 xfailed / exit 0): `POST /campaigns/{id}/start` on an `archived` campaign was accepted and mailed the audience (asserted 409 + zero sends); manual `/identify` on a `do_not_resolve=True` visitor wrote a full PII row at `confidence_score=1.0` (asserted 4xx + no row). Remaining files **owed on an idle host** — prior Docker-volume baseline was 537/0/0 in ~4 min | `reports/integration-lane_REPORT_02-09-26.md` |
| Disposable e2e | **41 passed / 1 failed / 0 skipped** (42 collected, 48 min). Alembic EMPTY → head **`a2d5f9c31e07`** in 127 s, 57 tables, single head; `uq_coop_ledger_expire_per_lot` **exists** with byte-identical predicate in migration `b7e4d21a9c58:46` and model `identity_coop.py:144`; last-3 down/up round-trip clean and non-vacuous (index 1→0→1). Sole failure DE-18: `sweep took 274.2s` vs a self-declared **non-gating** 120 s observation — both `# HARD GATE` assertions passed (`round_trips=20003 ≤ 20010`, `commits=10000 ≤ 10005`, `written==10000`). Ran on a dedicated `initdb` cluster on **:5434** (lane conftest bans 5432/5433/6543) + Redis :6380, both torn down and verified | `reports/disposable-e2e_REPORT_02-09-26.md` |

## 4. Tests that encode a defect as the contract

Found by three separate hunters; worth fixing together because each will go red the
moment the underlying defect is fixed:

- `tests/unit/test_ingest_velocity*.py::test_ttl_refreshed_on_every_write` (window never expires)
- `tests/unit/test_celery_worker_gate.py:184` (ads self-enqueue returns `queued=True`)
- the `_make_li_campaign` fixture hardcoding `status="draft"` (LinkedIn outreach from draft)
- `test_push_wires_the_filter_only_into_the_google_branch` (EEA filter absent from CSV export)
- `campaign_sender.py:256` reads `touchpoint.get("step")` while the planner schema emits `"order"`; every email fixture hand-writes `"step"`
- `tests/e2e_disposable/test_scale_sweep.py:40-43` (verified): `COMMIT_CEILING = N + 5` at `N = 10_000` while the module docstring says the hard gate exists to catch "a per-lot round-trip added to the loop" — one commit per lot is exactly N and passes. The observed 274 s at n=10 000 (~27 ms × 10 000 commits) is the design the gate was meant to forbid, and only the assertion labelled `# OBSERVATIONS ONLY … not the gate` noticed. Ceilings were calibrated from observed behaviour, not intended design.

## 4b. Documentation drift found while running

- `process/context/all-context.md:278-282` records `c5a91f3e07d4` as the local alembic head; `alembic heads` on this tree is **`a2d5f9c31e07`** (`add team_members`), two revisions further. The prod-DDL warning in that paragraph is therefore understated by two migrations.
- `process/context/tests/all-tests.md` and the unit-lane baselines quoted across `process/` ("1324", "2049") were measured under `-m unit`, which silently drops 963 unmarked tests (finding #17). The honest full-tree figure is 3028.
- The disposable lane's `tests/e2e_disposable/conftest.py:35` `BANNED_PORTS = {5432, 5433, 6543}` has no documented escape for a dedicated non-shared local cluster, so the lane cannot run without Docker unless the operator `initdb`s a throwaway cluster on another port (as done here on :5434).
- **7 tests in `tests/integration/` carry no `integration` marker** and are silently dropped by `-m integration`: `test_demo_identify_graph.py` (2), `test_founders_wall.py` (2), `test_demo_journey.py` (3). All three files lack the module-level `pytestmark` every other file has; all seven use `test_client`/`test_db`, so they are integration tests in everything but the marker. Same defect class as finding #17. Full repo collection is **3838** tests.

## 4c. Test-infrastructure cost (not defects, but the largest lever on lane runtime)

- `tests/conftest.py:81` declares `test_engine` as a **function-scoped** `pytest_asyncio.fixture`. Every integration test runs `drop_all` → drop PG ENUM types → `create_all` (56 tables) → `drop_all` against the real database. ~4 min for the old 537-test baseline on the Docker volume; **~40 min for 733 tests on native Postgres 16** (`fsync=on`, no tmpfs). `pg_stat_activity` showed steady sub-2 s turnover throughout — slow, not hung. A session-scoped engine with per-test transaction rollback would remove three DDL sweeps over 56 tables per test.
- Collection alone is expensive: `pytest tests/ --collect-only -m integration` took **328 s**, `tests/integration` alone 110 s — pure import cost before any test runs.
- The extension Playwright suite is a **false red at its committed `timeout: 30_000`** (0/10 on first run); at `--timeout=120000` it is 9/1. The committed timeout does not fit MV3 persistent-context startup on this machine.

## 5. Closeout

### What is owed (not run, or run under conditions that void the numbers)

| Item | Why | How to close |
|---|---|---|
| Integration lane: 68 of 86 files | bounded on a saturated host (load 203) | `reports/chunks/_not_run.txt` carries the file list + command; run on an idle host with the Docker `:5433` volume (~4 min baseline) |
| DE-18 wall-clock (disposable lane) | 274 s vs a 120 s non-gating observation under contention | re-run `tests/e2e_disposable/test_scale_sweep.py` on an idle host; separately re-derive `COMMIT_CEILING` from intended design (§4) |
| Web dashboard baseline | first pass 39/70 under RAM starvation; see §3 for the idle-box re-run | — |
| Privacy-hold Clear e2e (`visitors.spec.ts`) | `test.skip` on `E2E_PRIVACY_HOLD_VISITOR`; needs a Clerk Playwright auth harness that does not exist | harness is the same blocker cited for billing/exports/ads-audiences AC7/cadence-bot-flag e2e — one investment unblocks five surfaces |
| Flag-ON behaviour for 15 flags | schema is live, behaviour proven by nothing (disposable lane drives only `identity_coop_enabled`) | see `reports/disposable-e2e_REPORT_02-09-26.md` §rank-1 gap for the list |

### Files added by the sweep (all uncommitted, none touch application source)

- `apps/pixel/e2e/bid-persisted-decline.spec.ts` — `test.fail()` probe for finding #4 (goes "unexpectedly passing" when fixed)
- `tests/integration/test_sweep_probes_02_09_26.py` — two `xfail(strict=True)` probes for findings #1 and #5
- `process/general-plans/active/e2e-full-sweep_02-09-26/` — this doc, the NOTE, `reports/*` (6 gap hunts, 5 lane reports, `chunks/`, `web-rerun/`)
- Regenerated artifacts only: `apps/extension/dist/*`, `apps/*/test-results/`, `playwright-report/`
- Local dev DB `retarget_agent` on native :5432: migrated to `a2d5f9c31e07`, seeded `demo@getbeam.fyi`, `admin@getbeam.fyi` (`is_admin`), one draft post `probe-post`

### Recommended next steps, in order

1. **Triage the five auto-send / privacy defects first** (#1, #2, #4, #5, #7) — each is a
   guardrail the product promises publicly; two are reproduced live by the probe file.
2. Fix the **measurement defects** before any other gate is trusted: unmarked tests
   (963 unit + 7 integration), the extension `timeout: 30_000`, `-m unit` in every quoted
   command, and the `all-context.md` head/baseline drift (§4b).
3. Add `admin@getbeam.fyi` to `scripts/ensure_demo_user.py` so `blog.spec.ts` self-provisions.
4. Decide `test_engine` scope (`tests/conftest.py:81`) — session-scoped engine + per-test
   rollback is the single largest lever on integration-lane runtime.
5. Convert the ranked hunter gap lists (`reports/gaps-*`) into tests via the normal
   RESEARCH → PLAN flow; the billing and identity lists are the highest blast radius.
6. Record the one-Playwright-fleet-per-box rule in `process/context/tests/all-tests.md`
   (UPDATE PROCESS task).

## 6. Environment notes that affect the evidence

- Docker Desktop died mid-sweep (host reboot, then an Electron tray crash on every relaunch
  03:39–03:45, socket absent, backend exiting); the three DB lanes were therefore launched on
  native brew `postgresql@16` :5432/:5434 + `redis` :6379/:6380 with hand-pinned DSNs. **The
  engine came back on its own at 04:26** (socket present, `docker ps` serving a peer session's
  containers, tray still absent) while those lanes were mid-flight; they were not migrated.
  Evidence quality is unaffected for integration and web (same schema build path either way);
  for the disposable lane the only delta is "dedicated `initdb` cluster" vs "throwaway
  container" — both are fresh, alembic-built, single-tenant. See
  `e2e-full-sweep_NOTE_02-09-26.md` for the exact stack and why `scripts/e2e-*.sh` were not used.
- No lane edited application source. Files created: `apps/pixel/e2e/bid-persisted-decline.spec.ts`
  (probe) and the reports here. Any further additions are listed in the lane reports.
- Flag-OFF-only evidence remains vacuous: findings 12–14 sit behind flags that are OFF in
  production today, which limits current blast radius but not correctness.
- **RAM contention during the web-e2e and disposable lanes.** This is an 8 GB machine with
  four Claude sessions resident; `vm_stat` showed **14 MB free** while the dashboard suite ran,
  and a peer session (`buildtolaunch`) was OOM-killed on its own Playwright fleet the same
  night. The web lane's baseline run aborted at `auth.setup.ts` under that pressure and was
  re-run per-spec. Consequences for the evidence: (1) any red in
  `web-extension-e2e_REPORT` that is not an unambiguous selector or product defect is
  environment-suspect until re-run on an idle host; (2) the extension suite's false red at
  `timeout: 30_000` and DE-18's 274 s wall clock are both plausibly contention, not code.
  **Rule for this box, learned twice tonight: exactly one Playwright fleet at a time —
  concurrent runs do not merely slow down, they OOM, and the resulting reds look exactly like
  product regressions.** Worth adding to `process/context/tests/all-tests.md`.
