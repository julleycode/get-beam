---
name: report:engage-p1-g5-rerun-owed
description: "G5 uncontended full-integration-lane re-run owed for engage-learning-agent Phase 1 — two environmental kills (peer contention, Docker daemon death), zero phase-1 code failures; dual-disposable PG+Redis workaround with exact commands"
date: 18-08-26
feature: campaigns-outreach
metadata:
  node_type: memory
  type: report
  feature: campaigns-outreach
  phase: phase-1
---

# G5 Re-Run Owed — Phase 1 (Signal Acquisition) Uncontended Integration Lane

**Priority:** Medium — required before Phase 1 can be promoted `🧪 TESTING → ✅ VERIFIED`; does not block Phase 3a / Phase 2 entry (their gates depend on the Phase 1 exit gate, which is met).

**Problem:** G5 (full integration-lane regression, uncontended baseline) is the ONLY validate-contract gate row for Phase 1 not independently confirmed by EVL. It was attempted twice on 18-08-26 and killed both times for environmental reasons with **zero failures attributable to phase-1 code**:

1. **Attempt 1 — shared `:5433`:** 7F / 664P / 5S / 1E; every failure peer-owned (onboarding-canary in-flight edits + the documented TestLockSerialization artifact). Contended run = unusable as a baseline.
2. **Attempt 2 — own disposable Postgres:** 95 passed (~10% of lane), then the **Docker daemon died** (socket vanished; `:5433`, `:6379`, and `:55434` all dropped simultaneously). Second recorded daemon-down occurrence (first: 16-08-26); distinct from the CLI-off-PATH false alarm. No post-collapse container inspection was possible.

**Root cause of contention (attribution closed):** all pytest runs on this machine share the single `retarget_agent_test` DB (`tests/conftest.py:26`). Concurrent runs race on `checkfirst` `CREATE TYPE` → `UniqueViolationError` on `pg_type_typname_nsp_index` (typically the `platform` enum from `draft.py:41` — pre-existing, unchanged by phase 1). Pre-existing harness limitation, NOT phase-1. See EVL report `active/engage-learning-agent_17-08-26/phase-1-signal-acquisition-evl-iteration-001_REPORT_18-08-26.md`.

**Key finding — PG-only isolation is NOT sufficient:** the integration lane also needs Redis (`:6379` is shared). Sanctioned isolation = disposable Postgres **AND** disposable Redis, both URLs pinned inline.

## Fix: exact command set (dual-disposable workaround)

Run once the Docker daemon is restored (restart is a user/GUI action). Ensure no peer pytest run is in flight.

```bash
# 1. Spin up BOTH disposables on non-shared ports
docker run -d --name g5-pg -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=retarget_agent_test -p 55440:5432 postgres:16-alpine
docker run -d --name g5-redis -p 56380:6379 redis:7

# 2. Wait for PG readiness
until docker exec g5-pg pg_isready -U postgres -q; do sleep 1; done

# 3. Run the full integration lane with BOTH URLs pinned inline (never rely on .env — it points at Supabase PROD)
DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:55440/retarget_agent_test" \
REDIS_URL="redis://localhost:56380/0" \
CELERY_BROKER_URL="redis://localhost:56380/1" \
.venv/bin/python3.11 -m pytest tests/integration -m integration -q

# 4. Tear down
docker rm -f g5-pg g5-redis
```

(Adjust env var names to whatever `tests/conftest.py` actually reads if they have drifted — verify against `tests/conftest.py:26` before running. Docker CLI may need the full path `/Applications/Docker.app/Contents/Resources/bin/docker`.)

**Expected result:** full lane green (contended attempt showed 664P with only peer-owned failures; pre-phase-1 baseline was 663-664P). Any phase-1-attributable failure = open an EVL fix cycle against the phase-1 plan.

## Candidate addition for this re-run

**`attributed_visit` run-twice dedupe gate** — a known-gap carried out of Phase 1 EVL: there is no gate proving that processing the same attributed visit twice writes exactly one `engage_outcomes` row (the sweep has F3b idempotency coverage; the ingest-side `attributed_visit` producer does not). Adding a run-twice test for the ingest producer to this G5 re-run session would close both items in one container session.

## Done when

- [ ] Full integration lane run uncontended on dual disposables, result recorded
- [ ] Result appended to the phase-1 plan's Verification Evidence (or a new EVL iteration report if any fix cycle is needed)
- [ ] Optionally: `attributed_visit` run-twice dedupe gate added and green
- [ ] Umbrella Program Status Table promoted `🧪 TESTING → ✅ VERIFIED` for Phase 1 if green + user confirms
