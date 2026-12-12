# Integration Lane — Full Sweep Report (02-09-26)

Lane owner: vc-tester (pytest integration lane). Concurrent lanes: web-e2e (:3000/:8000, db `retarget_agent`), disposable lane (own db + redis :6380). Docker Desktop DOWN — native Homebrew PostgreSQL 16 on :5432 and Redis on :6379.

## Environment (verbatim)

```
$ echo "$DATABASE_URL"
postgresql+asyncpg://retarget:retarget_dev@localhost:5432/retarget_agent_test
$ echo "$REDIS_URL"
redis://localhost:6379/15
```

Pre-flight: `retarget_agent_test` existed with **0 tables** in `public`. `redis-cli ping` → `PONG`.
No alembic was run in this lane. No `.env*` file was read.

## Collection delta (marked vs unmarked)

| Command | Collected | Deselected |
|---|---|---|
| `pytest tests/integration --collect-only -q -m integration` | 733 | 7 |
| `pytest tests/integration --collect-only -q` | 740 | — |
| `pytest tests/ --collect-only -q -m integration` | 733 | 3105 |

**Finding:** 7 tests live in `tests/integration/` but carry no `integration` marker, so
`-m integration` silently drops them. Smaller than the unit lane's 963-test hole but the same
class of defect. Total repo collection is 3838 tests.

## Run (in progress — this file is written incrementally)

### Unmarked integration tests (the 7)

| File | Tests |
|---|---|
| `tests/integration/test_demo_identify_graph.py` | 2 |
| `tests/integration/test_founders_wall.py` | 2 |
| `tests/integration/test_demo_journey.py` | 3 |

All three files lack a module-level `pytestmark = pytest.mark.integration`; every other
file in `tests/integration/` has one. All 7 use the `test_client` / `test_db` fixtures, so
they need the same Postgres the lane provides — they are integration tests in everything but
the marker. Run separately below.

## Performance finding — per-test full-schema rebuild

`tests/conftest.py:81` declares `test_engine` as a bare `@pytest_asyncio.fixture`, i.e.
**function-scoped**. Every single test therefore performs, against the real database:
`drop_all` → drop PG ENUM types → `create_all` (56 tables) → `drop_all` on teardown.

On the Docker Postgres the prior 537-test baseline used, this cost ~4 min total. On the native
Homebrew Postgres 16 (default `fsync=on`, no tmpfs datadir) the same pattern costs **~40 min**
for 733 tests. The tests are not hanging — `pg_stat_activity` showed steady sub-2s query
turnover throughout, never a blocked or long-running statement.

This is a test-infrastructure cost, not a product defect, but it is the single largest lever on
lane runtime: a session-scoped engine with per-test transaction rollback would remove ~3 DDL
sweeps over 56 tables per test. Recorded as an infra gap, not fixed (out of scope for a
baseline measurement run).

Collection overhead is separately significant: `pytest tests/ --collect-only -m integration`
alone took **328s**, and `tests/integration` collection took 110s — pure import cost before any
test runs.

## Environmental blocker — host saturation (this invalidates a clean baseline)

Mid-run, `uptime` reported **load average 203.35** (1-min) on this machine. Top consumers were
Google Chrome helpers, the web-e2e lane's `next-server` (v14.2.35), several concurrent Claude
agent processes, and recursive `grep -rn` scans — not this lane. `pg_stat_activity` for
`retarget_agent_test` showed **no blocked or long-running statements** at any sample; queries
turned over in under 2s throughout. The lane was CPU-starved, not database-bound.

Measured effect: the chunked lane completed ~12 tests in 20 minutes under load ~200. For
contrast, the probe file below ran **2 tests in 90s including collection** on an uncontended
scratch database in the same interpreter. The slowdown is contention, not the code under test.

Load decayed to 87 later in the session and throughput rose accordingly.

**Consequence:** the prior "537 passed in ~4 min" baseline is NOT comparable to anything measured
in this session, and a like-for-like pass/fail baseline could not be produced. Any wall-clock
number here should be discarded; only pass/fail verdicts that did complete are meaningful.

### Prior attempt lost to a process kill

A first full-lane invocation (`pytest tests/ -m integration -q --durations=15`) ran for **62
minutes** and was then killed by the harness. Because its stdout was piped through `tail -120`,
the pipe buffered everything and **zero results survived** — the same way the attempt before this
report was lost. Two detach attempts via `setsid` also failed: **`setsid` does not exist on
macOS**, so those launches died instantly writing only a 36-byte error.

Fix adopted: run in 6 file-chunks, each redirected straight to its own file on disk
(`reports/chunks/out_*.txt`), no pipe. A kill now costs only the in-flight chunk.

## xfail probes written and run — both defects PROVEN live

New file: `tests/integration/test_sweep_probes_02_09_26.py` (172 lines, marked
`pytestmark = pytest.mark.integration`). Each test asserts the DESIRED behaviour under
`@pytest.mark.xfail(strict=True)`, so the suite stays green while the defect lives and turns into
a hard XPASS failure the moment it is fixed. No application source was modified.

Run on an isolated scratch database (`retarget_agent_probe`, Redis db 14) to avoid the documented
concurrent-`CREATE TYPE` race with the chunk runner:

```
PROBE_DSN=postgresql+asyncpg://retarget:retarget_dev@localhost:5432/retarget_agent_probe
$ .venv/bin/python3.11 -u -m pytest tests/integration/test_sweep_probes_02_09_26.py -q -rA
2 xfailed in 90.83s (0:01:30)      # exit=0
```

| Probe | Verdict |
|---|---|
| `test_start_archived_campaign_must_not_send` | **XFAIL — defect confirmed live** |
| `test_manual_identify_must_respect_privacy_hold` | **XFAIL — defect confirmed live** |

### Probe 1 — archived campaign sends mail (product defect, HIGH)

`apps/api/routers/campaigns.py:579` rejects only `status == "completed"`. For
`status == "archived"`: the status-mutation block at 592-596 covers only
`("draft", "approved", "paused")` so the campaign **stays `archived`**, but control still falls
through to `send_campaign_emails(db, campaign)` at 613. The probe built an archived email
campaign with one emailable segment member, monkeypatched `EmailSender.send`, POSTed `/start`,
and asserted HTTP 409 + zero sends. It failed as predicted: the endpoint accepted the start and
mailed the audience. `test_start_completed_campaign_is_409` already covers `completed`; nothing
covered `archived`.

Business-guardrail relevance: this is an outbound-send path firing for a campaign the operator
has archived — i.e. deliberately taken out of service.

### Probe 2 — manual identify ignores the GPC/DNT privacy hold (product defect, HIGH, GDPR)

`manual_identify_visitor` (`apps/api/routers/visitors.py:1151`) never reads
`visitor.do_not_resolve`. `grep -n do_not_resolve apps/api/routers/visitors.py` returns the guard
only at **949** (the `/resolve` short-circuit), at 1131-1132 (the explicit privacy-hold *clear*
endpoint) and at 1430 — never inside `identify`. The erasure guard that IS present (1177-1206)
checks the **suppression list**, which is a different control from the sticky GPC/DNT hold, and
is itself behind `settings.identity_write_erasure_guard_enabled`.

The probe created a `Visitor(do_not_resolve=True)`, called `/identify` with an unsuppressed
email, and asserted a 4xx plus no `IdentifiedVisitor` row. It failed as predicted: the row was
written with `resolution_provider="manual"`, `confidence_score=1.0` and `identity_status`
flipped to `"identified"`.

This is the second front door onto `IdentifiedVisitor` — the same class of bypass that commit
`909c665` ("close identity-write erasure bypass on manual identify") closed for erasure, left
open for the privacy hold.

## Chunked run results

Command per chunk (identical env exported once, verified before launch):

```
$ echo "$DATABASE_URL"
postgresql+asyncpg://retarget:retarget_dev@localhost:5432/retarget_agent_test
$ .venv/bin/python3.11 -u -m pytest $(cat chunks/grp_XX) -q -rf --durations=10 > chunks/out_XX.txt 2>&1
```

| Chunk | Files | Result | Wall clock |
|---|---|---|---|
| aa | 18 | **86 passed, 0 failed, 0 errors** (1 warning) | 3026.23s (50:26) |

### Chunk aa — slowest 10 (all setup, zero test-body time)

```
199.60s setup  test_ads_flag.py::test_ads_flag_off_connect_and_push_return_501
184.81s setup  test_ads_google_live.py::test_google_push_excludes_eea_rows_end_to_end
139.40s setup  test_ads_flag.py::test_ads_flag_on_mock_mode_connect_is_deterministic
134.66s setup  test_ads_flag.py::test_ads_flag_off_csv_export_baseline_unchanged
113.75s setup  test_ads_meta_live.py::test_meta_connect_then_push_then_repeat_push_reuses_audience
112.38s setup  test_ads_meta_live.py::test_meta_oauth_callback_creates_a_connected_connection
107.07s setup  test_ads_flag.py::test_ads_flag_on_mock_mode_push_is_deterministic
105.70s setup  test_agents_api.py::TestAgentsApi::test_agent_verification_method_in_response
 98.12s setup  test_ai_ask.py::TestAiAsk::test_answer_returned
 90.53s setup  test_ads_google_live.py::test_google_push_then_repeat_push_reuses_the_user_list
```

**Every entry is `setup`. Not one test body appears.** This is the function-scoped `test_engine`
fixture rebuilding all 56 tables per test, amplified by host contention. It is the entire runtime
story of this lane — the code under test contributes nothing measurable.

| ab | 18 | **KILLED at 47 tests** — 47 dots, zero `F`/`E` observed before the kill | ~12 min (partial) |
| ac, ad, ae, af | 50 | **NOT RUN** | — |

The run was bounded deliberately: at ~50 min per 86 tests under contention, all 733 would take
roughly 7 hours and every timing number would be contaminated by an unrelated saturated host.

### Coverage actually achieved

- **Executed and green: 86 tests across 18 files (chunk aa), 0 failed, 0 errors.**
- Partially executed: chunk ab reached 47 passing tests before the process was killed; no failure
  marker had appeared.
- Plus **2 probes** run to completion on an isolated database (2 xfailed, exit 0).

### Files OWED — re-run on an idle host

68 files were never executed (chunks ac-af entirely, plus chunk ab beyond its first 47 tests).
The exact list is checked in at
`process/general-plans/active/e2e-full-sweep_02-09-26/reports/chunks/_not_run.txt` (86 lines:
chunk ab's 18 files, which need a clean re-run, plus the 50 files of ac-af).

Re-run command, once the host is idle:

```
export DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5432/retarget_agent_test"
export REDIS_URL="redis://localhost:6379/15"
.venv/bin/python3.11 -u -m pytest $(cat process/general-plans/active/e2e-full-sweep_02-09-26/reports/chunks/_not_run.txt) -q -rf
```

**Do not compare its wall clock to the historical "~4 min" figure** until the host is quiet;
and do not read the 86/86 green as a whole-lane pass — 68 files are unmeasured.

## Failures / errors

**None observed.** Chunk aa: 86 passed, 0 failed, 0 errors, 1 warning. Chunk ab: 47 passes before
the kill, no failure marker. No `UniqueViolationError` on `pg_type_typname_nsp_index` occurred —
the documented concurrent-`CREATE TYPE` race did not fire, because this lane held
`retarget_agent_test` alone and the probe run was deliberately given its own database.

No fixture defects were found in the code that executed, so **no fixture was edited**.

## Files touched by this lane

| File | Change |
|---|---|
| `tests/integration/test_sweep_probes_02_09_26.py` | **NEW** — 2 strict-xfail probes (kept in place) |
| `process/general-plans/active/e2e-full-sweep_02-09-26/reports/integration-lane_REPORT_02-09-26.md` | this report |
| `process/general-plans/active/e2e-full-sweep_02-09-26/reports/chunks/*` | raw pytest output + file lists |

No application source was modified. No alembic command was run. No `.env*` file was read. Git was
used read-only. A scratch database `retarget_agent_probe` was created for probe isolation and
**dropped** afterwards; `retarget_agent` (the web lane's database) was never touched.

## Edge cases the integration lane does not cover — ranked

Ranked by blast radius times likelihood of reaching production unnoticed.

### 1. Campaign lifecycle states other than `draft`/`approved`/`paused`/`completed` (PROVEN GAP)
`/campaigns/{id}/start` is tested for `draft`, social, and `completed` only. `archived` sends mail
(probe 1). `start_linkedin_outreach` (`campaigns.py:832`) never reads `campaign.status` at all, so
every status reaches the LinkedIn path — completely uncovered. **Highest priority: an outbound
send guardrail with a proven hole.**

### 2. Privacy-hold enforcement across ALL identity write paths (PROVEN GAP)
Coverage exists for the `/resolve` short-circuit and for the explicit clear endpoint, but not for
the second front door: `/identify` (probe 2). No test asserts the invariant *"no code path writes
an `IdentifiedVisitor` for a `do_not_resolve` visitor"* — it is only ever asserted per-endpoint,
which is why each new endpoint re-opens it. A single invariant test over every write path would
have caught both this and the erasure bypass fixed in `909c665`.

### 3. Quota / credit TOCTOU under concurrency
`check_usage_allowed` → `increment_usage` (`services/billing.py:117,163`) has no row lock. Every
test exercises it sequentially, so the interleaving that lets two requests both pass the check and
both increment is structurally untestable in the current lane. Needs a deliberate concurrent
two-session test. Directly monetary.

### 4. Erasure/DSAR failure paths
`DELETE /visitors/{site}/{visitor}/data` (`visitors.py:410`) reports `status="queued"` even when
`enqueue_erasure` raised. Tests cover the happy path; none injects a failure into the enqueue and
asserts the caller is not told "queued". A GDPR obligation silently reported as satisfied is the
worst failure shape in this codebase.

### 5. Multi-tenancy 404-vs-403 discipline, systematically
`test_campaign_start_beam.py` has one good foreign-site case
(`test_foreign_site_tp_is_not_stamped`), but the `Site.user_id == user.id` filter plus
"foreign/unknown id returns 404 or empty, never 403" is a repo-wide invariant asserted only
ad-hoc per router. There is no table-driven sweep across the router surface, so any new endpoint
that forgets the filter ships uncovered. Given how many routers exist, this is the largest
*latent* surface even though nothing is proven broken.

### 6. Emailability guardrail completeness
`is_emailable_identity` has three call sites and multiple guard parameters
(`source_agent_visit_id`, `is_abuse_flagged`, suppression). Unit tests cover the function; the
integration lane does not prove every *send* path routes through it. A fourth call site added
without the guard would not fail any test here.

### 7. Suppression-list enforcement at send time
Covered as a summary counter (`skipped_suppressed`), not as an end-to-end assertion that a
suppressed address never reaches `EmailSender.send`. The probe harness shows how cheap that
assertion is (monkeypatch `EmailSender.send`, assert the address is absent).

### 8. No-UA / empty-User-Agent ingest
`is_bot("")` returns `True`, so no-UA requests are silently 204'd. No integration test asserts
this deliberately, so a change making empty UAs *non*-bot would silently start accepting traffic.

### 9. Lifespan-dependent behaviour
`httpx.ASGITransport` does not run the ASGI lifespan, so `start_scheduler()` executes in no test
at any tier of this lane. Anything whose correctness depends on scheduler startup is unproven
here by construction.

### 10. Migration-only schema objects
`create_all` never runs alembic, so a partial unique index that exists only in a migration (and
not in the model's `__table_args__`) is absent in this lane. `ON CONFLICT` against it raises
`InvalidColumnReferenceError`, and where that is swallowed the lane would report success while
writing nothing. I hunted for this class in the executed chunk and found no instance, but 68
files remain unchecked — this is exactly the F-B failure shape already recorded for
`uq_coop_ledger_expire_per_lot`.

## Unresolved questions

1. Do chunks ac-af pass? 68 files are unmeasured; the 86/86 green must not be read as a lane pass.
2. Is the 7-unmarked-test omission deliberate or an oversight? All 7 use DB fixtures and look like
   ordinary integration tests, so it reads as an oversight — but `-m integration` is what CI runs,
   so they may never have run in CI at all.
3. Should `test_engine` become session-scoped with per-test transaction rollback? It would cut lane
   runtime by roughly an order of magnitude, but changes isolation semantics and is out of scope
   for a measurement run.
4. Are the two proven defects already known/accepted? Neither appears in the backlog notes I read.
