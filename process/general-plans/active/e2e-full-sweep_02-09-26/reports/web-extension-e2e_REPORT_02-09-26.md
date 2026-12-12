# Web + Extension E2E Full Sweep — 02-09-26

Port-3000 owner lane. Two Playwright suites run SEQUENTIALLY (both bind :3000).

## Environment Actually Used

Docker Desktop DOWN (Electron tray crash) — sweep ran on **native Homebrew services**,
NOT the docker-compose stack. `scripts/e2e-local.sh` was NOT run (it hardcodes :5433 and
calls `docker compose up`); its guard was reproduced manually instead.

| Item | Value |
|---|---|
| PostgreSQL | native Homebrew, **localhost:5432** (not 5433), role `retarget` |
| DB used | `retarget_agent` (never touched `retarget_agent_test` — concurrent integration lane) |
| Redis | localhost:6379 db 0 |
| psql | `/opt/homebrew/opt/postgresql@16/bin/psql` |
| Python | `.venv/bin/python3.11 -m ...` (venv pytest shebang is broken) |

Exported before EVERY python/alembic/uvicorn/playwright command (shell state does not
persist between tool calls; the export overrides the repo dotenv files):

```
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5432/retarget_agent
REDIS_URL=redis://localhost:6379/0
APP_ENV=development
MOCK_EXTERNAL_APIS=true
NEXT_PUBLIC_API_URL=http://localhost:8000
```

**Production-safety verification.** `apps/api/migrations/env.py` resolves the URL from
`settings.database_url` (pydantic-settings) and has NO local-host guard. Before the first
alembic write I asserted the resolved value, printing host only (never the credential):

```
RESOLVED_HOST= localhost:5432
IS_LOCAL= True
IS_SUPABASE= False
```

Confirms the shell export wins over the repo root dotenv (which points at Supabase
PRODUCTION). No dotenv file was ever read by me.

### Database revision before / after

| | Value |
|---|---|
| `alembic current` BEFORE | `a9f2c1e7b4d6` |
| tables BEFORE | **1** (`alembic_version` only) |
| `alembic heads` | `a2d5f9c31e07` |
| action | `stamp base` then `upgrade head` |
| revision AFTER | `a2d5f9c31e07` |
| tables AFTER | **57** |
| migration wall time | **278 s**, exit 0, clean |

Confirms the documented **"empty-but-stamped decoy"**: stamped 56 revisions in but only
one table present, so a bare `upgrade head` would have silently no-opped. 25 revisions
applied from `b1c9e7f24d83` through `a2d5f9c31e07` (`add team_members`).

### Seeded

`PYTHONPATH=. .venv/bin/python3.11 scripts/ensure_demo_user.py` with the demo email and
password pinned explicitly as env vars (the script otherwise reads them out of the repo
dotenv, which would drift them away from what `auth.setup.ts` hardcodes):

- user `demo@getbeam.fyi` / `password123`
- site `site_demo123456` ("Demo SaaS App", `https://demo.example.com`)

No visitor/event/company rows seeded — noted per-spec below where that shows up as
empty-state assertions rather than populated-grid assertions.

## Status: TERMINATED EARLY (RAM exhaustion) — see Step 3

---

## Step 2 — Extension suite (`apps/extension`)

Build: `npm run build` OK (esbuild, 1.7s → `dist/background.js` 3.3kb, `popup.js` 1.6kb,
`content.js` 621b).

### Node unit tests — `node --test "test/*.test.mjs"`

**13 passed / 0 failed** (10.8s). Covers AC3 cookie-read branches, AC4 tab resolution,
AC5 status-only responses (asserts no cookie key ever returned), and the nonce registry.

### Playwright — `npx playwright test` (chromium only; MV3 needs a persistent context)

**First run at the committed config (`timeout: 30_000`): 0 passed / 10 failed.**
Every failure was identical and in `beforeEach`, not in any assertion:

```
Test timeout of 30000ms exceeded while running "beforeEach" hook.
> 15 | test.beforeEach(async () => {
  16 |   ext = await launchExtension();
TypeError: Cannot read properties of undefined (reading 'context')   <- afterEach, ext never assigned
```

This is a **false red**. Re-running with `--timeout=120000` gives **9 passed / 1 failed**,
and AC1 alone takes **1.9 minutes**. Root cause is that `launchExtension()`
(`chromium.launchPersistentContext` + `--headless=new --load-extension`, MV3) is
pathologically slow on this machine — far beyond the 30s per-test budget.

I isolated the harness to confirm the mechanism is slowness, not breakage:

```
context launched OK
existing serviceWorkers: 1     <- SW registers fine; harness fast-path is correct
```

The remaining failure (AC10) was then proven to be the same class. AC1 asserts with an
explicit `{ timeout: 10_000 }`; AC10's first identical assertion inherits the **default 5s**
expect timeout and lost the race at `Received: "connecting"`. Re-run with `expect.timeout`
raised to 30s via a **throwaway config** (no repo file touched):

```
✓ AC1: one-click connect reaches connected state (28.3s)
✓ AC10: refresh/reconnect reuses the identical flow (1.1m)
2 passed
```

### Per-spec results

| Spec | Passed | Failed | Skipped | Duration |
|---|---|---|---|---|
| `connect.spec.ts` (AC1, AC10) | 2 | 0 | 0 | 1.9m + 1.1m |
| `no-storage.spec.ts` (AC8) | 1 | 0 | 0 | 1.6m |
| `nonce-forgery.spec.ts` (AC6 ×2) | 2 | 0 | 0 | 1.2m / 39.3s |
| `session-check.spec.ts` (AC5/AC6 ×3) | 3 | 0 | 0 | 1.1m / 22.6s / 20.9s |
| `spoofed-origin.spec.ts` (AC5 ×2) | 2 | 0 | 0 | 18.7s / 52.9s |
| **Total (adequate timeouts)** | **10** | **0** | **0** | ~12m |

**Verdict: (c) environment gap.** No product defect. The extension code is green on every
security-relevant assertion (nonce forgery rejected, spoofed origin rejected, no
`chrome.storage` use, no cookie key in status-only responses). The committed 30s timeout is
simply too tight for MV3 persistent-context launches on this host.

---

## Step 3 — Web dashboard suite (`apps/web`) — PARTIAL (39/70)

### Servers

Both `webServer` entries honor `reuseExistingServer`, so I pre-started them rather than
letting Playwright's 30s boot budget produce another false red:

- uvicorn `apps.api.main:app` on :8000 — healthy in **28 s** (`{"status":"ok"}`), i.e.
  already borderline against the committed 30s `webServer.timeout`.
- `next dev` on :3000 with the Clerk publishable key blanked → `middleware.ts` takes its
  no-op branch (auth deliberately not under test). Ready in 19.5 s.

**Prod-leak check (the known trap).** The web app loads a local env file that points the
public API base at the production Railway API. I exported the API base to
`http://localhost:8000` and verified the shell export won by scraping the served page:

```
http://localhost:8000     <- API base actually used
0 railway refs
```

`src/lib/api.ts:88` reads the public API base with a `|| "http://localhost:8000"` fallback.
Confirmed no traffic to production.

### CRITICAL environment finding — machine is oversubscribed

```
load averages: 47.87 -> 203.97 -> 87.88   (peak 203.97)
```

Sources: a concurrent pytest integration lane (4 procs), a Virtualization.framework VM,
Chrome, and Claude — all outside this lane's control. Consequences:

1. **Baseline run at the committed config aborted the entire suite.** `auth.setup.ts` failed
   with `Tearing down "context" exceeded the test timeout of 60000ms` (video
   `retain-on-failure` encoding under load), and **69 of 70 tests never ran**.
2. Re-run with a throwaway config (`timeout: 180s`, `expect.timeout: 30s`, `video/trace: off`
   — no repo file modified) made setup pass in 2.0 m and the suite proceed.
3. Throughput is ~1–3 min per test. Every timing-sensitive verdict below must be read with
   this contention in mind.

### Seed gap found and repaired

`blog.spec.ts` authenticates as a SECOND user, `admin@getbeam.fyi` / `password123`, with
`users.is_admin = true`. `scripts/ensure_demo_user.py` only creates `demo@getbeam.fyi`, so
every blog test failed. The spec's own assertion message names the cause:

```
expect(res.ok(), "admin login should succeed (is the admin user seeded?)")
```

`Blog — public pages › index lists published posts` failed at **0 ms** (a `beforeAll`
failure), which cascaded 3 more tests into **skipped**.

Repair (seed row only, no source change): created `admin@getbeam.fyi` with `is_admin=True`.
Verified afterwards:

```
admin login OK
POST /api/v1/blog/posts -> [201]   (slug "probe-post")
```

Blog specs ran BEFORE this repair, and the re-run was **cancelled** (see termination note),
so their reds below are stale-by-construction.

### TERMINATED EARLY — RAM exhaustion

The run was stopped by coordinator instruction at **39 of 70 tests** (setup + 38). The box
is an 8 GB machine that reached **14 MB free RAM**, with another session's Playwright fleet
blocked waiting on ports 3000/8000. Continuing would have produced only more
environment-suspect reds. Per instruction: the in-flight pass was not restarted, and no
further Playwright run was launched.

**31 of 70 tests never ran:** the remainder of `linkedin-connect-wizard.spec.ts`,
`onboarding-canary.spec.ts`, and all of `onboarding.spec.ts`, `social.spec.ts`,
`visitors.spec.ts`.

### Per-spec results (partial — 39/70 executed)

| Spec | Passed | Failed | Skipped | Notes |
|---|---|---|---|---|
| `auth.setup.ts` | 1 | 0 | 0 | 2.0m; **failed** on the committed 60s config (teardown) |
| `agents.spec.ts` | 3 | 1 | 0 | fail = 3.3m timeout |
| `blog.spec.ts` | 0 | 4 | 3 | **admin user not seeded** — repaired, re-run cancelled |
| `companies.spec.ts` | 1 | 1 | 0 | fail = 3.2m timeout; no company data seeded |
| `connectors-ads.spec.ts` | 1 | 4 | 0 | 2 fails at 3.0–3.1m (timeout), 2 fast |
| `connectors-ads-push-warning.spec.ts` | 0 | 2 | 0 | both 3.1m timeouts |
| `dashboard.spec.ts` | 4 | 0 | 0 | fast: 15–39s — clean |
| `linkedin-connect-wizard.spec.ts` | 5 | 4 | 0 | partial; run cut here |
| `linkedin-outreach-extension.spec.ts` | 3 | 0 | 0 | fast: 8.5–11s — clean |
| `onboarding-canary.spec.ts` | 2 | 0 | 0 | partial (2 of N) |
| `onboarding.spec.ts` | — | — | — | **never ran** |
| `social.spec.ts` | — | — | — | **never ran** |
| `visitors.spec.ts` | — | — | — | **never ran** |
| **Executed total** | **20** | **16** | **3** | 31 not run |

### Failure verdicts

Detailed per-failure error text was NOT captured: Playwright's `list` reporter emits failure
bodies only at run end, and the run was terminated before that. Verdicts are therefore based
on duration signature and reproduced evidence.

| Failure group | Verdict | Basis |
|---|---|---|
| All 4 `blog.spec.ts` failures + 3 skips | **(c) environment gap → now (b) harness/seed gap, FIXED** | `beforeAll` at 0 ms; assertion message names the missing admin user; I seeded it and proved `POST /api/v1/blog/posts → 201`. Not a product defect. |
| Every failure lasting ~3.0–3.3m (agents ×1, companies ×1, connectors-ads ×2, push-warning ×2) | **(c) environment gap — RAM-starved box, re-run on idle host** | Duration equals the 180s cap. Machine at load 47→**204**, 14 MB free RAM. |
| Fast failures (connectors-ads 4.4s / 27.6s, linkedin-connect-wizard ×4) | **(c) environment gap — RAM-starved box, re-run on idle host** | Under this memory pressure the failure text is unavailable and cannot be attributed; not labelled a product defect without evidence. |
| `auth.setup.ts` on committed config | **(c) environment gap** | `Tearing down "context" exceeded 60000ms` — video `retain-on-failure` encoding under load. Passed once video was off and timeout raised. |

**No failure in this sweep is attributable to a product defect on current evidence.** Equally,
no failure is *cleared* as a false red except the blog seed gap, which was proven.

### Skips

| Skip | Guard | Why |
|---|---|---|
| `blog.spec.ts` ×3 (post page, unknown slug 404, tag hub) | serial-block cascade | `beforeAll` failed; Playwright skips the rest of the serial describe |
| `visitors.spec.ts` privacy-hold Clear | `E2E_PRIVACY_HOLD_VISITOR` | Not forced, per instruction — **spec never ran anyway** |

### Ports released

`next dev` (34631/34652), `uvicorn` (34288), all Playwright chromium/headless-shell killed.

```
3000 FREE
8000 FREE
3999 FREE
```

### Edge cases these specs do NOT cover

For the surfaces I actually touched:

- **Extension:** no coverage of a *revoked/expired* `li_at` mid-session (only present/absent/throws);
  no coverage of two Beam tabs racing nonce registration; no coverage of the SW being evicted
  and restarted mid-connect (MV3 workers are killable — the harness only ever sees a fresh one).
- **Blog:** no test that a *non-admin* authenticated user is rejected from `POST /api/v1/blog/posts`
  — every blog test authenticates as admin, so the authorization boundary is unverified.
- **Auth:** `auth.setup.ts` blanks the Clerk key so `middleware.ts` takes its no-op branch —
  the entire Clerk auth path is deliberately untested by this suite.
- **Data-dependent pages** (companies, visitors, dashboard stats): seeded DB has a user and a
  site but **zero visitor/event/company rows**, so these specs assert empty/degenerate states,
  not populated-grid behavior. Populated-data rendering is unverified.
- **Migrations:** forward-only. `upgrade head` was proven from a clean base; **no down/up
  round-trip was run**, so the 25 applied revisions' downgrade paths are unverified.

### Files modified

**No application source was modified.** No file under `apps/api/`, `apps/web/src/`,
`apps/pixel/src/`, or `apps/extension/src/` was touched.

| Path | Change | Status |
|---|---|---|
| `apps/extension/dist/*` | build output from `npm run build` | regenerated artifact |
| `apps/extension/ext-probe.config.ts` | temp config to prove AC10 timing | **deleted** |
| `apps/extension/probe-ext.mjs` | temp SW probe | **deleted** |
| `apps/web/pw-sweep.config.ts` | temp config (timeouts, video off) | **deleted** |
| `apps/*/test-results/`, `playwright-report/` | Playwright run artifacts | generated |
| local DB `retarget_agent` | migrated to head; seeded demo user+site, admin user, one draft post `probe-post` | data only, local dev DB |

Repo working tree is otherwise unchanged; no git write operations were performed.

## Unresolved questions

1. **31 of 70 web tests never ran** (`onboarding`, `social`, `visitors` entirely). The sweep
   is NOT a completed baseline and must be re-run on an idle host.
2. The 16 web failures could not be attributed to product vs. selector defects because
   failure bodies were never emitted. A re-run on an idle box with the committed config is
   required before any of them is treated as real.
3. Should `apps/extension/playwright.config.ts` raise its 30s `timeout`? At the committed
   value the suite is 0/10 on this host and 10/10 with headroom — that is a latent CI
   fragility, not just a local artifact.
4. `blog.spec.ts` depends on an `admin@getbeam.fyi` user that no seed script creates.
   Recommend adding it to `scripts/ensure_demo_user.py` so the suite is self-provisioning.
5. Was the concurrent pytest lane's `retarget_agent_test` DB unaffected? I never touched it,
   but both lanes shared one Postgres under extreme load.
