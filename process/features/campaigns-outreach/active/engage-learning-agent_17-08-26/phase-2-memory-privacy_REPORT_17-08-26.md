---
phase: phase-2-memory-privacy
date: 2026-12-24
status: COMPLETE_WITH_GAPS
feature: campaigns-outreach
plan: process/features/campaigns-outreach/active/engage-learning-agent_17-08-26/phase-2-memory-privacy_PLAN_17-08-26.md
---

# Phase 2 — Memory and Privacy — EXECUTE report

**TL;DR:** Steps A-F are built and every gate that can run here is green, flags OFF and ON.
Flags default OFF. Open: the four accepted gaps (KG-1..4), no owner-facing switch for the
new consent, no independent review, and no live X traffic.

## What Was Done

- **Schema** (`a7d3f9c15e28` on head `c5e0f2b8d163`): two tables, three columns, RLS on both
  tables, and both new targets added to in-flight erasure requests.
- **Memory:** `services/engage_memory.py` is the only writer of contact memory.
- **Erasure:** memory rows are deleted, `engage_outcomes.contact_bidx` is set NULL, across
  tenants, by handle or email key.
- **Track record:** `GET /api/v1/engagement/{site_id}/track-record` and a dashboard panel.
- **Benchmark:** weekly pool of consenting sites, minimum five sites.

## What Was Skipped or Deferred

Backlog stubs in `process/features/campaigns-outreach/backlog/`:

- `engage-memory-handle-rename-drift_NOTE_17-08-26.md` (KG-1)
- `engage-track-record-segment-dimension_NOTE_17-08-26.md` (KG-2)
- `engage-linkedin-social-key-erasure_NOTE_17-08-26.md` (KG-3)
- `engage-track-record-e2e-auth-harness_NOTE_17-08-26.md` (KG-4)

Not in the plan's touchpoints, so not built: an API field or UI switch for
`sites.engage_learning_contribution_enabled`. Until one exists no site can opt in, and the
benchmark job writes nothing even with its flag ON.

## Test Gate Outcomes

| Gate | Result |
|---|---|
| Phase 2 integration files (F4-F9, F11) | 29 passed; features switched ON per test |
| Full integration suite, flags OFF | 768 passed, 5 skipped, 0 failed |
| Full integration suite, all engage flags ON (run with Phase 3a code present) | 773 passed, 0 skipped, 0 failed |
| Full unit suite, flags OFF and ON | 3254 passed, 2 skipped, 1 failed in each |
| Migration up, down, up with seeded erasure requests | Clean; pending/processing extended, done untouched |
| Model vs migration drift | No engage-related differences |
| Web | vitest 231 passed; lint clean; tsc 1 error |

- **The unit failure** is `test_provider_dns_permanent_error.py::...test_real_nxdomain_chain...`.
  It needs real DNS and this sandbox's proxy answers 403. It failed the same way before any edit.
- **The tsc error** is in `sitemap-entries.test.ts`, which this phase does not touch.
- `test_paid_x402.py` fails when the unit lane can reach a live Redis (rate limit state). The
  lane was run with Redis unreachable, as in CI.
- **Tests shown to fail when the code is broken:** removing the widened guard, the
  `engage_outcomes` branch, or the erased-contact check each turned the matching tests red.

## Plan Deviations

1. **Producers rerouted.** The plan names no caller for `record_engage_outcome()`, so memory
   would never have been written. The reply sweep, metrics poller and ingest attribution
   now call it. It returns whether the outcome row was written, not whether memory was.
2. **Erased contacts are never keyed again.** Without this the next poll of an old reply would
   restore the key erasure had removed. Past erasure requests are read as the block list.
3. **Extra erasure route for outcomes.** `engage_outcomes` has no email key, so the sweep also
   looks up handle keys through memory rows matching the email.
4. **Extra suppression scope.** `do_not_process` blocks memory as well as the two named scopes.
5. **`contact_bidx` is gated by `engage_memory_enabled`.** C5 gates the outcome row by the
   capture flag only; the row still is, but its person-derived key is not stored while
   memory is OFF. With memory OFF the panel therefore shows counts but no rate.
6. **Site deletion clears `contact_bidx`** (`routers/sites.py`, outside the touchpoints),
   because outcome rows outlive the site.
7. **Benchmark timing.** It publishes only completed weeks and never revises them. The job
   polls every 6 hours, so a restart cannot make it miss a week.
8. **RLS** on both new tables, following `e8c4a1b67d02`, which postdates the plan.
9. **Existing tests updated** for four erasure targets, the sixth RETURNING column, 29/25
   scheduler jobs, and the Phase 1 tests that asserted `contact_bidx` was absent.

## Test Infra Gaps Found

- No Clerk Playwright harness, so the panel has never been rendered in a browser.
- `npm ci` fails with this npm version: `apps/web/package-lock.json` is out of sync. Installed
  without touching the lock file.

## Known Limits

- "Contact" is the author of the post Beam replied to. A reply back or visit may come from
  someone else in the thread.
- Memory is stored only for contacts who match exactly one identified visitor on that site.
- **Seen in passing:** `agent_leads` and `agent_tool_calls` have no RLS after a full migration
  run. `c5e0f2b8d163` created them after the RLS migration. Not fixed here.

## Review Fixes (24-12-26, branch `engage-learning-fixes`)

- **Erase by email (high).** Handle keys found through memory are now saved on the erasure
  request in the same transaction as the deletes. Before, the next poll minted the key again.
  The two engage targets now run even if the request's stored target list lacks them.
- **Benchmark floor** counts distinct site owners. `contributing_site_count` still counts sites.
- **Handle encryption.** `encrypt_pii` returns plaintext when its key is missing or malformed.
  Memory now writes nothing in that case; other callers are unchanged.
- **Reply-body test** now runs the real sweep with a body and checks every table and the logs.
- **GIN index** on `erasure_requests.author_bidx_list`, added to `a7d3f9c15e28` (unreleased).
- **Left open:** `backlog/engage-forged-positives-and-handle-only-erasure_NOTE_24-12-26.md`.

## Closeout Packet

- **State:** Keep in active/testing.
- **High-risk evidence pack:** not produced. This phase stores PII and changes erasure, so it
  needs an independent review before `engage_memory_enabled` is turned ON.
- **Next:** independent EVL run, then review.

## Forward Preview

### Test Infra Found
Split the integration suite by file across four databases and Redis DBs: about 5 minutes.

### Blast Radius Changes
Any new outcome producer must call `record_engage_outcome`; a unit test enforces it.

### Commands to Stay Green
`pytest tests/unit`, and `pytest tests/integration -m integration` with
`ENGAGE_OUTCOME_CAPTURE_ENABLED=true ENGAGE_MEMORY_ENABLED=true ENGAGE_BENCHMARK_ENABLED=true`.

### Dependency Changes
None. Phases 3a and 3b read `compute_track_record` and `POSITIVE_OUTCOME_TYPES`.
