---
name: context:all-tests
description: "Test runners, commands, and debugging gotchas — the tests group entrypoint/router"
keywords: tests, pytest, playwright, e2e, integration, unit, verify, flaky, coverage, debugging, CI
related: []
date: 21-07-26
---

# Beam - All Tests

Last updated: 18-08-26

Attach this file first when the task involves testing, verification, or test debugging.

This is the fast operator guide for the testing surface: which runner to use, what command to start with, how to quickly debug common failures, and which deeper file to read next.

---

## What This Covers

- test runner selection (pytest unit lane / pytest integration lane / Playwright e2e)
- quick commands
- fast debugging procedures + hard-won gotchas
- current testing gaps

## Read This When

- running tests after implementation
- deciding between test runners
- debugging failing tests or flaky e2e
- writing new tests (READ the Playwright rules below first for e2e)

## Quick Routing

| If you need... | Read next |
|---|---|
| docker-compose setup for integration tests | `TESTING.md` (repo root) |
| e2e spec inventory + auth setup | `apps/web/e2e/` (7 specs + `auth.setup.ts`), `apps/web/playwright.config.ts` |
| shared fixtures (test_client, test_db, env pinning) | `tests/conftest.py` |

## Quick Decision Guide

### Use pytest UNIT lane when

- the change is pure logic: services helpers, agents validators, prompt safety, scoring
- no DB or network needed — mocks/monkeypatch only
- fastest signal: ~1.5s for the whole lane

### Use pytest INTEGRATION lane when

- the change touches routers, DB models, auth flow, or the ASGI app end-to-end
- requires local PostgreSQL + Redis (`docker compose -f infra/docker-compose.yml up -d postgres redis`)
- full lane ~4 min; run the touched files first, full lane before closing

### Use Playwright when

- the behavior depends on real navigation, rendering, or dashboard flows
- needs the Next.js dev server; specs live in `apps/web/e2e/`

## Default Verification Order

1. run the narrowest existing automated test
2. unit/integration before browser tests
3. e2e only when the real UI is the thing being verified

## Commands

| Lane | Runner | Command |
|---|---|---|
| unit | pytest | `.venv/bin/python -m pytest tests/unit -m unit -q` |
| integration (all) | pytest | `.venv/bin/python -m pytest tests/ -m integration -q` |
| integration (one file) | pytest | `.venv/bin/python -m pytest tests/integration/test_ai_ask.py -q` |
| e2e | Playwright | `cd apps/web && npm run test:e2e` (`:ui` / `:headed` variants) |
| lint (web) | next lint | `cd apps/web && npm run lint` |

pytest config: `pyproject.toml` — `asyncio_mode=auto`, markers `unit` / `integration`.

## Debugging Quick Reference (learned the hard way — do not relearn)

**Backend/pytest:**
- `tests/conftest.py` pins `GEMINI_API_KEY=""` — the agentic `/ai/ask` loop fails fast to its single-shot fallback in tests; patch `apps.api.services.gemini_client._post_generate` (loop transport) or `apps.api.routers.ai.gemini_generate` (legacy seam) — patching only one path can leave real traffic untested
- `ASGITransport` (httpx) does NOT run ASGI lifespan — fixtures create tables themselves
- `is_bot("")` returns True — requests without a User-Agent get silently 204'd by ingest
- User model column is `hashed_password`, NOT `password_hash`
- All Python deps must be in root `requirements.txt` for CI — no ad-hoc pip installs
- `source .venv/bin/activate` fails in CI — `playwright.config.ts` uses a `process.env.CI` conditional
- Redis async GC prints "Event loop is closed" tracebacks at teardown — noise, not failure; check the pytest summary line
- Handlers passed to `gemini_agent_loop` share one AsyncSession: sequential only, never commit inside a tool handler
- **`which docker` LIES on this machine — never use it to decide whether the container runtime is
  available.** Docker Desktop runs, but the CLI is not on `PATH`; it lives at
  `/Applications/Docker.app/Contents/Resources/bin/docker`. Any agent shelling out to `docker` gets
  `command not found` and wrongly concludes the runtime is absent. Three consecutive PVL cycles of
  the roster-precision plan deferred the ENTIRE Hybrid lane on that false premise (07-08-26).
  **Correct detection — check the listening ports, not the CLI:**
  ```bash
  lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'   # infra-postgres-1 / infra-redis-1
  ```
  Consequence for planning: **"environment-blocked" / `needs-container` is NOT a valid known-gap
  category in this repo.** A Hybrid gate left unrun must name a specific, non-environmental blocker.
  Several backlog notes under `process/features/*/backlog/*deferred-gates*` and
  `*docker-verification*` still defer gates on the false premise — treat their environment claims as
  stale and re-check the ports before believing them.
  **Distinct failure mode — the daemon itself can be DOWN** (not just CLI-off-PATH): on 16-08-26
  `~/.docker/run/docker.sock` was missing and both listeners were genuinely absent all session;
  **second occurrence 18-08-26** — the socket vanished MID-RUN, killing `:5433`/`:6379` and all
  running containers simultaneously (took out an in-flight integration lane at ~10%). Restart is a
  user/GUI action, not something agents perform. The lsof port check distinguishes the two modes:
  ports listening = CLI-off-PATH only; ports absent = daemon actually down.
- **All pytest runs on this machine share ONE test DB** — `retarget_agent_test`, hardcoded at
  `tests/conftest.py:26`. Two CONCURRENT pytest processes race on SQLAlchemy `checkfirst`
  `CREATE TYPE`: both see the enum type absent, one creates it, the other raises
  `UniqueViolationError` on `pg_type_typname_nsp_index` (typically the `platform` enum from
  `apps/api/models/draft.py:41`). This is **NOT stale DB state** — read-only pg_type/pg_depend
  inspection at a quiet moment (18-08-26) verified the type absent with no dependents, and the
  conftest metadata-driven drop/create is correct and self-heals single-process. Sanctioned
  isolation for a peer-proof run = disposable Postgres **AND** disposable Redis, BOTH URLs pinned
  inline (PG-only is insufficient — the integration lane also needs `:6379`). Example command set:
  `process/features/campaigns-outreach/backlog/engage-p1-g5-rerun-owed_NOTE_18-08-26.md`.
- **A partial unique index consumed by `ON CONFLICT` must be declared in BOTH the migration AND the
  model's `__table_args__`, with a textually identical predicate** — because `create_all`-based test
  lanes (this repo's conftest) never run alembic. Migration-only index → the test DB lacks it →
  asyncpg `InvalidColumnReferenceError` (no arbiter inferable); when that insert sits behind a
  swallowing `except`, the result is a sweep that reports success while writing NOTHING (same silent
  no-op class as coop F-B and the icp_fit bulk write). engage-learning-agent Phase 1 shipped a shared
  `_DEDUP_PREDICATE` constant imported by both the model and the migration so the two predicate
  declarations cannot drift — reuse that pattern.
- Alembic offline `--sql` dry-run needs an EXPLICIT `<from-rev>:<to-rev>` range in this repo — the `upgrade head --sql` / `downgrade -1 --sql` shorthand fails partway through the chain because `b7d3e9f1a4c2_add_ad_connections.py` calls `sa.inspect(bind)`, unsupported against alembic's offline `MockConnection`; use e.g. `alembic upgrade d5b1f7c3a908:head --sql` scoped past that migration (confirmed at cadence-bot-flag EXECUTE, 26-07-26)

**Playwright rules (canonical — from repeated CI failures):**
1. NEVER `waitForTimeout()` + `isVisible()` — use `await expect(locator).toBeVisible({ timeout: 15_000 })` (auto-retry)
2. ALWAYS `.first()` when combining `.or()` with `toBeVisible()` (strict mode resolves to exactly 1 element)
3. Use specific selectors (`h2:has-text('Drafts')`) — bare `text=Draft` matches nav + heading + button
4. READ the actual component source before writing selectors — never assume rendered text
5. Stop the dev server port conflict before e2e runs

## Known Gaps

- `CAMPAIGN_PLANNER_TOOLS_ENABLED=true` path (planner tool loop) has no live-model test — validate before enabling in prod
- No automated test hits Gemini with a real key (deliberate — quota); real-key smoke is manual: ask `/ai/ask` a stats question, check `gemini_tool_call` in structlog
- e2e specs cover dashboard/blog/onboarding/social/visitors/companies — no e2e for billing or exports
- ClickHouse paths have no dedicated integration tests (events tested against the ingest API layer)
- **Privacy-hold Clear Hybrid e2e** (`apps/web/e2e/visitors.spec.ts` describe "Visitors — privacy hold clear") is written but `test.skip`-guarded on `E2E_PRIVACY_HOLD_VISITOR` until the shared **Clerk Playwright auth-harness** can seed an authenticated dashboard session with a `do_not_resolve=true` visitor. Backend proof is Fully-Automated: `tests/integration/test_privacy_hold_clear.py` (8). Stub: `process/features/visitors-identity/backlog/privacy-hold-clear-e2e-auth-harness_NOTE_09-08-26.md`.
