---
name: plan:outbound-prospecting-phase-00-prerequisites
description: "Outbound Prospecting — Phase 0: mock-parity prerequisites, unit-marker fix, verification of already-landed Apollo/tripwire work, operator gate kickoff"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: plan
  feature: outbound-prospecting
  phase: 0
---

# Phase 0 — Prerequisites

**Program:** outbound-prospecting
**Umbrella plan:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting-umbrella_PLAN_05-09-26.md`
**Date**: 05-09-26
**Status**: ⏳ PLANNED
**Complexity**: COMPLEX (phase of a phase program)
**Phase status:** ⏳ PLANNED
**Report destination:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-00-prerequisites_REPORT_05-09-26.md` (flat in the program task folder)
**Execute anchor:** this file is the primary execute anchor for this phase; supporting phase files (context only, never execute targets) are the umbrella plan and `phase-blast-radius-registry.md`.

---

## Session Goal

Make the program's automated evidence *trustworthy* before any product code is written: give the
customer-mailbox send path a real mock branch, stop the unit lane from silently deselecting the
emailability guard tests, confirm two already-landed commits, and start the founder-owned
operator gates.

**Observable outcome:** running `.venv/bin/python -m pytest tests/unit -m unit -q` selects
`tests/unit/test_outbound_identity_gate.py` (today it does not), and a send through
`EmailSender.send` / `gmail.send_message` with `MOCK_EXTERNAL_APIS=true` completes with zero
outbound HTTP and a deterministic message id.

---

## Overview

Phase 0 removes the test-infrastructure blockers that would otherwise make every later phase's
automated acceptance criteria unprovable, and starts the clock on the founder-owned operator gates.
Nothing user-visible ships here.

Three things are true today and shape the scope (all re-confirmed against source on 05-09-26):

1. `EmailSender.send` (`apps/api/services/email_sender.py:45`) posts straight to
   `SENDGRID_API_URL` with no `mock_external_apis` branch, and `gmail.send_message`
   (`apps/api/services/email_providers/gmail.py:169`) posts straight to the Gmail send endpoint
   with no branch either. AC-19's "entire journey with zero network calls" is therefore
   unprovable by any later phase until both exist.
2. `pytest -m unit` deselects **963 of 3030** tests in `tests/unit/` (measured 02-09-26,
   `process/general-plans/active/e2e-full-sweep_02-09-26/reports/unit-lane_REPORT_02-09-26.md`
   §6). **72 of 176 files** under `tests/unit/` carry no `pytestmark` (verified 05-09-26), and
   `tests/conftest.py` has **no** `pytest_collection_modifyitems` hook to auto-mark by path. The
   deselected set includes `test_outbound_identity_gate.py` — the emailability guard this whole
   program is built around. A green `-m unit` lane is therefore not proof the guard ran.
3. Two items the SPEC listed as Phase 0 work are **already on disk** and are DROPPED to
   verify-only: the Apollo `api_search` endpoint migration + placeholder-email rejection
   (commit `06d5345`), and the `_GUARDED_FILES` / 3-argument AST tripwire extension
   (commit `3b1534b`). Both confirmed ancestors of `HEAD` on 05-09-26.

**Scope correction found at PLAN (carry into RESEARCH):** the stub named
`apps/api/services/identity_providers/hunter.py` as needing a mock branch. It already has one —
`_call_hunter_api` short-circuits on `settings.mock_external_apis` at line 42, and that function
is the file's **only** network call (single `httpx` use, line 56). The Hunter *find* and *verify*
endpoints Phase 2 needs do not exist in this file at all; per the registry, Phase 2 creates
`apps/api/services/prospecting/hunter.py` and owns its mock branch. Phase 0's Hunter item is
therefore **verify-only plus a regression test**, not a new branch. See §Step B.

Context: `process/context/all-context.md` (Business Guardrails, mock-mode rule),
`process/context/tests/all-tests.md` (unit/integration/e2e lanes, marker gotchas, the
`which docker` lie).

---

## Entry Gate

- None. Phase 0 is the program entry point.

**Depends-on:** — (no prior phase)

---

## SPEC Acceptance Criteria This Phase Proves

| AC | How this phase contributes | proven by / strategy |
|---|---|---|
| AC-19 (dark by default, full mock parity) | Establishes the mock branches on the send path that every later phase's flag-ON mock journey depends on. Phase 0 proves the branches exist and are deterministic; the end-to-end journey is proven in 4a. | proven by: `mock_send_path_zero_network_deterministic_id` · strategy: `Fully-Automated` |
| AC-8 (guard not widened) | Makes the shipped `_GUARDED_FILES` + 3-argument AST tripwire and the emailability-gate regression file actually *execute* under the lane command later phases run. Verify-only on the code itself. | proven by: `unit_marker_lane_selects_guard_files` + `guard_tripwire_passes_under_fixed_lane` · strategy: `Fully-Automated` |

No other AC is claimed by this phase.

---

## Scope

**In scope**
- `mock_external_apis` short-circuit branch on `EmailSender.send` and on `gmail.send_message`.
- Verify-only: the existing `mock_external_apis` branch in `identity_providers/hunter.py`; add a
  regression test pinning its determinism so Phase 2 can rely on it.
- Fix the `-m unit` marker blindness so guard/tripwire tests are actually selected.
- Verify-only: Apollo `api_search` endpoint + `email_not_unlocked@` placeholder rejection.
- Verify-only: `_GUARDED_FILES` includes `hot_alert.py` + `outcome_digest.py`; the AST tripwire
  requires exactly 3 args.
- Send the G-1 (PDL SSA §2.2 written confirmation) and G-2 (counsel, CA data-broker) requests.
- Record the team-seats coexistence decision as the phase exit gate.

**Out of scope**
- Any workspace, prospect, provider, or sending code (Phases 1–6).
- Editing `is_emailable_identity` or its tripwire assertions in any way.
- Editing the five uncommitted team-seats files.
- Adding find/verify endpoints to `identity_providers/hunter.py` (Phase 2 owns
  `services/prospecting/hunter.py`).
- Backfilling `pytestmark` across the 72 unmarked files by hand (the collection hook is the
  drift-proof fix; a hand backfill must be redone for every new file).

---

## Blast Radius

Exactly the registry's `## Phase 0` claim — no additions, no conflicts.

| File | Action | Constraint |
|---|---|---|
| `apps/api/services/email_sender.py` | modify | add `mock_external_apis` short-circuit only; no signature change, no outbound logic (the `purpose` kwarg is Phase 4a's) |
| `apps/api/services/email_providers/gmail.py` | modify | add `mock_external_apis` branch to `send_message` only |
| `apps/api/services/identity_providers/hunter.py` | **verify-only (no edit expected)** | branch already exists at line 42; edit only if a network call without a branch is found |
| `pyproject.toml` | modify | pytest marker configuration only — sole owner in the program |
| `tests/conftest.py` | modify | add the path-based auto-mark hook only — sole owner in Phase 0 |
| `tests/unit/test_mock_parity_send_path.py` | create | new |

**Files count:** 5 modified (one likely unmodified) + 1 created.
**Risk class:** test infrastructure + a shared transactional send module. **Not** a high-risk class
(no schema, no auth, no public contract, no billing) — so no manual evidence pack is required. But
`email_sender.py` is shared with every inbound transactional send: the change must be a pure
short-circuit with **zero** behaviour delta when `mock_external_apis` is false.

**Second-order blast radius (the real risk of this phase):** fixing the marker fix changes which
tests run for *the whole repo*. Previously-deselected tests may fail. See §Step C4.

---

## Potential Blast Radius Conflicts

None. No file claimed by another phase is needed. `email_sender.py` is shared with Phase 4a, but
the registry gives Phase 0 the mock branch and Phase 4a the `purpose` kwarg — disjoint edits, and
Phase 4a cannot start until Phase 2 completes, so there is no temporal overlap either.

Registry errata (do not edit the registry — surfaced for the consistency reviewer): the Phase 1
section names `apps/api/models/api_usage_log.py`; the file on disk is
`apps/api/models/api_usage.py` (class `ApiUsageLog`). Phase 1 records the same correction.

---

## Implementation Checklist

Atomic steps. Each carries its own gate; run that gate before moving to the next step.

### Step A — Mock parity on the send path

- [ ] **A1.** In `apps/api/services/email_sender.py`, inside `EmailSender.send` (line 45), insert a
      `mock_external_apis` short-circuit **after** the existing suppression check (lines 65–67) and
      **after** the unsubscribe-token default (lines 69–71), but **before** the payload is built
      (line 82). Rationale for that exact placement: the suppression check is business behaviour
      that must still run in mock mode (later phases assert suppression blocks a mock send), while
      the SendGrid payload/HTTP is the only thing being faked. Return a deterministic dict of the
      same shape the success branch returns, with a message id derived by hashing
      `(to_email, subject)` — never a random or time-based value.
- [ ] **A2.** In `apps/api/services/email_providers/gmail.py`, inside `send_message` (line 169),
      insert a `mock_external_apis` branch **after** `_build_raw_message` is called (so the MIME
      build, the `List-Unsubscribe` header, and any encoding error still execute and can be
      asserted) and **before** the `httpx.AsyncClient` block. Return a dict of the same shape the
      real 200 branch returns (`resp.json()`), with a deterministic id.
      *UNVERIFIED — the exact Gmail success-response key set is not confirmable from repo source;
      confirm the shape in phase RESEARCH (`vc-docs-seeker`, Gmail `users.messages.send`) before
      fixing the mock dict's keys. Do not invent keys.*
- [ ] **A3.** Assert the zero-delta property: with `mock_external_apis` false, both functions take
      byte-identical paths to today. The branch is an early return guarded by one boolean — no
      restructuring of the existing code.
- [ ] **A4.** Create `tests/unit/test_mock_parity_send_path.py` with `pytestmark =
      pytest.mark.unit` at module level. Cover: (i) both functions return a deterministic id for
      the same inputs across two calls; (ii) a `monkeypatch`-installed `httpx.AsyncClient` that
      raises on instantiation proves **zero** network calls in mock mode; (iii) the suppression
      short-circuit still returns `None` in mock mode (A1's placement contract); (iv) the
      `List-Unsubscribe` header is still present on the gmail path in mock mode (A2's placement
      contract).
      **Gate:** `.venv/bin/python -m pytest tests/unit/test_mock_parity_send_path.py -q` → 0 failed.

### Step B — Hunter: verify-only

- [ ] **B1.** Confirm `_call_hunter_api` (`apps/api/services/identity_providers/hunter.py:35`) is
      the file's only network call and that its `mock_external_apis` branch (line 42) precedes the
      `httpx` use (line 56). Record the confirmation in the phase report.
- [ ] **B2.** Add to `tests/unit/test_mock_parity_send_path.py` (or a sibling in the same commit) a
      determinism regression test for that branch: same `(domain, offset)` yields the same dict
      twice, and the returned `email` is `mock.contact{offset+1}@{domain}`. Fixture values are read
      **from the source branch**, not invented — the ip-org lesson (invented snake_case fixtures
      masked a 100%-skip bug) applies.
- [ ] **B3.** If — and only if — B1 finds a Hunter network call without a branch, add one; otherwise
      make **no edit** to the file and record "verify-only, no edit" in the report.
      **Gate:** `.venv/bin/python -m pytest tests/unit/test_mock_parity_send_path.py -q` → 0 failed;
      `git diff --stat apps/api/services/identity_providers/hunter.py` → empty (expected case).

### Step C — Unit marker blindness

- [ ] **C1.** Reproduce and record the baseline, verbatim, in the phase report:
      ```bash
      .venv/bin/python -m pytest tests/unit -m unit -q 2>&1 | tail -3
      .venv/bin/python -m pytest tests/unit -q 2>&1 | tail -3
      .venv/bin/python -m pytest tests/unit -m unit --collect-only -q 2>&1 | grep -c test_outbound_identity_gate
      ```
      Expected pre-fix: marker lane deselects ~963; the third command returns `0` — the guard file
      is invisible to the documented lane.
- [ ] **C2.** Add a `pytest_collection_modifyitems` hook to `tests/conftest.py` that auto-marks by
      path: items under `tests/unit/` get `unit`, items under `tests/integration/` get
      `integration`. Chosen over hand-backfilling `pytestmark` into 72 files because the hook is
      drift-proof — a new unmarked file is covered automatically, whereas a backfill must be
      repeated forever (`process/features/campaigns-outreach/backlog/unit-marker-coverage-gap_NOTE_16-08-26.md`
      §Candidate fix). The hook must be **additive**: never remove or override a marker a file
      already declares.
- [ ] **C3.** Update the `markers` docstrings in `pyproject.toml` to state that `unit` /
      `integration` are applied automatically by path. Do **not** change `addopts` (the
      `--ignore=tests/e2e_disposable` exclusion must survive) and do **not** add
      `--strict-markers`.
- [ ] **C4.** Re-run both lanes. The selected count must rise by ~963 and
      `test_outbound_identity_gate.py` must now appear. **Any test that newly runs and fails is a
      pre-existing latent failure, not a Phase 0 regression** — triage it: if the fix is one line
      and inside this phase's blast radius, fix it; otherwise write a backlog stub in
      `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/` and record it in
      the phase report. Do **not** revert the hook to make the lane green.
- [ ] **C5.** Record before/after selected-test counts and the newly-selected guard file list in the
      phase report.
      **Gate:** `.venv/bin/python -m pytest tests/unit -m unit -q` → 0 failed, selected count >
      baseline; `.venv/bin/python -m pytest tests/unit -m unit --collect-only -q | grep -c
      test_outbound_identity_gate` → `> 0`.

### Step D — Verify-only (already landed)

- [ ] **D1.** Confirm `apps/api/services/identity_providers/apollo.py` calls
      `/api/v1/mixed_people/api_search`, has a `mock_external_apis` branch, and rejects the
      `email_not_unlocked@` placeholder. Evidence: `git merge-base --is-ancestor 06d5345 HEAD`
      (confirmed 05-09-26) plus a source grep quoted in the report. **No edit.**
- [ ] **D2.** Confirm `_GUARDED_FILES` (`tests/unit/test_agent_origin_exclusion.py:236`) includes
      `hot_alert.py` and `outcome_digest.py`, and that the parametrized AST tripwire
      (line 246) requires exactly 3 arguments. Evidence: `git merge-base --is-ancestor 3b1534b
      HEAD` (confirmed 05-09-26) plus the passing test under the **fixed** lane. **No edit.**
      **Gate:** `.venv/bin/python -m pytest tests/unit/test_agent_origin_exclusion.py
      tests/unit/test_outbound_identity_gate.py -q` → 0 failed;
      `git diff --stat apps/api/services/identity_providers/apollo.py
      tests/unit/test_agent_origin_exclusion.py` → empty.

### Step E — Operator gates

- [ ] **E1.** Send the G-1 request: written confirmation from People Data Labs that the SSA §2.2
      clause still licenses displaying PDL data to customers. Record the date sent and the channel
      in the phase report. Gates Phase 2's Beam-owned PDL search only.
- [ ] **E2.** Send the G-2 request: counsel opinion on California data-broker registration covering
      **both** the inbound identity graph and outbound resale. Record date sent. Gates Phase 5's
      public launch only.
- [ ] **E3.** Record the **team-seats coexistence decision** (see §Exit Gate) in the phase report as
      an explicit sentence naming which of the two branches holds.

### Step F — Closeout

- [ ] **F1.** Full-lane regression: unmarked unit lane + integration lane, both recorded verbatim.
- [ ] **F2.** Write the phase report to the destination named above.
- [ ] **F3.** Commit execution changes via `vc-git-manager` before Phase 1 starts; keep process/plan
      commits separate.

---

## Test Plan (vc-test-coverage-plan output)

**Context chain loaded (Part A):** `process/context/all-context.md` →
`process/context/tests/all-tests.md` (full router: lane split, exact commands, `pyproject.toml`
marker config, the `which docker` lie and the lsof detection recipe, the shared
`retarget_agent_test` DB race, the Playwright rules). Blast-radius test files discovered on disk:
`tests/conftest.py`, `pyproject.toml`, `tests/unit/test_outbound_identity_gate.py` (no
`pytestmark` — deselected), `tests/unit/test_agent_origin_exclusion.py` (`pytestmark` present at
line 47 — selected), and the five other named guard files (`test_prompt_safety.py`,
`test_ssrf_guard.py`, `test_pii_crypto.py`, `test_csv_injection.py`, `test_bot_filter.py` — all
verified marker-less on 05-09-26).

### Area: `apps/api/services/email_sender.py` + `email_providers/gmail.py` (mock parity)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `mock_send_path_zero_network_deterministic_id` | `.venv/bin/python -m pytest tests/unit/test_mock_parity_send_path.py -q` exits 0 | Both send paths short-circuit in mock mode, return a stable id, and make zero HTTP calls | That the real SendGrid/Gmail responses match the faked shape |
| Fully-Automated | `mock_branch_preserves_suppression_and_unsubscribe_header` | same suite | The branch placement contract (A1/A2) — suppression and MIME build still execute in mock mode | Live provider header handling |
| Fully-Automated | `non_mock_path_unchanged` — full integration lane parity | `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/ -m integration -q` | Zero behaviour delta on the real path | Behaviour against the real SendGrid API |

Failing stub (A4):
```
test("should mock_send_path_zero_network_deterministic_id", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: mock_send_path_zero_network_deterministic_id")
})
```
Failing stub (A4, second contract):
```
test("should mock_branch_preserves_suppression_and_unsubscribe_header", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: mock_branch_preserves_suppression_and_unsubscribe_header")
})
```

### Area: `identity_providers/hunter.py` (verify-only)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `hunter_mock_branch_deterministic` | `.venv/bin/python -m pytest tests/unit/test_mock_parity_send_path.py -q` exits 0 | The existing branch is deterministic and Phase 2 may rely on it | Anything about Hunter *find/verify* endpoints — they do not exist in this file |

Failing stub (B2):
```
test("should hunter_mock_branch_deterministic", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: hunter_mock_branch_deterministic")
})
```

### Area: `pyproject.toml` + `tests/conftest.py` (marker lane)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `unit_marker_lane_selects_guard_files` | `.venv/bin/python -m pytest tests/unit -m unit --collect-only -q \| grep -c test_outbound_identity_gate` → `> 0` (pre-fix: `0`) | The guard file is no longer invisible to the documented lane | That every other formerly-deselected test passes (Step C4 triage) |
| Fully-Automated | `guard_tripwire_passes_under_fixed_lane` | `.venv/bin/python -m pytest tests/unit/test_agent_origin_exclusion.py tests/unit/test_outbound_identity_gate.py -q` exits 0 | AC-8's guard + tripwire genuinely execute | That the guard cannot be widened by a future edit (that is the tripwire's standing job) |
| Fully-Automated | `unit_lane_selected_count_increases` | Compare `tail -3` of the `-m unit` run before/after; deselected count must fall by ~963 | The hook took effect repo-wide | Which specific tests were newly selected (C5 records the list) |
| Hybrid | `integration_lane_no_regression` | `DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test .venv/bin/python -m pytest tests/ -m integration -q` — **precondition:** local Postgres `:5433` + Redis `:6379` listening (detect with `lsof -nP -iTCP -sTCP:LISTEN \| grep -E '5433\|6379'`, **never** `which docker`) | The auto-mark hook did not change integration selection or outcomes | Behaviour against production data |

Failing stub (C4):
```
test("should unit_marker_lane_selects_guard_files", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: unit_marker_lane_selects_guard_files")
})
```

### Area: verify-only items (Apollo, tripwire)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `already_landed_commits_are_ancestors` | `git merge-base --is-ancestor 06d5345 HEAD && git merge-base --is-ancestor 3b1534b HEAD` exits 0 | The two commits are on the working branch | That a later commit did not revert their content — hence the source grep below |
| Fully-Automated | `apollo_api_search_and_placeholder_rejection_present` | `grep -n 'mixed_people/api_search' apps/api/services/identity_providers/apollo.py` and `grep -n 'email_not_unlocked' apps/api/services/identity_providers/apollo.py` both non-empty | The content, not just the commit, is live | Live Apollo response shape |
| Fully-Automated | `verify_only_files_unmodified` | `git diff --stat apps/api/services/identity_providers/apollo.py tests/unit/test_agent_origin_exclusion.py` → empty | Phase 0 did not widen scope into verify-only files | — |

### Area: operator gates G-1 / G-2

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Agent-Probe | `operator_gate_requests_sent` | Agent reads the phase report and judges: does it name a date sent and a channel for **both** G-1 and G-2? | The clock has started on both gates | Any answer — answers gate Phases 2 and 5, not this phase |

No Known-Gap tier is used in this phase. Every developed behaviour has a proving strategy.

### Gap resolution options

| Gap | Resolution options |
|---|---|
| Gmail success-response key set unconfirmed (A2) | **A)** Resolve in phase RESEARCH via `vc-docs-seeker` on `users.messages.send` — ~15 min, chosen. **B)** Mirror the exact keys the current `resp.json()` consumers read (grep the call sites) and fake only those. **C)** Accept as known-gap — rejected: guessing a response shape is exactly the ip-org fixture failure. **D)** Backlog artifact — not needed; A is cheap. |
| Formerly-deselected tests may fail once the hook lands (C4) | **A)** Fix inline if one line and in blast radius. **B)** Infra setup — n/a. **C)** Accept as known-gap — only per-test, with the failure quoted. **D)** Backlog stub `unit-marker-newly-selected-failures_NOTE_{date}.md` in the program task folder, one entry per failure. Chosen policy: A then D; never revert the hook. |
| The unit lane is not DB-free in practice (unit-lane report §finding 2: 35s → 380s when Postgres is unreachable — something opens real connections) | **A)** Out of scope for this phase. **B)** — **C)** Accept as a pre-existing known-gap, recorded. **D)** Backlog stub `unit-lane-not-db-free_NOTE_{date}.md`. Chosen: C + D. It does not block any Phase 0 gate. |

### Missing test areas

| Area | Why untestable in this plan | Resolution chosen |
|---|---|---|
| Real SendGrid / real Gmail send | needs-live-provider; billed and outward-facing; a real message to a real recipient is a program hard stop | Deferred to Phase 4a's live mailbox smoke (Agent-Probe, founder double opt-in) |
| Whether the auto-mark hook interacts with the `tests/e2e_disposable` lane | That lane is excluded by `addopts` and opt-in via the `disposable` marker | C3 explicitly forbids touching `addopts`; a one-line collect-only check on that dir is folded into C4 |

---

## Phase Completion Rules

- Code-complete with gates unrun = 🔨 CODE DONE, never ✅ VERIFIED.
- All Fully-Automated gates green; the Hybrid integration gate green against real local
  Postgres/Redis with `DATABASE_URL` pinned to `localhost`.
- The Agent-Probe operator-gate row recorded with a judgment.
- ✅ VERIFIED requires user confirmation after the exit-gate evidence is in the phase report.
- G-1/G-2 being *sent* is sufficient for Phase 0; their *answers* gate Phases 2 and 5, not this one.

---

## Acceptance Criteria (phase-level)

1. With `MOCK_EXTERNAL_APIS=true`, a send through `EmailSender.send` and through
   `gmail.send_message` completes with zero outbound HTTP and a deterministic id.
2. With mock mode off, both paths are behaviourally identical to today (integration lane parity).
3. `.venv/bin/python -m pytest tests/unit -m unit -q` selects `test_outbound_identity_gate.py`;
   the selected-count delta versus the 02-09-26 baseline (2065 selected / 963 deselected) is
   recorded.
4. The full unit lane and the full integration lane pass with no new failures, or every new
   failure has a backlog stub.
5. `apollo.py` and `test_agent_origin_exclusion.py` are byte-unchanged.

---

## Exit Gate

```bash
# 1. Marker fix took effect — the guard file is now selected
.venv/bin/python -m pytest tests/unit -m unit --collect-only -q | grep -c test_outbound_identity_gate
# Expected: > 0  (pre-fix baseline: 0)

# 2. Guard tests, BY EXPLICIT PATH — the form every later phase must use until this fix lands
.venv/bin/python -m pytest tests/unit/test_outbound_identity_gate.py tests/unit/test_agent_origin_exclusion.py -q
# Expected: 0 failed

# 3. Marker unit lane
.venv/bin/python -m pytest tests/unit -m unit -q
# Expected: 0 failed; selected count > 2065

# 4. Unmarked unit lane (whole-phase regression — the NOTE's rule 1)
.venv/bin/python -m pytest tests/unit -q
# Expected: 0 failed (baseline 3028 passed / 2 skipped)

# 5. Integration lane, DSN pinned to localhost
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test \
  .venv/bin/python -m pytest tests/ -m integration -q
# Expected: 0 failed (no regression vs the 02-09-26 baseline)

# 6. Verify-only files untouched
git diff --stat apps/api/services/identity_providers/apollo.py tests/unit/test_agent_origin_exclusion.py
# Expected: empty output

# 7. Plan artifact validators
node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs \
  process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-00-prerequisites_PLAN_05-09-26.md
node .claude/skills/vc-generate-phase-program/scripts/validate-phase-stub.mjs \
  process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-00-prerequisites_PLAN_05-09-26.md
```

- All checklist items checked.
- Phase report written to the report destination above.
- **Team-seats coexistence exit gate:** either the uncommitted team-seats/RBAC feature is
  committed, **or** Phase 1's blast radius formally excludes its five files
  (`apps/api/models/team_member.py`, `apps/api/routers/team.py`, `apps/api/services/team.py`,
  `apps/api/schemas/team.py`, `apps/web/src/lib/use-site-role.ts`). *Status at PLAN time: the
  second branch already holds — the registry's frozen list and Phase 1's Blast Radius both
  exclude all five, and Phase 1 reuses `get_membership_role` + `ROLE_ORDER` by import only.
  Phase 0 must still record the decision explicitly (E3).* Phase 1 cannot start until one holds.

---

## Umbrella TEST GATES note (for the consistency reviewer)

The umbrella `## Stable Program Goal` TEST GATES block lists
`.venv/bin/python -m pytest tests/unit -m unit -q` as a per-phase gate. **Until Step C lands, that
command does not run the emailability guard tests** (`test_outbound_identity_gate.py`,
`test_prompt_safety.py`, `test_ssrf_guard.py`, `test_pii_crypto.py`, `test_csv_injection.py`,
`test_bot_filter.py` are all marker-less; only `test_agent_origin_exclusion.py` is marked).

**Rule for every phase gate written before Phase 0 is ✅ VERIFIED:** run the guard tests by
explicit path, never `-m unit` alone:

```bash
.venv/bin/python -m pytest tests/unit/test_outbound_identity_gate.py tests/unit/test_agent_origin_exclusion.py -q
```

After Phase 0 is VERIFIED, `-m unit` is sufficient and the explicit-path form becomes belt-and-braces.
Whole-phase unit regression should use the **unmarked** lane (`pytest tests/unit -q`) either way,
per `unit-marker-coverage-gap_NOTE_16-08-26.md` rule 1.

---

## Blockers That Would Justify BLOCKED Status

- Local Postgres/Redis genuinely unavailable — **daemon down**, confirmed with
  `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` returning nothing. Never `which docker`
  (it lies on this machine). "needs-container" alone is not a valid deferral in this repo.
- Adding the mock branch to `email_sender.py` cannot be done without changing non-mock behaviour.
- The marker fix would require restructuring the test lane beyond this phase's scope → follow-up
  plan stub, not a hard block.

---

## Phase Loop Progress

Orchestrator reads this before deciding which subagent to spawn next. The canonical 7-step inner loop
`R → I → P → PVL → E → EVL → UP` SKIPS SPEC (SPEC runs once in the outer program loop).

- [ ] 1. RESEARCH — research-agent: prior phase reports read; test context loaded; plan drift checked
- [ ] 2. INNOVATE — innovate-agent: approach decided; Decision Summary written
- [ ] 3. PLAN-SUPPLEMENT — plan-agent: existing phase plan updated; Inner Loop Refresh Note if sections changed (or "n/a — research clean")
- [ ] 4. PVL — vc-validate-agent: full V1-V7; validate-contract written per `.claude/skills/vc-validate-findings/references/example-validate-output.md`
- [ ] 5. EXECUTE — all checklist items done; per-section test gates run and green (or gaps documented)
- [ ] 6. EVL — all EVL gates green; follow-up stubs registered; EVL HANDOFF SUMMARY written
- [ ] 7. UPDATE PROCESS — phase report written, umbrella state updated, commit done

**Validate-contract required before execute.** If step 4 (PVL) is unchecked or `## Validate Contract`
reads "(placeholder — vc-validate-agent writes this section before EXECUTE)", the orchestrator must
spawn vc-validate-agent first.

---

## Strategy Recommendation (vc-agent-strategy-compare, per-phase)

Score 2/7 — S4 (phase program) yes; S1 no (one package), S2 no (no schema/API/auth), S3 no (approach
fixed), S5 no, S6 no (not a high-risk class), S7 no (6 files). **Recommended: sequential**, one
`vc-execute-agent` (**opus**) — the three work items land in the same test lane and must be verified
against one another; splitting them across agents editing `pyproject.toml`/`conftest.py` invites a
merge conflict for no time saving. Model: opus (touches source + produces the artifact).

PVL fan-out: 2 parallel `vc-validate-agent` legs (**fable**) — (1) the mock-parity determinism and
zero-delta claim, (2) adversarially on "did the marker fix actually change selection, and what newly
runs and fails". Alternatives considered: parallel subagents (rejected — shared files, and only 6
files total); workflow (overkill for 6 files); agent team (no mid-run coordination need).

---

## Touchpoints

| File | Line anchor | What is touched |
|---|---|---|
| `apps/api/services/email_sender.py` | `EmailSender.send` at :45, branch inserted between :71 and :82 | mock short-circuit |
| `apps/api/services/email_providers/gmail.py` | `send_message` at :169, branch after `_build_raw_message` (:181) and before the `httpx` block (:183) | mock short-circuit |
| `apps/api/services/identity_providers/hunter.py` | `_call_hunter_api` :35, existing branch :42 | read-only verification |
| `apps/api/services/identity_providers/apollo.py` | — | read-only verification (commit `06d5345`) |
| `pyproject.toml` | `[tool.pytest.ini_options]` `markers` block | docstring update only; `addopts` untouched |
| `tests/conftest.py` | new `pytest_collection_modifyitems` (no such hook exists today) | additive auto-mark by path |
| `tests/unit/test_agent_origin_exclusion.py` | `_GUARDED_FILES` :236, tripwire :246 | read-only verification (commit `3b1534b`) |
| `tests/unit/test_outbound_identity_gate.py` | module level — **no `pytestmark`** | read-only; becomes selected via C2 |
| `tests/unit/test_mock_parity_send_path.py` | — | new file |

---

## Public Contracts

- `EmailSender.send` signature **unchanged** — the additive `purpose` kwarg belongs to Phase 4a. Its
  return type is already `dict | None`; the mock branch returns a `dict`, inside the existing type.
- `gmail.send_message` signature **unchanged**; return type already `dict`.
- `_call_hunter_api` unchanged.
- No API route, no DB schema, no auth surface, no billing surface touched.
- **Test-lane contract change (repo-wide, intentional):** after C2, `-m unit` selects every file
  under `tests/unit/` regardless of declared markers. This is a widening, never a narrowing — no
  test that ran before stops running. Every plan in this repo that uses `-m unit` as its regression
  gate is affected *positively*; record it in `process/context/tests/all-tests.md` at UPDATE PROCESS.

---

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| `.venv/bin/python -m pytest tests/unit/test_mock_parity_send_path.py -q` — `mock_send_path_zero_network_deterministic_id` (httpx patched to raise; two identical calls → identical id) | Fully-Automated | AC-19 (mock-parity precondition) |
| Same suite — `mock_branch_preserves_suppression_and_unsubscribe_header` (mock send to a suppressed address returns `None`; gmail mock still carries `List-Unsubscribe`) | Fully-Automated | AC-19 |
| Same suite — `hunter_mock_branch_deterministic` (same `(domain, offset)` → same dict; fixture read from source, not invented) | Fully-Automated | AC-19 |
| `.venv/bin/python -m pytest tests/unit -m unit --collect-only -q \| grep -c test_outbound_identity_gate` → `> 0` — `unit_marker_lane_selects_guard_files` | Fully-Automated | AC-8 |
| `.venv/bin/python -m pytest tests/unit/test_outbound_identity_gate.py tests/unit/test_agent_origin_exclusion.py -q` — `guard_tripwire_passes_under_fixed_lane` | Fully-Automated | AC-8 |
| `git merge-base --is-ancestor 06d5345 HEAD` + `grep mixed_people/api_search apps/api/services/identity_providers/apollo.py` — `apollo_api_search_and_placeholder_rejection_present` | Fully-Automated | AC-8 (verify-only leg) |
| `git diff --stat` on the two verify-only files → empty — `verify_only_files_unmodified` | Fully-Automated | AC-8 (no-widening evidence) |
| `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest tests/ -m integration -q` — `integration_lane_no_regression`; precondition: `:5433` + `:6379` listening per lsof | Hybrid | AC-19 (zero-delta on the real path) |
| Phase report names a date sent and a channel for **both** G-1 and G-2 — `operator_gate_requests_sent` | Agent-Probe | (program operator gate, not a SPEC AC) |

---

## Test Infra Improvement Notes

This phase **is** test infrastructure; real content expected. Known at PLAN time:

1. **`-m unit` marker blindness (this phase fixes it).** Root cause: `tests/conftest.py` has no
   `pytest_collection_modifyitems` hook and 72 of 176 files under `tests/unit/` declare no
   `pytestmark`. Measured 02-09-26: 2065 selected / 963 deselected. The deselected set includes
   `test_outbound_identity_gate.py`, `test_prompt_safety.py`, `test_ssrf_guard.py`,
   `test_pii_crypto.py`, `test_csv_injection.py`, `test_bot_filter.py`.
2. **The unit lane is not DB-free in practice** (pre-existing, not fixed here). Wall time goes
   35s → 380s when Postgres is unreachable; something opens real connections during collection or
   import. Backlog stub to be written at EXECUTE.
3. **Mock-mode coverage is uneven across the provider surface.** `hunter.py` and `apollo.py` have
   branches; `email_sender.py` and `gmail.py` do not (until this phase). No repo-wide test asserts
   "every module that instantiates `httpx.AsyncClient` has a `mock_external_apis` guard" — a
   candidate AST tripwire for a later phase, recorded here rather than built now.
4. `tests/e2e_disposable` is excluded by `addopts`; confirm the auto-mark hook does not
   accidentally select it (folded into C4).

---

## Resume and Execution Handoff

1. **Selected plan file path:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-00-prerequisites_PLAN_05-09-26.md`
2. **Last completed step:** outer PLAN — stub fleshed out to a full COMPLEX phase plan (05-09-26). No code written. No checklist item started.
3. **Validate-contract status:** pending — `## Validate Contract` is a placeholder; EXECUTE is blocked until vc-validate-agent writes it.
4. **Supporting context loaded:** `process/context/all-context.md`; `process/context/tests/all-tests.md` (full routing chain); the program SPEC; the INNOVATE decisions file; `phase-blast-radius-registry.md` §Phase 0; `process/features/campaigns-outreach/backlog/unit-marker-coverage-gap_NOTE_16-08-26.md`; `process/general-plans/active/e2e-full-sweep_02-09-26/reports/unit-lane_REPORT_02-09-26.md`.
5. **Next step for a fresh agent:** spawn `vc-research-agent` for Phase 0 RESEARCH (loop step 1). First research task: resolve the A2 `UNVERIFIED` Gmail success-response shape via `vc-docs-seeker`, and re-confirm the Step B scope correction (Hunter's branch already exists) still holds against the current tree.

---

## Handoff Notes for Later Phases

- **Every phase before Phase 0 is VERIFIED** must run guard tests by explicit path, not `-m unit`
  (see §Umbrella TEST GATES note).
- Phase 2 owns `services/prospecting/hunter.py` and its own mock branch. Phase 0 touches nothing
  in `services/prospecting/`.
- Phase 4a owns the `purpose` kwarg on `EmailSender.send`. Phase 0's mock branch must be written so
  a later `purpose` kwarg slots in without moving it.

---

## Next Step

**ENTER VALIDATE MODE** for this phase plan (RIPER-5 PVL, loop step 4) after RESEARCH and INNOVATE
complete. `ENTER EXECUTE MODE` is illegal until `## Validate Contract` below is written.

---

## Validate Contract

(placeholder — vc-validate-agent writes this section before EXECUTE)
