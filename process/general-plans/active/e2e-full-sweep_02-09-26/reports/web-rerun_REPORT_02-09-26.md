---
name: report:web-rerun
description: "Web dashboard Playwright e2e re-run — full 70-test sweep on an idle box after the RAM-starved first attempt"
date: 02-09-26
metadata:
  node_type: memory
  type: report
  feature: e2e-full-sweep
  phase: web-rerun
---

# Web Dashboard Playwright Re-Run — 02-09-26

Re-run of the `apps/web` Playwright suite after the first attempt was terminated
mid-flight by RAM starvation (39 of 70 tests executed; 16 reds had no failure
bodies because the `list` reporter only prints them at run end).

## Pre-Flight

Measured at 06:33–06:35 local, before any server or browser was started.

| Check | Value | Verdict |
|---|---|---|
| `Pages free` | 3834 pages (~15 MB) | Misleading on its own |
| `memory_pressure` system-wide free | **49%** | OK — operative signal |
| Swap | 3891 MB used / 5120 MB total | Heavy but not exhausted |
| Load average | 10.57 / 30.18 / 47.73 | Decaying from the earlier spike |
| Ports 3000 / 8000 / 3999 | none listening | Clear |
| `chrome-headless-shell` count | 0 | Clear |

Note on RAM: the raw `Pages free` figure (~15 MB) looks alarming but is macOS
inactive/purgeable accounting, not real starvation. `memory_pressure` reporting
49% system-wide free is the signal that matters, and it is healthy.

### Environment guard

Local stack exported into the shell (shell env overrides the repo env files,
none of which were read):

```
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5432/retarget_agent
REDIS_URL=redis://localhost:6379/0
APP_ENV=development
MOCK_EXTERNAL_APIS=true
NEXT_PUBLIC_API_URL=http://localhost:8000
```

The localhost assertion loop passed (`env guard PASS`). It had to be run under
`/bin/bash` — the harness shell is zsh, which rejects the `${!v}` indirect
expansion in the supplied snippet with `bad substitution`.

### Database preconditions (verified, not migrated)

| Check | Value |
|---|---|
| `demo@getbeam.fyi` | present, `is_admin=f` |
| `admin@getbeam.fyi` | present, `is_admin=t` |
| `alembic_version` | `a2d5f9c31e07` (expected head) |
| public tables | 57 |
| Redis `PING` | `PONG` |

No alembic command was run. Port **:5432** (native Homebrew Postgres) was used
throughout; the Docker :5433 stack is not running.

### Suite inventory

13 spec files under `apps/web/e2e/`: `agents`, `blog`, `companies`,
`connectors-ads-push-warning`, `connectors-ads`, `dashboard`,
`linkedin-connect-wizard`, `linkedin-outreach-extension`, `onboarding-canary`,
`onboarding`, `social`, `visitors`, plus `auth.setup.ts`.

`playwright.config.ts` is committed and unmodified: `workers: 1`,
`fullyParallel: false`, `timeout: 60_000`, `retries: 0`, `webServer` timeout
`30_000` with `reuseExistingServer`.

## Coordination Hold

A coordinator HOLD arrived mid-prep: a peer session's browser run was still live
on the box. At that point I had already started uvicorn (pid 53459) as a
pre-warm; it was killed immediately and ports 3000/8000/3999 confirmed free
again before any Playwright or `next dev` process was launched. No browser was
ever started under the hold.

Release conditions required before Run 1: peer process count 0 **and** port 3311
empty, confirmed on two polls 60 s apart, **and** a `GO` file present.

| Poll | Time | Peer procs | Port 3311 | GO file |
|---|---|---|---|---|
| 1 | 06:35:44 | 0 | empty | PRESENT |
| 2 | 06:36:54 | 0 | empty | PRESENT |

Both conditions satisfied on two polls 70 s apart. Run 1 started 06:37.

### Pre-run safety verification

Before launching the browser I confirmed the served app was pointed at the
local API, not production Railway (a known trap in this repo). Grepping the
served HTML and JS chunks returned **only `localhost:8000`** and zero
`api.getbeam.fyi` / `railway.app` references.

Servers were pre-warmed by hand (uvicorn health 200, `next dev` ready in
1.9 s) and picked up by the config's `reuseExistingServer`, so the 30 s
`webServer` window was never the failure point.

## Run 1 — full suite

```
43 passed (37.0m)
19 failed
8 skipped
70 total
```

`auth.setup.ts › authenticate` passed in **2.6 s**. On the idle box the
committed 60 s timeout was never in question — this resolves the first
attempt's largest open question.

### Per-spec breakdown

| Spec | passed | failed | skipped | total |
|---|---|---|---|---|
| `auth.setup.ts` | 1 | 0 | 0 | 1 |
| `agents.spec.ts` | 4 | 0 | 0 | 4 |
| `blog.spec.ts` | 5 | 2 | 0 | 7 |
| `companies.spec.ts` | 2 | 0 | 0 | 2 |
| `connectors-ads-push-warning.spec.ts` | 0 | 0 | 2 | 2 |
| `connectors-ads.spec.ts` | 3 | 2 | 0 | 5 |
| `dashboard.spec.ts` | 4 | 0 | 0 | 4 |
| `linkedin-connect-wizard.spec.ts` | 5 | 4 | 0 | 9 |
| `linkedin-outreach-extension.spec.ts` | 3 | 0 | 0 | 3 |
| `onboarding-canary.spec.ts` | 5 | 2 | 0 | 7 |
| `onboarding.spec.ts` | 4 | 9 | 1 | 14 |
| `social.spec.ts` | 3 | 0 | 0 | 3 |
| `visitors.spec.ts` | 4 | 0 | 5 | 9 |
| **Total** | **43** | **19** | **8** | **70** |

## Root Cause A — free-plan site quota (9 failures + 1 skip)

**Verdict: environment / seed-data defect. Not a product defect, not a
selector defect.**

All nine `onboarding.spec.ts` failures share one error body:

```
Error: expect(locator).toBeVisible() failed
Locator: locator('text=Install tracking pixel')
Expected: visible
Timeout: 10000ms
Error: element(s) not found
```

(`onboarding.spec.ts:233` differs only in the locator —
`text=Detecting your platform').or(locator('.animate-spin')).first()`.)

Every one of these tests calls `fillCreateForm(...)` and then expects the
pixel-install step. The create step never advances, so the install-step
locator never appears.

Cause, proven directly against the running API:

```
POST /api/v1/sites/  (as demo@getbeam.fyi)
HTTP 402
{"detail":{"code":"site_limit_reached",
  "message":"Your Free plan includes 1 website. Upgrade to add more.",
  "plan":"free","limit":1,"current_count":1,"upgrade_url":"/pricing"}}
```

`apps/api/services/billing.py:27` sets `PLAN_SITE_LIMITS["free"] = 1`, and the
seeded `demo@getbeam.fyi` is on the `free` plan already owning one site
(`Demo SaaS App` / `https://demo.example.com`, created 04:09 today). The
onboarding suite is written on the assumption that the signed-in user has room
to create a site; the seed as it stands makes that impossible.

The same cause explains the ninth skip: `onboarding.spec.ts:367` guards on
`test.skip(!testSiteId, "Could not create test site")`.

This is a seed/plan contract mismatch, not a regression in the onboarding UI.
Nothing in `apps/web/src/` is implicated by these ten results.

### Skips and their guards

| Test | Guard |
|---|---|
| `visitors.spec.ts:75,85,92,107,118` (5) | `E2E_PRIVACY_HOLD_VISITOR` unset — needs a Clerk auth harness that does not exist. Known, expected. |
| `connectors-ads-push-warning.spec.ts:77,101` (2) | `test.skip(true, "Connectors page did not render (auth harness gap G2)")` |
| `onboarding.spec.ts:366` (1) | `test.skip(!testSiteId, "Could not create test site")` — Root Cause A |
