---
phase: cloudflare-backend-cutover
date: 2026-12-24
status: COMPLETE_WITH_GAPS
feature: cloudflare-migration
plan: process/features/cloudflare-migration/active/cloudflare-backend-cutover_24-12-26/cloudflare-backend-cutover_PLAN_24-12-26.md
---

# Cloudflare Backend Cutover — EXECUTE Report

The code is written and passes gates G1 to G7 locally. Nothing has been deployed,
migrated or moved in DNS. The shipped image, which includes Chromium, has not been
built yet; that is G8, in GitHub Actions.

## What Was Done

Checklist steps 1 to 15: the Worker, the image, the four operator scripts, the
workflow, the runbook, the `DB_CREATE_ALL_ON_BOOT` setting, the email-cap rebuild,
the demo caller-IP fix and the tests. `keep-warm.yml` is deleted.

## What Was Skipped or Deferred

- G8 needs a pull request or a manual run on GitHub.
- All live steps: login, migrations, secrets, deploy, DNS.
- No follow-up plan stubs were created.

## Test Gate Outcomes

| Gate | Result |
|---|---|
| G1 | Pass. `npm ci`, typecheck clean, 63 of 63 tests |
| G2 | Pass. 3260 passed, 2 skipped, 1 failed. Baseline before edits: 3240 passed, 2 skipped, the same 1 failed (a DNS test that the sandbox proxy breaks) |
| G3 | Pass. Included in a run of 30 integration tests on disposable Postgres and Redis |
| G4 | Pass for both profiles, without Chromium. Healthy in 4 to 6 s, 131 MiB, stopped in 0 to 1 s with exit code 143, no traceback in 100 s. Empty database: 0 tables created |
| G5 | Pass with the scratch config of instruction E4 |
| G6 | Pass. See below |
| G7 | Pass. shellcheck clean; 23 script tests pass on the system bash and on bash 3.2.57 |
| G8 | Not run |

G6 detail: a cron tick started the container in 2.8 s. The database stored the
`CF-Connecting-IP` value. A 400 KB chunked body got 413. A signed webhook with mixed
whitespace and UTF-8 was accepted, and the same body plus one byte was rejected.
After SIGTERM the next request got 200 in 2.6 to 3.1 s. After SIGKILL a tick
recovered it. Changing `FLAG_PROFILE` recycled the container with the new flags.
`SERVICE_STATE=stop` stopped it, and requests got 503 with `Retry-After`.

## High-risk Evidence

- **Secret leaks:** the script tests feed marker values as token, account id and
  secrets, and fail if any marker reaches the output, argv of `curl`, or a temp file.
- **Trust boundary:** the API sees only the `CF-Connecting-IP` value as caller.
- **Schema:** the deployment has no schema command, and booting on an empty database
  creates nothing.
- **Approvals:** the runbook has two manual approvals, for the database (step 3) and
  for the domain (step 8).

## Plan Deviations

- Flag data is in `config/flags.json`, not `src/flags.ts`, so the Worker, the scripts
  and the Python test read one list. Reverting D-1 is one line there.
- The plan does not name the nine locked exclusions. They were derived:
  `CELERY_WORKER_ENABLED`, `ADS_ASYNC_PUSH`, `CRM_ASYNC_PUSH`, `MOCK_EXTERNAL_APIS`,
  `INVITE_ONLY`, `CAPTURIFY_ENABLED`, `IDENTITY_COOP_ENABLED`, `REENGAGEMENT_ENABLED`,
  `REENGAGEMENT_INSTALL_NUDGE_ENABLED`. **Needs confirmation.**
- The workflow has two extra inputs: `deploy`, so a manual run can only check, and
  `stopped`, for the first deploy.
- Extra files: `ci-mask.sh`, small `.mjs` helpers, `test/image-boot.sh` and
  `test/print-container-env.ts`. Extra dev dependency: `@cloudflare/workers-types`.
- Values over Cloudflare's 5 KB secret limit are listed and not copied.
- An unknown `SERVICE_STATE` counts as `run` and logs an error.
- Two existing demo integration test files changed to match the caller-IP fix.

## Test Infra Gaps Found

- The Chromium layer cannot be built in this sandbox.
- A test request without a browser User-Agent is dropped as a bot with 204 before the
  body is read, so it cannot test the size limit.

## Closeout Packet

- Classification: `Keep in active/testing`.
- Verified: everything in the gate table, locally.
- Unverified: G8 and all behaviour of the real Cloudflare platform.
- Next: independent EVL run by vc-tester, then G8, then the runbook.

## Forward Preview

### Test Infra Found
`test/image-boot.sh IMAGE baseline|all|empty-database` boots the real image with the
environment the Worker would build. It refuses a database that is not local.

### Blast Radius Changes
None beyond the plan, apart from the two demo test files.

### Commands to Stay Green
`npm run typecheck && npm test` in `infra/cloudflare/beam-api`, and
`pytest tests/unit/test_cloudflare_env_contract.py`.

### Dependency Changes
- Wrangler 4.177.0 warns that the `default` container scheduling policy is
  deprecated. It does not block a deploy. Moving off it needs a replacement
  container application.
- `.dockerignore` excludes only the root `.env`. An `apps/api/.env` on the machine
  that builds would end up in the image. None exists in this checkout.
