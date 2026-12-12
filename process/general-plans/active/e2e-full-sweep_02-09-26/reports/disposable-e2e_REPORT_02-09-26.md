# Disposable e2e Lane — Baseline Sweep Report

Date: 02-09-26 | Lane: `tests/e2e_disposable/` | Gates DE-1 … DE-21
Status: IN PROGRESS (written incrementally)

## 0. Environment — native services, NOT throwaway containers

Docker Desktop is DOWN and cannot be started, so `scripts/e2e-disposable.sh` (which
creates `postgres:16-alpine` + `redis:7-alpine` containers on ephemeral ports) could
not run. Isolation was reproduced on native binaries.

### BLOCKER encountered and worked around

The task brief directed me to create `retarget_e2e_disposable` on the native
PostgreSQL at **localhost:5432**. The lane's OWN safety guard forbids this:

`tests/e2e_disposable/conftest.py:35`
```
BANNED_PORTS = {5432, 5433, 6543}
```
with `assert_disposable_dsn()` raising
`REFUSING disposable lane: port 5432 is reserved (native PG / shared dev DB / Supabase pooler)`.

Port 5432 is banned *precisely because* it is the natively-installed Postgres — the
lane DROPs and rebuilds `SCHEMA public`, so pointing it at a shared server is exactly
what the guard exists to stop. I did NOT edit the guard.

**Resolution:** provisioned my own throwaway PostgreSQL 16 *cluster* (not just a
database) via `initdb` into `/tmp/claude-e2e-pgdata-5434`, running on **port 5434**
with `fsync=off full_page_writes=off` — the same flags the container script passes.
This is a closer analog to the disposable container than a database on the shared
5432 server would have been, and it satisfies the guard.

### DSNs used

```
DATABASE_URL="postgresql+asyncpg://retarget@localhost:5434/retarget_e2e_disposable"
REDIS_URL="redis://localhost:6380/0"
E2E_DISPOSABLE=1
APP_ENV=test
```

Env vars replicated from `scripts/e2e-disposable.sh:110-117` (`DATABASE_URL`,
`REDIS_URL`, `E2E_DISPOSABLE=1`). `APP_ENV=test` additionally matches what the lane
conftest pins for its own alembic subprocesses (`conftest.py:96`).

Ports bound by me: **5434** (PG), **6380** (Redis). Not bound: 3000, 3999, 8000,
8788, 5432, 5433, 6379.

## 1. Alembic build from EMPTY database

`echo "$DATABASE_URL"` immediately before the call:
```
PINNED DSN: postgresql+asyncpg://retarget@localhost:5434/retarget_e2e_disposable
```
Pre-state verified empty: `select count(*) from information_schema.tables where
table_schema='public'` -> **0**.

Command: `.venv/bin/python3.11 -m alembic -c apps/api/alembic.ini upgrade head`

| Result | Value |
|---|---|
| Head reached | **`a2d5f9c31e07`** (`add team_members`) |
| Wall time, empty -> head | **127 s** |
| Tables created | **57** |
| Heads count | 1 (no branching) |

`alembic_version.version_num` = `a2d5f9c31e07`, matching file-derived
`alembic heads` output `a2d5f9c31e07 (head)`.

**Context-doc drift (FINDING, low severity):** `process/context/all-context.md`
records the local head as `c5a91f3e07d4` (engage phase 1). The live chain is two
revisions further along: `c5a91f3e07d4 -> a2d5f9c31e07 (add team_members)`. The
doc's own instruction to "always re-derive with `alembic heads`" is the correct
guidance; the written hash is stale.

## 2. `uq_coop_ledger_expire_per_lot` — the load-bearing index

**EXISTS after `upgrade head`.** Verbatim from `pg_indexes`:
```sql
CREATE UNIQUE INDEX uq_coop_ledger_expire_per_lot
  ON public.identity_credit_ledger USING btree (lot_id)
  WHERE ((entry_type)::text = 'EXPIRE'::text)
```

### Model-vs-migration predicate comparison — NO DRIFT

`apps/api/migrations/versions/b7e4d21a9c58_add_coop_expire_unique.py:41-47`
```python
op.create_index(
    "uq_coop_ledger_expire_per_lot",
    "identity_credit_ledger",
    ["lot_id"],
    unique=True,
    postgresql_where=sa.text("entry_type = 'EXPIRE'"),
)
```

`apps/api/models/identity_coop.py:140-145`
```python
Index(
    "uq_coop_ledger_expire_per_lot",
    "lot_id",
    unique=True,
    postgresql_where=text("entry_type = 'EXPIRE'"),
),
```

Index name, column list, uniqueness, and predicate text are **byte-identical**.
The model comment at `identity_coop.py:138-139` states the mirror is deliberate
"because the integration schema is built by `Base.metadata.create_all`, never
alembic" — i.e. the specific silent-no-op hazard this lane exists to catch has
already been closed at the source for THIS index, and the lane now confirms the
migration tier independently.

## 3. Live down/up round-trip — last 3 revisions

DSN echoed before each call (identical string both times):
```
PINNED DSN (before downgrade):   postgresql+asyncpg://retarget@localhost:5434/retarget_e2e_disposable
PINNED DSN (before re-upgrade):  postgresql+asyncpg://retarget@localhost:5434/retarget_e2e_disposable
```

Revisions exercised, in order:
```
downgrade  a2d5f9c31e07 -> c5a91f3e07d4   (add team_members)
           c5a91f3e07d4 -> b7e4d21a9c58   (engage_outcomes + drafts.platform_comment_id/site_id)
           b7e4d21a9c58 -> a8c2f47e91b6   (uq_coop_ledger_expire_per_lot partial unique index)
upgrade    a8c2f47e91b6 -> b7e4d21a9c58 -> c5a91f3e07d4 -> a2d5f9c31e07
```

Outcome: **CLEAN both directions.** Non-vacuous evidence — the index-count probe
went `1 -> 0` after downgrade and `0 -> 1` after re-upgrade, so the round-trip
genuinely exercised the DDL rather than no-opping. Final `alembic_version` back to
`a2d5f9c31e07`.

## 4. Collection check (`--collect-only`)

`pyproject.toml` sets `addopts = "--ignore=tests/e2e_disposable"` and registers a
`disposable` marker. I checked whether either silently deselects tests (the
sibling lane's `-m unit` dropped 963 tests this way).

| Mode | Command suffix | Collected |
|---|---|---|
| A — default addopts | `tests/e2e_disposable --collect-only -q` | **42** |
| B — addopts cleared | `... -o addopts=""` | **42** |
| C — cleared + marker | `... -o addopts="" -m disposable` | **42** |

**No silent deselection.** Two things worth stating plainly:
- The `--ignore` in `addopts` does NOT suppress an explicitly-named path argument —
  pytest honours the explicit arg. So `pytest tests/e2e_disposable` works as-is; the
  `--ignore` only keeps the lane out of a bare `pytest` / `pytest tests` run.
- `-m disposable` deselects nothing because all 8 modules carry
  `pytestmark = pytest.mark.disposable`. The marker is redundant with the path
  selector but harmless.

Collection alone costs 18–36 s (heavy import graph via `apps.api.main`).

## 5. Lane run — results

Command:
```
.venv/bin/python3.11 -m pytest tests/e2e_disposable -q -p no:randomly
```

```
1 failed, 41 passed in 2880.10s (0:48:00)
```

**42/42 collected, 41 passed, 1 failed, 0 skipped, 0 errors.**

### Per-gate results DE-1 … DE-21

Gates map to `test_de*` functions; several gates have multiple test functions.
DE-1 has no `test_de1_*` function — it is the session-scoped `disposable_schema`
fixture itself (DROP SCHEMA -> `alembic upgrade head`), which every other test
depends on, so it is proven by the 41 passes.

| Gate | Result | Evidence |
|---|---|---|
| DE-1 schema built by real alembic (not `create_all`) | PASS | `disposable_schema` session fixture; head `a2d5f9c31e07`, 57 tables (§1) |
| DE-2 coop indexes exist after upgrade | PASS | `test_de2_coop_indexes_exist_after_alembic_upgrade` |
| DE-2 expire-unique rejects duplicate (behavioural) | PASS | `test_de2_expire_unique_rejects_duplicate_behaviourally` |
| DE-2 accrued site+email rejects duplicate | PASS | `test_de2_accrued_site_email_rejects_duplicate_behaviourally` |
| DE-3 coop job registered with correct trigger | PASS | `test_de3_coop_job_registered_with_correct_trigger` |
| DE-4 boot-off registers no coop job | PASS | `test_de4_boot_off_registers_no_coop_job` |
| DE-5 scheduler writes EXPIRE row | PASS | `test_de5_scheduler_writes_expire_row` |
| DE-5b runtime flip-off writes nothing | PASS | `test_de5b_runtime_flip_off_writes_nothing` |
| DE-6 lock acquisition observed from 3rd connection | PASS | `test_de6_lock_acquisition_observed_from_a_third_connection` |
| DE-7 lock free after a real sweep | PASS | `test_de7_lock_is_free_after_a_real_sweep` |
| DE-8 lot expires even after site opts out | PASS | `test_de8_lot_expires_even_after_site_opts_out` |
| DE-8 opted-out site refuses new accrual | PASS | `test_de8_opted_out_site_refuses_new_accrual` |
| DE-8 opted-in site does accrue (anti-vacuity) | PASS | `test_de8_opted_in_site_does_accrue` |
| DE-9 two processes: one winner, no dup rows | PASS | `test_de9_two_processes_one_winner_and_no_duplicate_rows` |
| DE-10 two-process accrual race collapses to one row | PASS | `test_de10_two_process_accrual_race_collapses_to_one_row` |
| DE-11 migration aborts cleanly on violating rows | PASS | `test_de11_migration_aborts_cleanly_on_violating_rows` |
| DE-12 populated-but-valid DB migrates cleanly | PASS | `test_de12_populated_but_valid_db_migrates_cleanly` |
| DE-13 boundary `expires_at == now()` | PASS | `test_de13_boundary_expires_at_equals_now` |
| DE-14 mid-run crash durable + resumes | PASS | `test_de14_mid_run_crash_is_durable_and_resumes` |
| DE-15 aborted transaction still releases lock | PASS | `test_de15_aborted_transaction_still_releases_lock` |
| DE-16a orphan guard blocks EXPIRE when EXISTS false | PASS | `test_de16a_orphan_guard_blocks_expire_when_exists_is_false` |
| DE-16b site row deleted mid-sweep does not raise | PASS | `test_de16b_site_row_deleted_mid_sweep_does_not_raise` |
| DE-17 delete+recreate same site_id -> zero balance | PASS | `test_de17_site_delete_then_recreate_same_site_id_has_zero_balance` |
| **DE-18 sweep round-trips/commits at scale** | **FAIL** | wall-clock assertion; see §6 |
| DE-19 helper refuses non-local/unparseable DSN | PASS | `test_de19_helper_refuses_non_local_or_unparseable_dsn` |
| DE-19 `--allow-remote` is the deliberate override | PASS | `test_de19_allow_remote_is_the_deliberate_override` |
| DE-20 teardown after a failing command | PASS | `test_de20_teardown_after_a_failing_command` |
| DE-20 teardown after SIGINT | PASS | `test_de20_teardown_after_sigint` (see §6 note — slow, Docker-blocked path) |
| DE-21 guard refuses shared and remote targets | PASS | `test_de21_guard_refuses_shared_and_remote_targets` |
| DE-21 guard accepts an ephemeral local port | PASS | `test_de21_guard_accepts_an_ephemeral_local_port` |
| DE-21 direct pytest vs shared dev DB hard-fails at setup | PASS | `test_de21_direct_pytest_against_the_shared_dev_db_hard_fails_at_setup` |

## 6. The one failure — DE-18

```
FAILED tests/e2e_disposable/test_scale_sweep.py::test_de18_sweep_round_trips_and_commits_at_scale
E  AssertionError: sweep took 274.2s at n=10000 — far outside the recorded
   observation ceiling; investigate before treating this as environmental
E  assert 274.2334889579997 < 120.0
```
Captured stdout:
```
DE-18 n=10000 written=10000 round_trips=20003 commits=10000 wall_clock=274.2s
max_connection_hold=274.2s (one session throughout)
```

### Verdict: HARNESS/ENVIRONMENT LIMIT — not a product defect

The test's own two HARD GATES both PASSED. Only the assertion the test itself
labels `# OBSERVATIONS ONLY — recorded, deliberately generous, not the gate`
failed:

| Assertion | Class | Observed | Ceiling | Result |
|---|---|---|---|---|
| `written == N` | hard | 10000 | 10000 | PASS |
| `round_trips <= 2N+10` | HARD GATE | 20003 | 20010 | PASS |
| `commits <= N+5` | HARD GATE | 10000 | 10005 | PASS |
| `elapsed < 120.0` | observation only | 274.2 s | 120.0 s | **FAIL** |

Attribution for the 2.3x overshoot:
1. **Native PG on real disk, not container tmpfs.** `scripts/e2e-disposable.sh:93`
   mounts `--tmpfs /var/lib/postgresql/data`. My cluster writes to `/tmp` on the
   real filesystem. With 10,000 separate commits this is the dominant term, and it
   is exactly the difference the container was providing. I did match the script's
   `fsync=off full_page_writes=off`.
2. **Concurrent lane contention.** The integration lane (`pytest tests/ -m
   integration`) was confirmed running on the same host throughout (pid 20784).
   The 120 s ceiling was recorded on an otherwise-idle machine.

I did NOT edit the test or the ceiling. Re-run under real containers on an idle
host before treating 274 s as a regression.

### Related finding (weak assertion, MEDIUM) — the DE-18 ceilings are toothless

`COMMIT_CEILING = N + 5` and `ROUND_TRIP_CEILING = 2*N + 10`. The measured values
were `commits=10000` and `round_trips=20003` — i.e. **exactly one commit and two
round-trips per lot**. The ceilings are set just above per-lot behaviour, so they
can only fire if the sweep degrades to *more* than one commit per lot. The stated
intent (`test_scale_sweep.py:39` "a per-lot round-trip was added to the loop") is
NOT what the assertion enforces — a per-lot round-trip is precisely what is
already happening and passing.

This matters because the 274 s wall clock is a *direct consequence* of 10,000
individual commits (~27 ms each). The gate that would have caught the real
scaling characteristic is calibrated to permit it, and only the "observation only"
assertion — the one explicitly documented as not-the-gate — actually noticed.
Recommend: re-derive the ceilings from the intended batched design (e.g. a
constant or `N/batch_size`), not from observed per-lot behaviour.

### Note on DE-20 SIGINT (passed, but slowly)

`test_de20_teardown_after_sigint` spawned `scripts/e2e-disposable.sh teardownint`,
which blocked for ~2 minutes inside the `docker info` daemon probe
(`e2e-disposable.sh:55`) before the script's own abort path fired. The test still
PASSED — the script's `ABORT: docker CLI found ... but the DAEMON is not
responding` branch is correct and the trap fired — but with the daemon down the
probe is slow rather than fast-failing. Minor: `docker info` has no timeout.

## 7. Files touched

**Zero repository files modified.** No edits to `apps/api/`, `tests/`, or
`scripts/`. Read-only git throughout (no commit/stash/rebase/checkout/reset).

Files created, all outside the repo tree except the report:
- `/tmp/claude-e2e-pgdata-5434/` (throwaway PG cluster — removed at teardown)
- `/tmp/claude-pg-5434.log`, `/tmp/claude-initdb.log`, `/tmp/claude-redis-6380.log`
- this report

## 8. Edge cases this lane does NOT cover (ranked)

### Rank 1 — schema-applied != feature-enabled: every flag whose ON path is unproven here

The lane applies the FULL migration chain to head `a2d5f9c31e07`, so every table,
column, and index in the repo now exists in a real DB. That proves **schema**, not
**behaviour**. `identity_coop_enabled` is the ONLY feature flag this lane drives
through its ON path (`test_lifespan_scheduler.py`, 4 references;
`test_expiry_index_guard.py`; `_replica_child.py`).

Measured — every one of these has **zero** references anywhere in
`tests/e2e_disposable/`, so this lane leaves each flag's ON path entirely unproven
despite its schema now being live:

| Flag | Default | ON path proven by this lane? |
|---|---|---|
| `identity_coop_enabled` | OFF | **YES** — the lane's whole subject |
| `ip_org_lookup_enabled` (+ 3 sibling ip-org flags) | OFF | no |
| `agent_detection_enabled` | OFF | no |
| `company_graph_enabled` | OFF | no |
| `identity_signals_enabled` | OFF | no |
| `site_ingest_limit_enabled` | OFF | no |
| `ingest_velocity_enabled` | OFF | no |
| `cadence_bot_flag_enabled` | OFF | no |
| `candidate_outreach_enabled` | OFF | no |
| `ad_audiences_enabled` | OFF | no |
| `agent_gateway_enabled` | OFF | no |
| `icp_fit_enabled` | OFF | no |
| `campaign_benchmark_enabled` | OFF | no |
| `engage_outcome_capture_enabled` | OFF | no |
| `location_reveal_enabled` | OFF | no |
| `roster_precision_enabled` | OFF | no |

This is the exact class that has bitten the repo repeatedly (`icp_fit` silent
no-op survived 4 PVL cycles + 2 EVL passes on flag-OFF evidence; ip-org G8/G10).
A green run of this lane says **nothing** about any of the 15 flags above.

### Rank 2 — Phase 2b SPEND path is not exercised
The lane covers ACCRUE and EXPIRE. `SPEND` (the `check_usage_allowed` credit read
and `increment_usage` write) is planned but unbuilt, so the `spendable_balance`
window is only ever proven with ACCRUE/EXPIRE pairs. The lot-symmetric stamping
rule is asserted for EXPIRE only.

### Rank 3 — DE-18's per-lot commit pattern is permitted, not challenged
See §6. The scaling gate cannot detect the per-lot commit design it was written to
guard, and the only assertion that noticed the 274 s consequence is explicitly
documented as non-gating.

### Rank 4 — no container, so container-specific behaviour is unproven
Running on a native cluster rather than `postgres:16-alpine` means: the tmpfs data
directory, the alpine PG build, the container's `--rm` teardown, and the
script's own port-allocation/ceiling logic (`free_port`, the 2-lane cap) were not
exercised end-to-end. DE-19/DE-20 test the script's *guard* branches, which fire
before any container is created — they passed here precisely because the daemon
was down, i.e. they proved the abort path, not the happy path.

### Rank 5 — prod parity of the DB itself
Native PostgreSQL 16 with `--locale=C`, `--encoding=UTF8`, trust auth, `fsync=off`.
Production is Supabase (pooled, different locale/collation, real fsync). Collation
-dependent ordering and pooler-specific connection behaviour are unproven.

### Rank 6 — single-node concurrency only
DE-9/DE-10/DE-6 prove two *processes* against one PG. Multi-instance Railway
deployment behaviour under the advisory lock across separate hosts is inferred,
not measured.

## 9. Teardown — confirmed

```
DROP DATABASE retarget_e2e_disposable        -> executed
pg_ctl -D /tmp/claude-e2e-pgdata-5434 stop   -> server stopped
rm -rf /tmp/claude-e2e-pgdata-5434           -> removed
redis-cli -p 6380 shutdown nosave            -> executed
```
(Verification output recorded in §10 below.)

## 10. Teardown verification output

```
DROP DATABASE
waiting for server to shut down.... done / server stopped
psql -p 5434 -> connection refused          (cluster gone)
redis-cli -p 6380 ping -> connection refused (redis gone)
ls /tmp/claude-e2e-pgdata-5434 -> No such file or directory
```
Shared services confirmed untouched after teardown:
```
redis-cli -p 6379 ping                                        -> PONG
psql -p 5432 count(retarget_agent, retarget_agent_test)       -> 2
```
Both sibling-lane databases still present; shared Redis still up.

## 11. What native services do and do not change about this evidence

**Unchanged (evidence is as strong as the container run):**
- The alembic chain ran for real from an EMPTY schema to head — the lane's primary
  purpose. `Base.metadata.create_all` was never used.
- `uq_coop_ledger_expire_per_lot` existence and predicate. The `ON CONFLICT
  (lot_id) WHERE entry_type = 'EXPIRE'` arbiter can be inferred; the silent-no-op
  failure mode is ruled out at head, and DE-2's behavioural duplicate-rejection
  test proves it functionally rather than by mere presence.
- Real ASGI lifespan / `start_scheduler()` execution (DE-3/DE-4/DE-5/DE-5b).
- Two-process concurrency and advisory-lock behaviour (DE-6/DE-7/DE-9/DE-10).
- Down/up migration round-trip.

**Weakened:**
- Timing-sensitive DE-18 — no tmpfs, and a concurrent lane on the same host. Its
  wall-clock observation is not comparable to the recorded ceiling.
- Container lifecycle itself (image, tmpfs, `--rm` teardown, port allocation)
  untested; DE-19/DE-20 exercised only the pre-container abort branches.
- Postgres build/locale/auth differ from both the alpine image and prod Supabase.

**Not compromised:** isolation. A dedicated single-use cluster on port 5434 is at
least as isolated as a container — nothing shared with `retarget_agent`,
`retarget_agent_test`, Redis :6379, or Supabase, and the lane's own `_dsn_guard`
independently enforced this at session start.

---
**Status:** DONE_WITH_CONCERNS
**Summary:** 42 collected / 41 passed / 1 failed / 0 skipped in 48:00. Alembic
built EMPTY -> head `a2d5f9c31e07` in 127 s (57 tables, single head);
`uq_coop_ledger_expire_per_lot` EXISTS with predicate byte-identical to the model;
down/up round-trip of the last 3 revisions clean and non-vacuous (index 1->0->1).
Sole failure DE-18 is a wall-clock assertion the test itself marks
"observations only" — both its HARD GATES passed.
**Concerns/Blockers:**
1. Ran on a native throwaway PG cluster (port 5434) + native Redis (6380), NOT
   containers — Docker daemon is down. The brief's port 5432 is *banned by the
   lane's own guard*; I did not weaken the guard.
2. DE-18 FAIL (274.2 s vs 120 s) — attributed to no-tmpfs + concurrent lane, not a
   product defect. Needs a container re-run on an idle host to confirm.
3. **DE-18 ceilings are toothless** (`COMMIT_CEILING = N+5` vs measured
   `commits = 10000` at `N = 10000`) — the gate permits exactly the per-lot commit
   pattern it was written to detect. Genuine test defect.
4. Context-doc drift: `all-context.md` records head `c5a91f3e07d4`; live head is
   `a2d5f9c31e07`.
5. 15 feature flags now have their schema live but their ON path unproven by any
   tier of this lane (§8 Rank 1).
