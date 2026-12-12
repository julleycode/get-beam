---
name: report:outbound-playwright-db-fixture-seeding
description: "Repo-wide Playwright gap is DB fixture seeding, NOT authentication — e2e/auth.setup.ts already provides an authed session; shared stub for every outbound e2e leg that needs seeded data"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: report
  feature: outbound-prospecting
  phase: cross-phase
---

# Playwright DB fixture seeding — the real repo-wide e2e gap

**Status:** open, repo-wide. Created at the outer-PLAN consistency review, 05-09-26.
**Replaces the "Clerk auth-harness" naming** used by several plans before this arbitration.

## The correction

`apps/web/e2e/auth.setup.ts` **exists and works**: it logs in over the legacy JWT endpoint as
`demo@getbeam.fyi` and stores the access token in localStorage, so every subsequent spec reuses an
authenticated session. Authentication is **not** the blocker.

The actual blocker is that no spec can put the database into a known state. Any e2e leg whose
assertion depends on seeded rows — a workspace with candidates, a campaign mid-approval, a connected
mailbox, an outbound usage history — has no supported way to create them.

Recording this correctly matters: four phases were each about to file a per-phase "auth harness"
note for one shared, differently-named infrastructure gap.

## Consumers (each defers a named leg to this stub)

| Plan | Deferred leg | AC | Gate status |
|---|---|---|---|
| `phase-01-workspace-prospect-store_PLAN_05-09-26.md` | "outbound-only onboarding hides pixel step" browser leg | AC-1 | CONDITIONAL |
| `phase-03-icp-search-ui_PLAN_05-09-26.md` | data-dependent search-journey legs | AC-4 | CONDITIONAL (leg (a), no seed needed, stays fully runnable) |
| `phase-04a-outreach-core_PLAN_05-09-26.md` | approval-flow e2e | AC-13, AC-14 (UI half) | CONDITIONAL |
| `phase-04b-mailbox-signals_PLAN_05-09-26.md` | mailbox connect + consent e2e | AC-14 (UI half) | CONDITIONAL |
| `phase-05-billing-sku-copy_PLAN_05-09-26.md` | usage screen + pricing flow | AC-18 (UI half) | CONDITIONAL |
| `phase-06-warm-outbound_PLAN_05-09-26.md` | data-dependent warm-journey legs | AC-20 | CONDITIONAL (legs (a),(b) need no seed) |

Pre-existing consumers outside this program: `apps/web/e2e/visitors.spec.ts`,
`connectors-ads-push-warning.spec.ts`, and the precedent note
`process/features/visitors-identity/backlog/privacy-hold-clear-e2e-auth-harness_NOTE_09-08-26.md`
(same gap, same misnomer in its own title).

## Rejected shortcuts

- **A per-spec seed endpoint.** Adds a test-only surface to a flag-gated production API. Rejected in
  Phases 3 and 6 independently.
- **Seeding through the UI.** Slow, brittle, and it makes every spec depend on unrelated screens.

## Shape of the fix (not designed here)

A shared fixture that opens a transaction against the test database, inserts a named scenario, and
rolls back per spec — reachable from `playwright.config.ts` as a project dependency alongside
`auth.setup.ts`. It is a separate repo-wide project, not a task any single outbound phase should
absorb.

## Definition of done

A seeding fixture exists; each CONDITIONAL row above is re-run and promoted to PASS or re-recorded
with a narrower residual; this note is closed and the misnomer is corrected in
`process/context/tests/all-tests.md` §Known Gaps.
