---
name: plan:cloudflare-backend-cutover
description: "Host the Beam API on one always-on Cloudflare Container: Worker, image, flag profiles, operator scripts, runbook"
date: 24-12-26
feature: cloudflare-migration
---

# Cloudflare Backend Cutover — PLAN

**Date**: 24-12-26
**Status**: PLANNED — validated CONDITIONAL
**Complexity**: SIMPLE

TL;DR: one Worker forwards every request to one always-on container that runs the existing API plus a private Redis. Code only. Production migration, first deploy and DNS are operator steps in the runbook, and nothing in this plan runs them.

## Context

- The Railway API and its Redis have had no running deployment since 2026-12-01. The web app stays on Vercel. The database stays on Supabase.
- Locked by the user 24-12-26: backend to Cloudflare, no UAT, secrets copied from Railway. **Production migration and DNS changes each need their own later yes.**
- Context loaded: `process/context/all-context.md`, `process/context/tests/all-tests.md`, and FP verdicts 0-4, 6, 8 from git ref `origin/docs/cloudflare-migration-plan`. That SPEC's UAT-first and one-switch decisions are superseded.
- SPEC: requirements are locked in the task brief and restated as the acceptance criteria below. No separate file.

### Probed on 24-12-26 (local Docker, throwaway keys, mock mode, disposable Postgres at head)

| Fact | Result |
|---|---|
| Boot to `/health` 200 at 0.5 CPU, 4 GiB | 5.7 s baseline, 5.8 s with 48 flags on |
| Memory after 100 s | 131 MiB |
| SIGTERM to exit | 0.3 s, exit code **143** (a normal stop; do not log it as a crash) |
| `wrangler dev` to Worker to Durable Object to real image | Works. Cron tick started it in 3.2 s; `/health/ready` 200; 307 passed through unfollowed; killed container restarted on the next request in 2.9 s |
| `wrangler deploy --dry-run` with APAC, max 1, standard-1 | Accepted |
| Wrangler image build | Pipes the Dockerfile on stdin, so a `Dockerfile.dockerignore` is **ignored** and the root `.dockerignore` applies |
| `deb.debian.org` from this environment | Blocked, so the Chromium layer cannot be built here |

## Decision Summary

### Chosen Approach
Durable Object Container API (`ctx.container`) with the `default` scheduling policy. No `@cloudflare/containers` dependency.

### Why This Over Alternatives
| Alternative | Why rejected |
|---|---|
| `@cloudflare/containers` 0.3.7 | Cloudflare now marks the package deprecated. We need about 100 lines of its behaviour |
| `durable_object` scheduling policy | Public beta. No region constraint, and image rollout becomes our code. The locked design needs APAC and max 1 |
| tini and Redis from apt | Adds nothing over `COPY --from=redis:7-bookworm` plus a checksum-pinned static tini, and cannot be built here |

### Risk Predictions
- Architect: `default` is also marked deprecated and the policy is immutable. Moving later means a new container application. Cheap, because nothing is stored in it and the code already uses the new API.
- Operations: changing a var or secret does **not** restart a running container. The code must detect it (step 3).
- Security: the runtime `create_all` in `main.py` would write schema to production at boot. It must be off here (step 6).
- Cost: roughly $30 a month above the $5 Workers Paid plan (4 GiB and 8 GB disk always on, light CPU).
- User: the first deploy starts production jobs within a minute. See First-boot catch-up.

### Key Constraints Accepted
One instance means a short gap on each deploy or host restart. Redis content is lost at the same moments.

## Acceptance Criteria

- AC-1 The real image boots under both profiles; `/health`, `/health/ready`, `/pixel/tracker.js` return 200 and a valid ingest POST returns 204 and stores the event.
- AC-2 No path in the image, Worker, scripts or workflow runs a migration, `create_all` or a DNS/route change.
- AC-3 SIGTERM stops the container in under 5 s when idle.
- AC-4 Request method, body bytes, query, `Host`, `CF-Connecting-IP` and redirects reach or leave the container unchanged.
- AC-5 While starting, a request waits up to 25 s, then gets 503 with `Retry-After`. It never hangs and a POST is never sent twice.
- AC-6 A crashed container is back within one cron tick. A changed var or secret takes effect within two ticks.
- AC-7 Every `Settings` field is classified. A name in config but not in the allowlist fails a test.
- AC-8 A new `bool = False` in `config.py` fails a test until it is classified.
- AC-9 The email cap survives a Redis restart and still fails open.
- AC-10 Scripts print names only, write no secret to disk, default to dry-run where they mutate, and refuse the wrong account.
- AC-11 The demo endpoint identifies the real caller, not the shared internal peer.

## Phase Completion Rules

Code-complete is `CODE DONE`. `VERIFIED` needs the user's confirmation after a real deploy and smoke check.

## Implementation Checklist

All new paths are under `infra/cloudflare/beam-api/` unless stated.

**A. Image**
1. [x] `container/entrypoint.sh` (POSIX sh, `set -eu`): run Redis in a restart loop in the background (`--bind 127.0.0.1 --save "" --appendonly no --maxmemory 256mb --maxmemory-policy volatile-lru --dir /tmp`); wait up to 10 s for `PING`, else exit 1; then `exec uvicorn apps.api.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers --no-access-log --timeout-graceful-shutdown 30`. Add `!infra/cloudflare/beam-api/container/` as the last line of the root `.dockerignore`; keep the `infra/` line.
2. [x] `Dockerfile`: `ARG BASE_IMAGE=python:3.11-slim-bookworm`; `COPY --from=redis:7-bookworm` for `redis-server` and `redis-cli`; `ADD --checksum=sha256:c5b0666b4cb676901f90dfcb37106783c5fe2077b04590973b885950611b30ee` for tini v0.19.0 `tini-static-amd64` from its GitHub release; `ARG INSTALL_CHROMIUM=1` guarding `playwright install --with-deps chromium`; the same `COPY` lines as the root Dockerfile; `PYTHONUNBUFFERED=1`; exec-form `ENTRYPOINT [tini, --, beam-entrypoint]`. No alembic in it.
   - `--no-proxy-headers`: the app reads `CF-Connecting-IP` itself and nothing should rewrite the peer from caller-supplied headers.
   - `--no-access-log`: request lines can carry `?email=`.

**B. Worker** (TypeScript, `wrangler` 4.177.0, `vitest`, `typescript`, committed `package-lock.json`)

3. [x] `src/index.ts` and `src/container.ts`:
   - `fetch` and `scheduled` both use `BEAM_API.getByName("main", { locationHint: "apac" })`.
   - One shared start promise. `start({ enableInternet: true, env })`, then poll `/health` with a 1 s timeout per try. Request path waits up to 25 s, cron up to 90 s. After a failed start, answer 503 at once for 10 s so traffic cannot cause a restart storm.
   - Forward with `getTcpPort(8000).fetch(url with only the scheme changed to http, request)`. Do not rebuild headers, do not read the body, do not retry. A transport error returns 503 JSON.
   - The 503 mirrors `Origin` on `/api/v1/events/ingest` and otherwise carries no caller data.
   - `setInactivityTimeout(10 min)` after start and in the constructor when already running.
   - `monitor()` clears readiness; exit codes 0 and 143 log as info, others as error.
   - **Restart on config change:** store a SHA-256 of the resolved env in Durable Object storage at start. When a cron tick sees a different hash, send SIGTERM, wait for `monitor()` up to 40 s, `destroy()` if still alive, start again. Compare in the tick only.
   - `SERVICE_STATE` var: `run` or `stop`. `stop` makes the tick stop the container and requests return 503. This is the explicit off switch FP-8 requires.
   - Missing `DATABASE_URL`, `APP_SECRET_KEY`, `ENCRYPTION_KEY` or `TOKEN_ENCRYPTION_KEY`: do not start; log the names; 503.
4. [x] `config/env-names.json` with `secrets`, `vars`, `workerOnly`, `notForwarded` (each with a reason) and `required`; `src/env.ts` builds the container env from it plus the flag profile, and logs the **names** of any string binding not listed. Forced: `REDIS_URL=redis://localhost:6379/0`, `DB_CREATE_ALL_ON_BOOT=false`. Never forwarded: `CELERY_*`, `CLICKHOUSE_*`, `RAILWAY_*`, `FORWARDED_ALLOW_IPS`, `MOCK_EXTERNAL_APIS`.
5. [x] `src/flags.ts`: `baseline` and `all` as listed in Flag Profiles. An unknown `FLAG_PROFILE` resolves to `baseline` and logs an error. `wrangler.jsonc`:
   - default policy, `standard-1`, `max_instances: 1`, `constraints.regions: ["APAC"]`, `image_build_context` set to the repo root, `exports` Durable Object with sqlite, cron `* * * * *`, `workers_dev: true`, `preview_urls: false`, **no** `routes`.
   - `observability` on with `invocation_logs: false`, because invocation logs record request URLs and headers.
   - vars: `APP_ENV=production`, `API_BASE_URL=https://api.getbeam.fyi`, `FRONTEND_URL=https://getbeam.fyi`, the OAuth redirect URIs on that host using the paths in `config.py`, `TRUSTED_PROXY_HOPS=0`, `INGEST_TRUST_CF_CONNECTING_IP=true`, `INGEST_CF_PEER_CHECK_MODE=off`, `FLAG_PROFILE=baseline`, `SERVICE_STATE=run`. No account id.

**C. App changes** (small, existing hosts unaffected)

6. [x] `apps/api/config.py`: `db_create_all_on_boot: bool = True`. `apps/api/main.py`: run `create_all` only when true. Reason: at boot it creates any missing table, which would silently write production schema and then make the pending `c5e0f2b8d163` migration fail with "already exists".
7. [x] `apps/api/services/email_rate_limiter.py`: when the hour key is missing, count `campaign_touchpoints` joined to `campaigns` for the site with `channel='email'`, `status='sent'`, `sent_at >=` start of the UTC hour (naive UTC column), then `SET key n NX EX 3600` before `INCR`. Use its own short session. A failed query logs and continues as today, failing open.
   - The record is adequate for campaign sends. Test sends (`/test-send`) write no row, so those alone are forgotten on restart. Accepted and documented.
8. [x] `apps/api/routers/demo.py`: `_client_ip` delegates to `resolve_client_ip`. Today it trusts `X-Forwarded-For` first; on Cloudflare that is absent for browsers, so the demo would look up an internal address.

**D. Operator scripts** (`scripts/`, bash 3.2 safe; JSON handled by small Node helpers; `WRANGLER_SEND_METRICS=false`)

9. [x] `lib-account.sh`: get a token with `wrangler auth token` or `CLOUDFLARE_API_TOKEN`, pass it to curl through stdin config (never argv), query zone `getbeam.fyi`, require exactly one active match, export its `CLOUDFLARE_ACCOUNT_ID`. The export also defeats a stale `.wrangler/cache` account. Never print the id. Refuse with one clear sentence otherwise.
10. [x] `copy-secrets.sh`: `railway variables --json | node filter-secrets.mjs | wrangler secret bulk`, `pipefail` on. Default is dry-run; `--apply` sends. Prints names in groups: copied, empty in Railway, set in `wrangler.jsonc` (`same` or `differs`), handled by `FLAG_PROFILE`, excluded, **unclassified**. `--apply` refuses while any name is unclassified. Default-on switches and tunables that differ from the resolved value are listed as `differs`, so a Railway override is not lost silently. Misspelled `FARBLLED_*` names are reported as handled by the profile. Passes `--service` and `--environment` through to Railway.
11. [x] `deploy.sh`: account check, then require `--migrations-applied` (an acknowledgement; it never runs or checks a migration), then `wrangler deploy --containers-rollout=immediate`. `--stopped` adds `--var SERVICE_STATE:stop`; `--dry-run` skips login. Refuses if `wrangler.jsonc` contains `routes` or `route`.
12. [x] `smoke.sh <base-url>`: GET `/health`, `/health/ready`, `/pixel/tracker.js`, `/openapi.json`, and `OPTIONS` on ingest. Read-only. Waits up to 5 minutes for the first success because first provisioning is slow. Non-zero on any failure.

**E. CI, docs, cleanup**

13. [x] `.github/workflows/cloudflare-api.yml`, `permissions: contents: read`:
    - job `check`, on pull requests touching these paths and on dispatch: `npm ci`, typecheck, tests, shellcheck, **full** image build with Chromium, boot smoke against a Postgres service at head. No secrets.
    - job `deploy`, dispatch only, on `main` only, needs `check`, input `migrations_applied` must be true, uses `secrets.CLOUDFLARE_API_TOKEN`. Mask the account id and workers.dev host with `::add-mask::` before any wrangler output. Inputs reach the shell through `env:`, never inline `${{ }}`.
14. [x] `README.md` runbook (see Runbook Outline). Delete `.github/workflows/keep-warm.yml` and fix references found by grep.
15. [x] Tests: `test/*.test.ts` (container logic against a fake `ctx.container`, env, flags, config parsing) and `tests/unit/test_cloudflare_env_contract.py`, `tests/unit/test_email_rate_limiter_seed.py`, `tests/unit/test_db_create_all_flag.py`, a demo client-IP case, and `tests/integration/test_email_rate_limiter_seed.py`.

## Flag Profiles

**baseline** (11): `AGENT_DETECTION`, `AGENT_FETCH_BEACON`, `AGENT_GATEWAY`, `AGENT_MARKER`, `COMPANY_GRAPH`, `CONNECTION_NUDGE`, `LOCATION_REVEAL`, `REFERRALS`, `REQUEST_LOG`, `TINYFISH_ENRICHMENT` (each `_ENABLED`), `ENABLE_OSINT_SCAN`.

**all**: every `bool = False` in `config.py` except the nine locked exclusions, and except `JOB_CHANGE_DETECTION_ENABLED` (**deviation D-1**).

**D-1 reason:** with it on, every ingest batch queues a Celery message to the in-container Redis. No worker exists, so nothing reads the queue, no detection happens, and the queue cannot be evicted. It fills the 256 MB limit, after which Redis writes fail and the email cap, spend caps and alert dedup all fail open. Reverting D-1 is one line in `config/flags.json`.

No flag crashed boot with every key missing (probed). What "all" does in use:

| Effect | Flags |
|---|---|
| Emails people | `DAILY_DIGEST` (each owner with a verified pixel, daily 13:00 UTC), `OUTCOMES_DIGEST` (owners, Monday 15:00 UTC), `AGENT_CONCIERGE_CONVERSION` (owner email triggered by an anonymous public call, daily cap in Redis) |
| Widens who a campaign may email | `CANDIDATE_OUTREACH` (unconfirmed people; campaign approval still required) |
| Writes outside Beam unattended | `CRM_AUTO_PUSH` (new segments into customers' CRMs), `LEADPIPE_PIXEL_AUTOPROVISION` (creates vendor pixels, uses quota, cannot be moved). `AD_AUDIENCES` writes only when a user pushes |
| Publishes publicly unattended | `CHANGELOG_SYNC` (AI-written entries from merged pull requests, 30 s after boot; without `GITHUB_TOKEN` it logs a warning) |
| Spends credits or quota | `ENRICH_CAPTURED_EMAIL_PDL`, `ENGAGE_OUTCOME_CAPTURE` (X API reads), `SITE_ANALYSIS`, `CAMPAIGN_PLANNER_TOOLS`, `ENABLE_CONTENT_READER` (Gemini), `ENABLE_GITHUB_READER` (GitHub quota) |
| Can mislabel real data | `SITE_INGEST_LIMIT` and `INGEST_VELOCITY` (placeholder thresholds; flagged visitors drop out of metrics and outreach), `FINGERPRINT_V2_FALLBACK` (more false matches), `OSINT_SITE_OVERLAP_PROMOTES` (measured to raise confidence on degraded scans), `CADENCE_BOT_FLAG` and `WS2_CLASSIFIER` (untuned; badge only) |
| Needs a key or data | `INFLOW_X402` without `INFLOW_API_KEY`: warning, paid routes 503. With a key but `INFLOW_ENVIRONMENT` at its `sandbox` default, paid routes accept test money. `IP_ORG_*` on empty tables: safe misses; the first load runs 24 h or 7 days after a restart-free boot and briefly locks the table |

## First-boot Catch-up (after 24 days down)

| When | Job | Effect |
|---|---|---|
| +20 s | Resolution sweep | Up to 20 visitors per auto-identify site per run, within 50 a day per site. Spends provider credits; `RESOLUTION_RETRY_COOLDOWN_DAYS=0` retries past failures. Can email owners "hot visitor" alerts; the 7-day dedup was in the lost Redis |
| +45 s | Connection nudge | One email per social account that expired or will within 7 days, repeating every 24 h until reconnected |
| about 1 min | Scheduled blog posts | Publishes every overdue scheduled post at once |
| +60 s | Referral activation | Grants earned quota. No email |
| about 5 min | Erasure sweep | Processes overdue deletion requests. Wanted |
| +60 min | Social sync | Reads connected accounts |
| daily and Monday | Digests | Only under `all`; one per site, not one per missed day |

Intent alerts look back 24 h only, so they do not catch up. The runbook gives read-only SQL counts for the first three rows to run before deploying.

## Redis Loss On Restart

| Lost | Consequence |
|---|---|
| Email hourly cap | Re-seeded from Postgres (step 7) |
| Daily spend caps: paid OSINT, OSINT scan, site analysis, TinyFish, demo budget, GitHub and content readers | Reset to zero, so a restart allows up to one more day's cap |
| Hot-visitor (7 days) and intent (24 h) alert dedup, lead-notification cap | Possible repeat email to a site owner |
| OAuth state and PKCE | A sign-in in progress must be retried |
| Rate-limit counters, aggregation locks, x402 in-flight and conversion caps | Reset; they rebuild in minutes |
| Provider response caches | Some repeat lookups; durable results are in Postgres |

## Other Verified Points

- **Database pool:** stays 3+2. One instance peaks at 5 connections, 10 with an overlap, under the pooler's 15-client cap. Keep the session pooler on 5432, because `retention.py` holds advisory locks.
- **Overlap:** the platform stops the old container before starting the new one, and there is one named object. If two did overlap, the main sweeps take Postgres advisory locks; blog publishing is idempotent.
- **Webhooks and 120 s calls:** body bytes are streamed unread, and FP-1 proved 6 minutes. A deploy cuts calls longer than 30 s.
- **Logs:** container stdout goes to Workers Logs. No access log and no invocation log.
- **Unchanged:** trailing-slash redirects still use an `http://` Location, as on Railway.

## Runbook Outline

1. Log in; run the account check. 2. Back up the database; run the catch-up counts. 3. **Approval 1:** apply `e8c4a1b67d02`, `b4d9e1a7c052`, `c5e0f2b8d163` with `ALEMBIC_ALLOW_REMOTE=1` typed by hand. 4. `deploy.sh --stopped --migrations-applied`. 5. `copy-secrets.sh`, review, `--apply`. 6. `deploy.sh --migrations-applied`: production jobs start here. 7. `smoke.sh` on workers.dev. 8. **Approval 2:** move `api.getbeam.fyi` to the Worker in the dashboard, then smoke again. Dashboard changes sit outside the config, so re-check the domain after the next deploy, then set `workers_dev` false in a follow-up. 9. Set `FLAG_PROFILE=all` after reading the flag table; deploy. 10. Rollback: `FLAG_PROFILE=baseline`; `wrangler rollback` for Worker code; `SERVICE_STATE=stop` as the off switch. Railway has nothing running, so DNS rollback alone restores nothing. The three migrations are additive; do not downgrade.

An 8 GB Apple-silicon Mac with 5 GB free should use the GitHub workflow for step 6: the image is amd64 and includes Chromium.

## Touchpoints

New: `infra/cloudflare/beam-api/**`, `.github/workflows/cloudflare-api.yml`, the tests in step 15.
Changed: `.dockerignore`, `apps/api/config.py`, `apps/api/main.py`, `apps/api/services/email_rate_limiter.py`, `apps/api/routers/demo.py`.
Deleted: `.github/workflows/keep-warm.yml`. Untouched: root `Dockerfile`, `railway.json`, `apps/web`, migrations.

## Public Contracts

- HTTP API, pixel and webhook URLs: unchanged. New possible response: 503 with `Retry-After` while the container starts.
- New setting `DB_CREATE_ALL_ON_BOOT`, default true. `check_and_reserve_email(site_id) -> bool`: same signature.
- New Worker vars: `FLAG_PROFILE`, `SERVICE_STATE`. New repo secret: `CLOUDFLARE_API_TOKEN`.

## Blast Radius

About 25 new files, 5 changed, 1 deleted. Risk class: **high** (container and runtime, secrets, trust boundary for caller IP). No schema, billing or auth logic changes.

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| G1 Worker unit tests and typecheck | Fully-Automated | AC-4, AC-5, AC-6, AC-7, AC-8 |
| G2 Python contract and unit tests | Fully-Automated | AC-2, AC-7, AC-8, AC-9, AC-11 |
| G3 Email seed against real Postgres and Redis | Hybrid | AC-9 |
| G4 Image build and boot, both profiles | Hybrid | AC-1, AC-2, AC-3 |
| G5 `wrangler deploy --dry-run` | Hybrid | config is valid |
| G6 `wrangler dev` end to end | Hybrid | AC-1, AC-4, AC-5, AC-6 |
| G7 Script tests and shellcheck | Fully-Automated | AC-10 |
| G8 Full image with Chromium in GitHub Actions | Hybrid | AC-1 with the shipped image |

## Test Infra Improvement Notes

- `fakeredis` is missing from the current venv: `uv pip install --python <venv>/bin/python fakeredis`.
- The privacy hook blocks shell commands containing `.env` text, including JavaScript `this.env.X`. Create source with the Write tool, and pass throwaway values with `docker run -e`.

## Resume and Execution Handoff

1. Selected plan: `process/features/cloudflare-migration/active/cloudflare-backend-cutover_24-12-26/cloudflare-backend-cutover_PLAN_24-12-26.md`
2. Last completed step: EXECUTE (24-12-26). G1-G7 pass locally; G8 has not run. Nothing deployed. See `cloudflare-backend-cutover_REPORT_24-12-26.md`.
3. Validate-contract: written, inline below.
4. Context: listed under Context.
5. Next step: EVL confirmation run by vc-tester, then G8 on GitHub, then the runbook in `infra/cloudflare/beam-api/README.md`.

## Validate Contract

generated-by: outer-pvl
date: 2026-12-24
Status: CONDITIONAL
Gate: CONDITIONAL — 0 FAILs; concerns fixed in the plan during one inline supplement pass, except three gaps on record below.

| Check | Result |
|---|---|
| Infra fit | PASS — built, booted and run through `wrangler dev` |
| Test coverage | CONCERN — Chromium layer cannot be built here; moved to G8 |
| Breaking changes | PASS after fixes: `create_all` at boot, demo caller IP |
| Security | PASS after fixes: no access or invocation logs, masked CI output, token not in argv |
| A Image / B Worker / C App | PASS — probed / PASS after config-change restart was added / PASS |
| D Scripts / E CI | CONCERN — real Railway and Cloudflare calls can only be stubbed here |

### Parallel strategy
Sequential, one vc-execute-agent (opus). Signal score 3/7 (S2, S6, S7). Parallel agents were considered; A to D share the env contract, so the merge cost exceeds the gain.

### Execute-agent instructions
- E1 Never contact Railway, a Cloudflare account, Supabase or the user's Mac. Stub `railway`, `wrangler` and `curl` on `PATH` in script tests.
- E2 Pin `DATABASE_URL` explicitly in every alembic or pytest command. Use uniquely named containers and remove only those; other containers here belong to someone else.
- E3 For local builds, make a throwaway base image from `python:3.11-slim-bookworm` that installs `/root/.ccr/ca-bundle.crt`, pass it as `BASE_IMAGE`, use `--network host` and proxy build args, and set `INSTALL_CHROMIUM=0`. Keep it in the scratchpad; commit none of it.
- E4 For G6, use a scratch wrangler config whose Dockerfile is `FROM <image built in G4>`.
- E5 Assert values, not only status codes: the test must fail if a sentinel secret appears in any script output or temp file.
- E6 If a gate cannot run, report it as not run. Do not weaken it.

### Test gates
Set `PY` to the venv python and `W=infra/cloudflare/beam-api`.

- **G1** `cd $W && npm ci && npm run typecheck && npm test`. Must cover: concurrent requests cause one `start()`; 503 after the deadline; no retry of a POST; restart on env change; `SERVICE_STATE=stop`; missing required secret; scheme-only URL change; `redirect: manual` preserved; exit 143 is not an error.
- **G2** `APP_ENV=test DATABASE_URL=postgresql+asyncpg://localhost/test REDIS_URL=redis://localhost:6379/15 $PY -m pytest -q tests/unit`. Compare with a baseline run taken before editing; no new failures. The contract test must be shown to fail when a fake flag and a fake setting are added to a temp copy of `config.py`.
- **G3** `$PY -m pytest -q tests/integration/test_email_rate_limiter_seed.py` on disposable Postgres and Redis: 49 sent rows this hour and an empty Redis allow exactly one more; rows from the previous hour and other sites are ignored; a database error still allows.
- **G4** Build with `docker build -f - . < $W/Dockerfile`, as wrangler does. Migrate a disposable Postgres to head **from a separate command**. Boot at `--cpus 0.5 -m 4g` with `MOCK_EXTERNAL_APIS=true` for each profile, using the env produced by `src/env.ts`: `/health`, `/health/ready`, `/pixel/tracker.js` 200; ingest for a seeded site with a browser User-Agent 204 and the row stores the `CF-Connecting-IP` value; an oversized chunked body 413; no traceback after 100 s; `docker stop` under 5 s; killing `redis-server` brings it back. Also boot against an **empty** database and assert no table was created.
- **G5** `cd $W && WRANGLER_SEND_METRICS=false npx wrangler deploy --dry-run` with the E4 config, and the committed config checked by its unit test.
- **G6** `npx wrangler dev --test-scheduled`: cron tick starts the container; the G4 requests pass through it; a signed-webhook body arrives byte-identical; SIGTERM then next request recovers; changing a var recycles on a tick.
- **G7** `docker run --rm -v "$PWD:/mnt" -w /mnt koalaman/shellcheck:stable $W/scripts/*.sh $W/container/*.sh`, plus stub-driven script tests: dry-run is the default, wrong account refused, unclassified name refused, missing `--migrations-applied` refused. Run them under bash 3.2 using the `bash:3.2` image.
- **G8** Pull request job `check` green in GitHub Actions. **Required before the first deploy**, not before EXECUTE closes.
- **Regression** `git diff --check`; `git diff --stat` shows no change to the root `Dockerfile`, `railway.json`, migrations or `apps/web`; `grep -rnE "alembic|create_all" $W .github/workflows/cloudflare-api.yml` matches only docs and the disposable-database step in job `check`.

### High-risk pack
Required and manual-first: G4 and G6 output, a secrets-leak test result, and the runbook's two approval steps.

### Known gaps on record
1. Chromium layer unproven until G8. Closing it here would need the environment to allow `deb.debian.org`.
2. Real platform behaviour for this image is unproven until the first deploy: placement, rollout stop time, always-on over days, dashboard domain surviving later deploys. Covered by `smoke.sh` and runbook checks.
3. Caller-IP handling on the custom domain is untested; FP-4 proved the header on workers.dev only. Re-check on the custom domain at runbook step 8.

### Backlog artifacts
After the soak: move to the `durable_object` scheduling policy when it leaves beta; durable spend caps; web app migration.

### Accepted by
Pending: the orchestrator records acceptance of the three gaps and of deviation D-1.

## Autonomous Goal Block

```
SESSION GOAL: Beam API hosted on Cloudflare Containers (code only)
Charter + umbrella plan: N/A — single plan
Autonomy: code writing authorised by the user 24-12-26
Hard stop conditions / safety constraints:
- No production migration, no DNS or route change: each needs its own yes
- No contact with Railway, Cloudflare accounts or Supabase during EXECUTE
- No secret value printed, written to disk or committed
Next phase: EXECUTE: process/features/cloudflare-migration/active/cloudflare-backend-cutover_24-12-26/cloudflare-backend-cutover_PLAN_24-12-26.md
Validate contract: inline in plan
Execute start: G1, G2, G7 automated | G3-G6 local Docker | G8 GitHub Actions | high-risk pack: yes
```
