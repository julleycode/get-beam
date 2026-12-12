---
name: plan:outbound-prospecting-phase-05-billing-sku-copy
description: "Outbound Prospecting — Phase 5: second Gumroad product, workspace-scoped outbound plan limits, usage history, sub-processor list and legal/marketing copy pass"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: plan
  feature: outbound-prospecting
  phase: 5
---

# Phase 5 — Billing + SKU + Copy

**Program:** outbound-prospecting
**Umbrella plan:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting-umbrella_PLAN_05-09-26.md`
**Date**: 05-09-26
**Status**: ⏳ PLANNED
**Complexity**: COMPLEX (phase of a phase program)
**Phase status:** ⏳ PLANNED
**Report destination:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-05-billing-sku-copy_REPORT_05-09-26.md`
**Execute anchor:** this file is the primary execute anchor for this phase; supporting phase files (context only, never execute targets) are the umbrella plan and `phase-blast-radius-registry.md`.

**depends-on:** Phase 3 (something to sell) + Phase 4a (it can send). **Parallel-safe with:** Phase 4b.

---

## TL;DR

Make Outbound sellable as a **second, separately purchasable Gumroad product** whose credits are a
**wholly separate meter** from the inbound identified-visitor meter, plus the copy and compliance
surfaces that gate public launch. Prices are operator placeholders until **G-6**; the public launch
flip is an operator action gated on **G-2**. The single hardest proof in this phase is negative:
*no outbound activity moves any inbound counter.*

---

## Session Goal + Observable Outcome

**Goal.** A workspace can hold an Outbound plan bought independently of the inbound plan; outbound
paid actions decrement only outbound credits and appear in a usage history; exhaustion stops paid
provider steps with a clear message but never stops mailbox sending; and every public
pricing/legal/marketing surface tells the truth about what is sold and where prospect data came from.

**Observable outcome (what a human can check when the phase is done).**
1. POST the recorded Outbound-product Gumroad Ping fixture → the target workspace has
   `outbound_plan` and `outbound_period_end` set; the owner's `User.plan` is byte-unchanged.
2. Spend outbound credits to exhaustion → paid provider steps return the exhaustion error;
   a send through the customer's own mailbox still succeeds.
3. `SELECT monthly_identified_count, billing_cycle_reset_at FROM users` before/after the whole
   outbound journey → identical.
4. Flag off → `/pricing` renders exactly today's three inbound cards; no outbound route, plan card,
   or usage screen is reachable.
5. `/subprocessors` lists every prospect-data and mailbox sub-processor with a dated last-review.

---

## Overview

Phase 5 makes Outbound sellable: a **second Gumroad product** (add-on permalink) whose webhook maps
owner-user → workspace and writes `workspaces.outbound_plan` / `outbound_period_end`; workspace-scoped
outbound limits and a usage-history surface; pricing and plan copy on the public site; and the
compliance-facing deliverables that actually gate public launch — the published sub-processor list,
the dated supplier-diligence file, and the marketing/legal copy pass.

The inbound meter is untouched: `monthly_identified_count`, `PLAN_LIMITS` and
`daily_resolution_budget` are read-only to this phase. Prices stay operator placeholders until
**G-6**; public launch of Outbound is gated on **G-2** (counsel, California data-broker), and the
inbound-risk narrative in the copy depends on **G-3** (SB 690 status).

**Positioning constraint carried from research (Leg B §125/§129, Leg D §202):** sell **provenance,
not volume**. Beam's differentiator is the per-contact source record and "we send from your domain,
not a burner" — not a deliverability percentage. Beam already sits in the measured $20/seat–$600/mo
inbound+outbound void; the two-SKU shape is what keeps it there.

Context: `process/context/all-context.md` (billing = Gumroad MoR, URL-token webhook; Stripe/Lemon
legacy), `process/context/tests/all-tests.md`, `marketing/beam-content-writer/references/`,
`process/features/billing/_GUIDE.md`,
`process/features/campaigns-outreach/backlog/marketing-copy-reconciliation_NOTE_17-08-26.md`
(already RESOLVED 17-08-26 — this phase must not re-open it, only avoid regressing it).

---

## Repo Facts Established at Plan Time (read, not assumed)

| Fact | Evidence |
|---|---|
| The Gumroad webhook handler is `gumroad_webhook` in **`apps/api/routers/billing.py:544`**, not `routers/webhooks.py`. `routers/webhooks.py` contains only the SendGrid and Leadpipe handlers. | `grep -n "@router" apps/api/routers/{billing,webhooks}.py` |
| Ping is authenticated by a secret **URL query token** (`?token=`), optional `seller_id` check; Gumroad sends **no HMAC**. Payload is **form-encoded**. | `apps/api/routers/billing.py:544-580`, `apps/api/config.py:1198-1210` |
| Tier is extracted from bracketed form keys (`variants[Tier]=Pro`) or `tier_name`, with a price-cents fallback; period end from `recurrence` via `_GUMROAD_PERIOD_DAYS`. | `_gumroad_extract_tier`, `_gumroad_tier_to_plan`, `_gumroad_period_end` |
| `billing.py` (service) is 183 lines and already holds `PLAN_LIMITS`, `PLAN_SITE_LIMITS`, `PLAN_SEAT_LIMITS`, `get_effective_plan`, `check_usage_allowed`, `increment_usage`. | `apps/api/services/billing.py` |
| The repo's established Python↔TS drift guard is a **comment + unit drift-guard test**, not a shared constant (`tests/unit/test_site_limit.py`, `tests/unit/test_team_seats.py`). | `apps/api/services/billing.py:20-42` |
| `apps/web/src/app/pricing/page.tsx` declares its **own local `PLANS` const at line 17** — it does *not* import `@/lib/plans`. Three price surfaces exist today: `plans.ts`, `pricing/page.tsx`, and the static `apps/web/public/beam/index.html` (JSON-LD offers at :36-38 + visible `.pc-price` at :1037/:1052/:1063). | direct read |
| The static `index.html` already carries a hand-maintenance warning comment at :25. | `apps/web/public/beam/index.html:25` |
| Existing billing tests: `tests/integration/test_gumroad_webhook.py` (12 cases, form-post pattern), `test_billing_gumroad_routes.py`, `test_usage_limits.py`, `tests/unit/test_site_limit.py`, `test_team_seats.py`. | `ls tests/{unit,integration}` |
| **There is no billing e2e spec.** `apps/web/e2e/` has 13 specs; billing and exports are a named gap. | `process/context/tests/all-tests.md` §Known Gaps |

**Unverified, must be confirmed in phase RESEARCH before EXECUTE:**
- `UNVERIFIED — confirm in phase RESEARCH`: whether a Gumroad "add-on"/second product Ping carries a
  distinguishable `product_permalink` / `product_id` field, and its exact key name and casing.
- `UNVERIFIED — confirm in phase RESEARCH`: whether the second product's Ping carries the same
  `subscription_id` semantics and `recurrence` vocabulary as the existing product.
- `UNVERIFIED — confirm in phase RESEARCH`: whether Gumroad can express the add-on relationship at
  all, or whether Outbound must simply be an unrelated second product (the plan assumes the latter —
  it is the weaker assumption and therefore the safe one).

---

## Entry Gate

- Phase 3 exit gate green (there is something to sell) **and** Phase 4a exit gate green (it can send).
- G-6 answered ⇒ real prices; unanswered ⇒ operator placeholder prices (does not block the phase).
- **G-2 gates the public launch action, not the code.** The phase may complete with the SKU dark.
- Phase 2's `PLAN_OUTBOUND_CREDITS` + `get_effective_outbound_plan` block exists in
  `apps/api/services/billing.py` (Phase 5 is the *second and final* appender — verify by reading the
  file before writing a single line; if the block is absent, STOP and surface it).

---

## SPEC Acceptance Criteria This Phase Proves

| AC | Contribution |
|---|---|
| AC-18 | Outbound credits are their own meter with their own plan limits and usage history; inbound counters unchanged; credit exhaustion stops paid steps with a clear message and never blocks mailbox sending. |
| AC-1 (SKU leg) | An Outbound-only purchase produces a workspace with zero sites and no pixel prompt. |
| AC-19 | Flag-off leaves no pricing/plan/usage surface for outbound. |
| SPEC NFR #20 | Provider DPAs, published sub-processor list, dated supplier-diligence file. |

Each criterion's proving gate is named in **Verification Evidence** below (`proven by:` / `strategy:`).

---

## Scope

**In scope**
- Second Gumroad product + webhook mapping (owner user → workspace) writing `outbound_plan` / `outbound_period_end`.
- `apps/api/services/billing.py`: outbound plan resolution and limit enforcement, **appended after**
  the `PLAN_OUTBOUND_CREDITS` block Phase 2 created — Phase 5 is the **second and final** appender.
- `plans.ts`: `OUTBOUND_PLANS` (Phase 5 sole owner of this file in the program).
- Usage-history surface for outbound credits; clear exhaustion message.
- Pricing page + plan copy; sub-processor list page; privacy/terms amendments drafted for counsel.
- Marketing copy pass; anti-bot posture ("AI drafts, you approve, you send from your own mailbox");
  never claim "a human reads each email" once sequences ship; **never publish a deliverability number**.
- Dated supplier-diligence file (operator deliverable, recorded in the phase report).
- G-2 posture recorded as an operator decision item with its three options.

**Out of scope**
- Any provider, campaign, sender or signal code (Phases 2 / 4a / 4b).
- Touching `monthly_identified_count`, `PLAN_LIMITS`, `PLAN_SITE_LIMITS`, `PLAN_SEAT_LIMITS`,
  `daily_resolution_budget`, or any Stripe/Lemon legacy path.
- Actually flipping the public launch (operator action, gated on G-2).
- Any Alembic migration. Phase 5 ships **none** (registry rule; `workspaces.outbound_plan` /
  `outbound_period_end` are created by Phase 1's migration).
- Refactoring `pricing/page.tsx` to import `plans.ts` beyond the outbound cards (see Decision D3).

---

## Blast Radius

Exactly the registry `## Phase 5` claim, no additions:

CREATE
- `apps/api/routers/outbound_usage.py`
- `apps/web/src/app/dashboard/outbound/usage/**`
- `tests/unit/test_outbound_plan_limits.py`
- `tests/integration/test_outbound_billing_webhook.py`, `tests/integration/test_inbound_meter_unchanged.py`

MODIFY
- `apps/api/services/billing.py` — outbound plan resolution + limits (**second and final appender; append only, never rewrite Phase 2's block**)
- `apps/api/routers/billing.py` — the additive second-Gumroad-product branch inside `gumroad_webhook` (`billing.py:545`), sole owner. **Corrected at the 05-09-26 arbitration** (umbrella `## Pre-PVL Conflict Resolution` C7, log item A7): the kickoff registry named `apps/api/routers/webhooks.py`, which holds only the SendGrid and Leadpipe handlers. The registry now names `routers/billing.py`; `routers/webhooks.py` is out of this program's blast radius entirely.
- `apps/web/src/lib/plans.ts` — `OUTBOUND_PLANS` (sole owner)
- `apps/web/src/app/pricing/page.tsx` + marketing copy surfaces incl. `apps/web/public/beam/index.html` (sole owner — mind the static JSON-LD price drift)
- `apps/api/main.py` — mount the outbound-usage router (append only)
- `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts` — append after Phase 4a

**Risk class: HIGH — billing.** Manual evidence pack required (`vc-risk-evidence-pack`). A real
Gumroad purchase is **needs-live-provider** (founder double opt-in).

**Scale:** ~7 modified + ~6 created files across 2 packages (`apps/api`, `apps/web`) plus 3 static
copy surfaces. No schema change, no migration, no new external network call.

---

## Potential Blast Radius Conflicts

**RESOLVED 05-09-26** by the outer-PLAN consistency review: the registry now names
`apps/api/routers/billing.py` as Phase 5's sole claim and the `routers/webhooks.py` claim is dropped.
Step A is executable against the file the registry names, and the corresponding BLOCKED condition has
been removed from §Blockers. Original flags kept below for provenance.

| File | Owning phase per registry | Conflict |
|---|---|---|
| `apps/api/routers/webhooks.py` | Phase 5 (this phase) | **Registry-accuracy conflict, not a cross-phase ownership conflict.** The registry assigns Phase 5 "the second Gumroad product branch" in `routers/webhooks.py`, but the Gumroad Ping handler is `gumroad_webhook` at `apps/api/routers/billing.py:544`; `routers/webhooks.py` contains only SendGrid and Leadpipe handlers. The needed edit is in `apps/api/routers/billing.py`, which **no phase claims**. |
| `apps/api/routers/billing.py` | **unclaimed** | Phase 5 needs a narrow additive edit here (product-discrimination branch + workspace write). Per the rules this planner does **not** take an unclaimed-but-unlisted file unilaterally. |

**Resolution APPLIED 05-09-26 (M3, outer-PLAN consistency review):** the registry's Phase 5 claim now
reads `apps/api/routers/billing.py` — additive branch inside `gumroad_webhook` only — and the
`routers/webhooks.py` claim is dropped, along with the shared-file arbitration row for it. No other
phase touches either file, so the resolution was mechanical, exactly as predicted. **The
BLOCKED-justifying condition this conflict carried has been removed** from §Blockers That Would
Justify BLOCKED Status.

---

## Decisions Locked at Plan Time

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Outbound plan/period live on **`workspaces`** (`outbound_plan`, `outbound_period_end`), never on `users`. | INNOVATE decision 10 — limits attach to the Workspace. Keeps the two meters structurally unmixable. | Adding columns to `users` (would put both meters on one row and invite accidental coupling). |
| D2 | The webhook **discriminates by product identifier** and routes to one of two disjoint code paths; the existing path's behavior is byte-unchanged. | The existing inbound path has 12 passing integration tests; a shared mutation path is the exact "silent no-op" class this repo has been burned by twice. | A unified handler that branches late on tier name. |
| D3 | `OUTBOUND_PLANS` is added to `plans.ts` and **imported** by `pricing/page.tsx` for the outbound cards; the existing inbound local `PLANS` const in that file is left alone. | Minimal diff on a high-traffic public page; avoids an unrelated inbound refactor inside a billing-risk phase. | Refactoring inbound cards to import `plans.ts` too (correct eventually — recorded as a Test Infra / follow-up note, not done here). |
| D4 | Prices are **operator-configurable placeholders** rendered from `OUTBOUND_PLANS` until G-6 answers. | G-6 is a founder decision; the phase must not block on it. | Hardcoding a guessed price into three surfaces. |
| D5 | Credit exhaustion returns a distinct, non-402-colliding error for **paid provider steps only**; the mailbox send path is never consulted for outbound credits. | AC-18 explicitly: "never blocks mailbox sending". Sending is the customer's own infrastructure — Beam has no cost to meter. | A single global gate in front of every outbound action. |
| D6 | **No deliverability number is published anywhere** — not in copy, not in JSON-LD, not in the pricing table. | Research Leg B: Explee's "97%" is an infra metric with no bounce guarantee; a number Beam cannot guarantee becomes a refund argument. Sell provenance. | A "97%+ deliverability" style claim. |
| D7 | Legal copy (privacy/terms amendments, sub-processor list) is **drafted for counsel review** and shipped only after founder/counsel sign-off; the plan never asserts it is legal advice. | Beam is an independent controller per Leg D §3a; the wording carries real liability. | Shipping agent-drafted legal text directly. |

---

## Implementation Checklist

Atomic, ordered, each with its own gate. Run each step's gate before starting the next step
(per-section test-gate rule — do not batch gates to the end).

### Step A — Second Gumroad product + webhook routing

- [ ] **A1.** In `apps/api/config.py` **do not add settings** — Phase 2 owns that block. Confirm the
      outbound product permalink setting already exists there (Phase 2 claim). If absent, STOP and
      record a cross-phase gap in the phase report; do not create it here.
      *Gate:* `grep -n "outbound" apps/api/config.py` returns the permalink setting.
- [ ] **A2.** In `apps/api/routers/billing.py` (registry-claimed as of the 05-09-26 arbitration), add a
      pure helper `_gumroad_is_outbound_product(form) -> bool` that reads the product identifier
      field confirmed in RESEARCH and compares it to the configured outbound permalink. No I/O, no DB.
      *Gate:* `.venv/bin/python -m pytest tests/unit/test_outbound_plan_limits.py -m unit -q`
- [ ] **A3.** In `gumroad_webhook`, immediately after the existing token/seller auth block and the
      test-ping short-circuit, branch: if `_gumroad_is_outbound_product(form)` → call the new
      `_gumroad_apply_outbound(form, db)`; else fall through to today's code path **unmodified**.
      Do not reorder, rename, or reindent any existing line in the inbound path.
      *Gate:* `.venv/bin/python -m pytest tests/integration/test_gumroad_webhook.py -q` — all 12
      existing cases still pass, unchanged.
- [ ] **A4.** Implement `_gumroad_apply_outbound`: resolve email → owner `User` (reuse
      `_gumroad_find_user`, do not fork it) → resolve that user's Workspace via Phase 1's
      `workspace_access` helper → write `workspace.outbound_plan` (mapped from tier via the new
      `_gumroad_tier_to_outbound_plan`) and `workspace.outbound_period_end` (reuse
      `_gumroad_period_end`). **Never writes `User.plan`, `User.current_period_end`, or any inbound field.**
      *Gate:* `.venv/bin/python -m pytest tests/integration/test_outbound_billing_webhook.py -q`
- [ ] **A5.** Idempotency + lifecycle: replaying the identical Ping is a no-op; refund/`subscription_ended`
      revokes `outbound_plan` to the free outbound tier; cancellation keeps the plan until
      `outbound_period_end`; an unmapped tier is a logged no-op (mirror the existing inbound
      semantics exactly — read them, do not invent them).
      *Gate:* same command as A4; replay and revoke cases green.
- [ ] **A6.** Unmatched-user safety: an outbound Ping whose email matches no user is a logged no-op
      that returns 200 (never creates a bare workspace, never 500s — Gumroad retries on non-2xx).
      *Gate:* same command as A4.

### Step B — Outbound plan resolution + limits (`services/billing.py`, second appender)

- [ ] **B1.** Read `apps/api/services/billing.py` end-to-end and locate Phase 2's
      `PLAN_OUTBOUND_CREDITS` + `get_effective_outbound_plan` block. **Append below it. Never edit
      above it. Never touch `PLAN_LIMITS`, `PLAN_SITE_LIMITS`, `PLAN_SEAT_LIMITS`,
      `get_plan_limits`, `check_usage_allowed`, `increment_usage`, `reset_monthly_usage`.**
      *Gate:* `git diff apps/api/services/billing.py` shows only appended lines below Phase 2's block.
- [ ] **B2.** Add `get_outbound_credit_limit(outbound_plan) -> Optional[int]` reading
      `PLAN_OUTBOUND_CREDITS`, with the repo's established **fallback-to-most-restrictive-tier**
      posture for an unknown key (mirror `get_site_limit`'s docstring rationale verbatim in spirit:
      never grant more than we sold).
      *Gate:* `.venv/bin/python -m pytest tests/unit/test_outbound_plan_limits.py -m unit -q`
- [ ] **B3.** Add `get_effective_outbound_entitlement(workspace)` applying the same
      `ENTITLEMENT_GRACE` lapse semantics the inbound path uses, resolving a lapsed paid outbound
      plan down to the free outbound tier. Reuse the module's existing `ENTITLEMENT_GRACE` constant;
      do not redefine it.
      *Gate:* same as B2.
- [ ] **B4.** Add `check_outbound_credits_allowed(db, workspace_id)` and
      `increment_outbound_usage(db, workspace_id, action, cost)` operating **only** on the Phase 1/2
      outbound counters. Both are workspace-scoped; neither takes a `user_id`.
      *Gate:* `.venv/bin/python -m pytest tests/unit -m unit -q` (whole lane, catches accidental
      import-time breakage of the inbound path).
- [ ] **B5.** Add the drift-guard unit test in the repo's established style: `PLAN_OUTBOUND_CREDITS`
      keys match `OUTBOUND_PLANS` ids in `plans.ts` (read the TS file as text and parse the ids —
      same "comment + drift-guard test" pattern as `test_site_limit.py`, since there is no shared
      Python↔TS constant).
      *Gate:* same as B2.
- [ ] **B6.** Add the exhaustion error shape: a distinct code (e.g. `outbound_credits_exhausted`)
      with a customer-readable message naming the plan and the reset date. Consumed by the Phase
      2/3/4a paid paths via `check_outbound_credits_allowed`; **this phase adds the function and its
      tests, not the call sites** (those files belong to other phases).
      *Gate:* same as B2.

### Step C — Usage history surface

- [ ] **C1.** Create `apps/api/routers/outbound_usage.py`: `GET /api/v1/outbound/usage` — workspace-scoped
      (Phase 1 `workspace_access` gate), returns current period totals + a per-action history list
      (action kind, provider, cost, timestamp) read from the Phase 2 metering rows. **Read-only; no writes.**
      Flag-off ⇒ 404, matching the program's dark-by-default posture.
      *Gate:* `.venv/bin/python -m pytest tests/integration/test_outbound_billing_webhook.py -q`
      (add the usage cases to this file rather than creating a fourth test file).
- [ ] **C2.** Mount the router in `apps/api/main.py` — **append one block after Phase 4b's mount**,
      never reorder existing mounts.
      *Gate:* `.venv/bin/python -m pytest tests/ -m integration -q -k "outbound or gumroad or usage"`
- [ ] **C3.** Append the usage types to `apps/web/src/lib/api-types.ts` and the client method to
      `apps/web/src/lib/api.ts` — append-only, after Phase 4a's appends.
      *Gate:* `cd apps/web && npm run lint`
- [ ] **C4.** Create `apps/web/src/app/dashboard/outbound/usage/page.tsx`: current-period credit
      balance, per-action history table, and the exhaustion state's copy. **Per-paid-action visibility
      is the point — the customer must never pay blind.** Renders nothing (route absent) when the
      flag is off.
      *Gate:* `cd apps/web && npm run lint` + `npx tsc --noEmit` if the repo exposes it.

### Step D — Inbound isolation proof (the negative gate)

- [ ] **D1.** Create `tests/integration/test_inbound_meter_unchanged.py`: with the outbound flag **ON**
      and mock mode on, snapshot `users.monthly_identified_count`, `users.plan`,
      `users.current_period_end`, `users.billing_cycle_reset_at` and the per-site daily resolution
      budget state; run an outbound purchase → credit spend → exhaustion → mailbox send; re-read;
      assert **byte-identical**.
      *Gate:* `.venv/bin/python -m pytest tests/integration/test_inbound_meter_unchanged.py -q`
- [ ] **D2.** Add the non-vacuity assertion to the same file: the run must have *actually spent*
      outbound credits (assert the outbound counter moved and at least one usage row exists).
      A test that proves "nothing changed" because nothing happened is worthless — this repo has
      shipped that exact failure twice (icp_fit silent no-op, coop F-B).
      *Gate:* same as D1.
- [ ] **D3.** Add a static guard: assert `apps/api/services/billing.py` contains no assignment to
      `monthly_identified_count` outside the pre-existing inbound functions (simple source-text
      assertion in the unit lane, in the spirit of the repo's AST tripwire pattern).
      *Gate:* `.venv/bin/python -m pytest tests/unit/test_outbound_plan_limits.py -m unit -q`
- [ ] **D4.** Flag-off sweep (AC-19): with the flag OFF, assert `/api/v1/outbound/usage` 404s and the
      pricing page renders no outbound card.
      *Gate:* `.venv/bin/python -m pytest tests/ -m integration -q -k outbound` + `cd apps/web && npm run lint`

### Step E — Pricing + plan copy

- [ ] **E1.** Add `OUTBOUND_PLANS` to `apps/web/src/lib/plans.ts` (exported `OutboundPlan[]`:
      `id`, `name`, `monthly`, `yearly`, `credits`, `features`, `highlight`), with a header comment
      stating it is the **single source of truth** for outbound plan copy and that
      `PLAN_OUTBOUND_CREDITS` in `apps/api/services/billing.py` must stay in sync (drift-guarded by
      B5). Prices are the G-6 placeholders.
      *Gate:* `cd apps/web && npm run lint`
- [ ] **E2.** In `apps/web/src/app/pricing/page.tsx`, import `OUTBOUND_PLANS` and render a **second,
      visually separate section**: "Inbound (pixel)" vs "Outbound (no pixel)", each separately
      purchasable, with explicit copy that neither requires the other. The outbound section is
      omitted entirely when the flag is off. Leave the existing local inbound `PLANS` const untouched (D3).
      *Gate:* `cd apps/web && npm run lint`
- [ ] **E3.** Outbound-only customer experience (AC-1): audit `apps/web/src/app/dashboard/layout.tsx`
      nav and any pixel-install prompt for a **read-only** confirmation that a workspace with zero
      sites shows no pixel nag. **If a code change is required, do not make it here** — `layout.tsx`
      is not in this phase's blast radius; record it as a cross-phase gap in the phase report and
      surface it.
      *Gate:* documented read-only finding in the phase report; no diff.

### Step F — Legal + marketing copy + compliance surfaces

- [ ] **F1.** Draft the sub-processor list page content (a `/subprocessors` section within the
      existing static surfaces, or `apps/web/public/beam/privacy.html`): each sub-processor's name,
      purpose, data categories, region, and a **dated last-review** column. Must include, at minimum:
      Hunter, MillionVerifier, PDL, Apollo (OAuth), Google (Gmail/Workspace), Microsoft (365), plus
      the existing inbound providers. **Drafted for counsel review (D7).**
      *Gate:* manual read-through; recorded in the phase report; no automated gate.
- [ ] **F2.** Draft privacy + terms amendments in `apps/web/public/beam/privacy.html` and
      `apps/web/public/beam/terms.html`: Beam as **independent controller** of prospect records (Leg
      D §3a — Beam cannot inherit a provider's Article 14 notice); legitimate-interest basis for US
      B2B; the provenance disclosure commitment (source + date + provider shown per prospect and
      referenced in the first email); pointer to the sub-processor list; the CCPA "sale"/opt-out
      posture. **Drafted for counsel review — never presented as legal advice.**
      *Gate:* manual; recorded in the phase report.
- [ ] **F3.** Marketing copy pass across `apps/web/public/beam/index.html`,
      `apps/web/src/app/pricing/page.tsx` copy strings, and
      `marketing/beam-content-writer/references/product-facts.md`. Required claims:
      **"we send from your domain, not a burner"**, **"we show where every prospect came from"**,
      AI-drafts-you-approve. **Forbidden:** any deliverability percentage (D6); any "a human reads
      each email" claim; any auto-send implication (do not regress the RESOLVED
      `marketing-copy-reconciliation` note).
      *Gate:* `grep -rniE "deliverab|97%|auto-?send|sends automatically" apps/web/public/beam/index.html apps/web/src/app/pricing/page.tsx marketing/beam-content-writer/references/product-facts.md` returns no violating hit.
- [ ] **F4.** **Static price-drift check** (the known hazard): `apps/web/public/beam/index.html`
      carries JSON-LD `Offer` prices at :36-38 and visible `.pc-price` values at :1037/:1052/:1063,
      hand-maintained with a warning comment at :25. Verify all three surfaces
      (`plans.ts`, `pricing/page.tsx`, `index.html` JSON-LD + visible) agree, and extend the
      warning comment to name the outbound surfaces too. If Outbound is added to the JSON-LD, add it
      to **both** the JSON-LD and the visible cards or **neither**.
      *Gate:* manual diff of the three surfaces recorded in the phase report; `cd apps/web && npm run lint`.
- [ ] **F5.** Sitemap check: if a new `/subprocessors` route is introduced, confirm it is reachable
      and, if the repo maintains a sitemap, listed there.
      *Gate:* manual; recorded in the phase report.
- [ ] **F6.** **G-3 (SB 690) is copy-only.** Where the copy touches inbound legal risk, keep the
      wording conditional and dated; do not assert a settled status. No code.
      *Gate:* manual review recorded in the phase report.

### Step G — Operator deliverables (recorded, not executed by the agent)

- [ ] **G1.** Write the dated **supplier-consent diligence file** (one row per prospect-data
      supplier: what was asked, what was received, date, reviewer). Store it in the task folder as
      `phase-05-supplier-diligence_REF_05-09-26.md`. Rationale: Mobilewalla makes a *superficial*
      supplier review the violation itself — signing a DPA is not diligence (Leg D §60, §3e).
      *Gate:* file exists and is dated; recorded in the phase report.
- [ ] **G2.** Record the **G-2 data-broker posture** decision as an operator item in the phase report
      with all three options preserved verbatim for the founder:
      (A) written counsel opinion covering both the existing cross-tenant `beam_identity_graph` and
      planned outbound resale ← research-recommended;
      (B) proactive California registration as a trust badge;
      (C) design to the Vermont Act 171 carve-out (business/professional info excluded — the
      strongest carve-out, "probably NO" for a pure B2B professional-contact product).
      **The agent does not choose.** Public launch stays blocked until the founder answers.
      *Gate:* the three options appear in the phase report; no code.
- [ ] **G3.** Record the **needs-live-provider** Gumroad leg: a real sandbox/live purchase of the
      second product requires **founder double opt-in** and is not performed autonomously.
      *Gate:* named as a known-gap in the phase report and in the EVL handoff.

---

## Touchpoints

**Modified (narrow, additive):**
- `apps/api/services/billing.py` — append-only below Phase 2's outbound block
- `apps/api/routers/billing.py` — additive branch in `gumroad_webhook` (**registry-claimed as of the 05-09-26 arbitration**; the kickoff registry's `apps/api/routers/webhooks.py` claim is dropped)
- `apps/api/main.py` — one appended router mount
- `apps/web/src/lib/plans.ts` — `OUTBOUND_PLANS` addition
- `apps/web/src/app/pricing/page.tsx` — second SKU section
- `apps/web/src/lib/api-types.ts`, `apps/web/src/lib/api.ts` — appended types + client method
- `apps/web/public/beam/index.html`, `privacy.html`, `terms.html` — copy + JSON-LD
- `marketing/beam-content-writer/references/product-facts.md` — claims update

**Created:**
- `apps/api/routers/outbound_usage.py`
- `apps/web/src/app/dashboard/outbound/usage/page.tsx`
- `tests/unit/test_outbound_plan_limits.py`
- `tests/integration/test_outbound_billing_webhook.py`, `tests/integration/test_inbound_meter_unchanged.py`
- `phase-05-supplier-diligence_REF_05-09-26.md` (task folder)

**Read-only (never edited by this phase):**
- `apps/api/models/user.py`, `apps/api/models/workspace.py` (Phase 1), `apps/api/config.py` (Phase 2),
  `apps/web/src/app/dashboard/layout.tsx`, `apps/api/services/identity_classification.py`,
  `apps/api/services/campaign_sender.py`, every `engage_*` module.

---

## Public Contracts

**New**
- `GET /api/v1/outbound/usage` — workspace-scoped. Response: current-period outbound credit balance,
  limit, period end, and a per-action history array (`action`, `provider`, `cost`, `created_at`).
  Returns 404 when `outbound_prospecting_enabled` is off. No writes.
- `PLAN_OUTBOUND_CREDITS`-backed helpers in `apps/api/services/billing.py`:
  `get_outbound_credit_limit`, `get_effective_outbound_entitlement`,
  `check_outbound_credits_allowed`, `increment_outbound_usage` — all **workspace-scoped**, consumed
  by Phase 2/3/4a paid paths.
- Error code `outbound_credits_exhausted` — returned by paid provider steps only; never by any send path.
- `OUTBOUND_PLANS` exported from `apps/web/src/lib/plans.ts` — single source of truth for outbound
  plan names, placeholder prices, credit allowances, and feature copy.
- `/subprocessors` public page (if introduced as a route rather than a privacy.html section).

**Changed (additive only)**
- Gumroad Ping handler accepts a **second product permalink** and routes it to the outbound path.
  Field mapping (`UNVERIFIED — confirm in phase RESEARCH` for exact key names):
  | Gumroad form field | Consumed as |
  |---|---|
  | product identifier (permalink / product_id) | product discrimination — outbound vs inbound |
  | `email` | owner-user lookup → workspace resolution |
  | `variants[Tier]` / `tier_name` | outbound tier → `workspaces.outbound_plan` |
  | `price` | price-cents fallback for tier mapping |
  | `recurrence` | `workspaces.outbound_period_end` via `_gumroad_period_end` |
  | `subscription_id` | idempotency + revoke/cancel correlation |
  | `refunded` / `subscription_ended` / `cancelled` | revoke / keep-until-period-end semantics |
- The **existing inbound product path is byte-unchanged**; its 12 integration cases are a regression gate.

**Explicitly unchanged**
- `monthly_identified_count`, `PLAN_LIMITS`, `PLAN_SITE_LIMITS`, `PLAN_SEAT_LIMITS`,
  `daily_resolution_budget`, `User.plan`, `User.current_period_end`, every inbound billing route,
  Stripe/Lemon Squeezy legacy handlers.

---

## Test Tier Assignments

Context chain loaded: `process/context/all-context.md` → `process/context/tests/all-tests.md`
(full read, incl. Debugging Quick Reference, Playwright rules, Known Gaps) → existing blast-radius
test files discovered on disk (`tests/integration/test_gumroad_webhook.py`,
`test_billing_gumroad_routes.py`, `test_usage_limits.py`, `tests/unit/test_site_limit.py`,
`tests/unit/test_team_seats.py`, `apps/web/e2e/` inventory). Commands below are the repo's actual
lane commands, not inferred.

### Area: `apps/api/services/billing.py` — outbound limits (high-risk class: billing)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Outbound credit limit per tier + unknown-key falls back to most restrictive | `.venv/bin/python -m pytest tests/unit/test_outbound_plan_limits.py -m unit -q` | Limit table + fallback posture | Nothing about the DB or the webhook |
| Fully-Automated | Lapsed outbound plan resolves to free after `ENTITLEMENT_GRACE` | same command | Grace semantics mirror inbound | Real clock/timezone behavior in prod |
| Fully-Automated | Drift guard: `PLAN_OUTBOUND_CREDITS` keys == `OUTBOUND_PLANS` ids | same command | Python↔TS copy cannot silently diverge | That the *prices* are right (G-6) |
| Fully-Automated | Static guard: no `monthly_identified_count` assignment added | same command | Inbound counter untouched at source level | Runtime coupling via another module |

Failing stub (B2):
```
test("should return the tier's outbound credit limit and fall back to the most restrictive tier on an unknown key", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: outbound credit limit per tier + unknown-key fallback")
})
```
Failing stub (B3):
```
test("should resolve a lapsed paid outbound plan to the free outbound tier after ENTITLEMENT_GRACE", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: outbound entitlement grace semantics")
})
```
Failing stub (B5):
```
test("should keep PLAN_OUTBOUND_CREDITS keys identical to OUTBOUND_PLANS ids", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: Python-to-TS outbound plan drift guard")
})
```
Failing stub (D3):
```
test("should contain no assignment to monthly_identified_count outside the pre-existing inbound functions", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: inbound counter source-level tripwire")
})
```

### Area: Gumroad webhook — second product branch (high-risk class: billing)

Requires PG + Redis: `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` **before** the run
(never `which docker` — that check lies on this machine).

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Outbound Ping sets `workspaces.outbound_plan` + `outbound_period_end`; `User.plan` untouched | `.venv/bin/python -m pytest tests/integration/test_outbound_billing_webhook.py -q` | The mapping and the isolation, against a real DB | That a real Gumroad Ping carries these fields |
| Fully-Automated | Replay of the identical Ping is a no-op | same command | Idempotency | Gumroad's real retry cadence |
| Fully-Automated | Refund / `subscription_ended` revokes; cancellation keeps until period end | same command | Lifecycle parity with inbound | Dispute edge cases beyond the fixtures |
| Fully-Automated | Unknown email → logged no-op, HTTP 200 | same command | No 500 → no Gumroad retry storm; no orphan workspace | — |
| Fully-Automated | **Regression:** the 12 existing inbound cases still pass unchanged | `.venv/bin/python -m pytest tests/integration/test_gumroad_webhook.py -q` | The inbound path is byte-unchanged | — |
| Hybrid | Whole integration lane green with the outbound flag **ON** | precondition: PG `:5433` + Redis `:6379` listening (verify via `lsof`). `DATABASE_URL=postgresql+asyncpg://…@localhost:5433/… .venv/bin/python -m pytest tests/ -m integration -q` | No cross-lane breakage under flag-ON | Production data shapes |
| Agent-Probe | Live/sandbox Gumroad purchase of the second product end-to-end | **needs-live-provider — founder double opt-in required.** Buy the outbound product in Gumroad sandbox/live; capture the raw Ping; confirm the product identifier field name and the workspace write | The real payload shape (closes the three UNVERIFIED items) | Cannot be automated; billed/live |

Failing stub (A4):
```
test("should set workspaces.outbound_plan and outbound_period_end from an outbound Gumroad Ping without touching User.plan", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: outbound Ping to workspace mapping")
})
```
Failing stub (A5):
```
test("should no-op on replay and revoke the outbound plan on refund or subscription_ended", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: outbound webhook idempotency and revoke lifecycle")
})
```
Failing stub (A3 regression):
```
test("should leave all twelve existing inbound Gumroad webhook cases passing unchanged", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: inbound Gumroad path regression gate")
})
```

### Area: Inbound-meter isolation (the negative gate)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Full outbound journey (flag ON, mock ON) leaves every inbound counter byte-identical | `.venv/bin/python -m pytest tests/integration/test_inbound_meter_unchanged.py -q` | AC-18's core negative claim against a real DB | Behavior under real provider latency |
| Fully-Automated | Non-vacuity: the run actually spent outbound credits and wrote usage rows | same command | The "nothing changed" result is meaningful, not empty | — |
| Fully-Automated | Exhaustion stops paid steps; a mailbox send still succeeds | same command | AC-18's "never blocks sending" clause | Real mailbox provider behavior (Phase 4a/4b) |

Failing stub (D1):
```
test("should leave monthly_identified_count, plan, current_period_end and the daily resolution budget byte-identical after a full outbound journey", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: inbound meter isolation")
})
```
Failing stub (D2):
```
test("should have actually spent outbound credits and written usage rows during the isolation run", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: isolation-test non-vacuity assertion")
})
```

### Area: Usage history endpoint + screen

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | Usage endpoint returns balance + per-action history, workspace-scoped; foreign workspace 404s | `.venv/bin/python -m pytest tests/integration/test_outbound_billing_webhook.py -q` (usage cases) | Tenancy + payload shape | Rendering |
| Fully-Automated | Flag off ⇒ endpoint 404 (AC-19) | `.venv/bin/python -m pytest tests/ -m integration -q -k outbound` | Dark-by-default on the API surface | The web surface |
| Fully-Automated | Web lint/type-check clean | `cd apps/web && npm run lint` | No type or lint regression | Visual correctness |
| Agent-Probe | Usage screen shows per-paid-action cost so the customer never pays blind; exhaustion state reads clearly | Open `/dashboard/outbound/usage` with the flag on and a spent workspace; judge clarity of the balance, the per-action rows, and the exhaustion message | Comprehensibility | Anything automatable |
| Known-Gap | Billing e2e in Playwright | — | — | **No billing e2e exists in this repo** (`all-tests.md` §Known Gaps: "no e2e for billing or exports") and the repo-wide **Playwright DB fixture-seeding** harness is still missing (`e2e/auth.setup.ts` already handles authentication — see the 05-09-26 arbitration, log item D2). Backlog stub required; the usage-screen gate stays **CONDITIONAL** on the Agent-Probe above until an authed billing e2e lands. |

Failing stub (C1):
```
test("should return the workspace's outbound credit balance and per-action history and 404 for a foreign workspace", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: outbound usage endpoint tenancy and payload")
})
```
Failing stub (D4):
```
test("should return 404 from the outbound usage endpoint when the outbound flag is off", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: flag-off dark surface")
})
```

### Area: Pricing, marketing and legal copy

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | No forbidden claim anywhere in the copy surfaces | `grep -rniE "deliverab\|97%\|auto-?send\|sends automatically" apps/web/public/beam/index.html apps/web/src/app/pricing/page.tsx marketing/beam-content-writer/references/product-facts.md` returns nothing | D6 + the anti-auto-send posture hold mechanically | Tone and persuasiveness |
| Fully-Automated | Web lint clean after the pricing edit | `cd apps/web && npm run lint` | No build regression on a public page | Layout |
| Agent-Probe | Two-SKU presentation reads as two separately purchasable products; an outbound-only buyer sees no pixel requirement | Load `/pricing` with the flag on; judge whether Inbound-vs-Outbound separation and independence are unambiguous | AC-1's copy leg | The dashboard's actual pixel-nag behavior (Step E3 is read-only) |
| Agent-Probe | Static price-drift: `plans.ts` vs `pricing/page.tsx` vs `index.html` JSON-LD (:36-38) vs visible `.pc-price` (:1037/:1052/:1063) all agree | Read all four surfaces side by side; record the comparison in the phase report | Drift is caught at this point in time | Future drift — hand-maintained by design |
| Known-Gap | Automated price-drift guard across TS + static HTML | — | — | No build-time injection exists (`index.html:25` says so explicitly); an automated guard is out of this phase's blast radius. **Backlog stub required; the drift gate stays CONDITIONAL on the Agent-Probe above.** |
| Known-Gap | Legal sufficiency of the privacy/terms amendments and the sub-processor list | — | — | Requires counsel (D7). **Backlog/operator item; the NFR-20 gate stays CONDITIONAL until counsel signs off.** |

---

## Gap Resolution Options

| Gap | Resolution options |
|---|---|
| No billing e2e (Playwright) — usage screen and pricing flow unproven in a browser | A) Write `apps/web/e2e/billing-outbound.spec.ts` — blocked on Playwright DB fixture seeding (not auth: `e2e/auth.setup.ts` already authenticates), ~1 day once seeding lands. B) Extend the shared seeding backlog item `playwright-db-fixture-seeding_NOTE_05-09-26.md` to cover billing. **C) Accept as known-gap for this phase** — the API surface is fully automated and the screen has an Agent-Probe; the residual is rendering only ← recommended. D) Backlog stub `process/features/outbound-prospecting/backlog/billing-e2e-and-price-drift-guard_NOTE_05-09-26.md` ← **required regardless of A/B/C**; created at the 05-09-26 arbitration, and it also carries the price-drift item below. |
| Real Gumroad second-product payload shape unverified | A) Record a sandbox Ping and commit it as a fixture — needs founder opt-in. B) — . C) Accept as known-gap with fixture-based proof and a named residual ← recommended until opt-in. D) Backlog stub `process/features/outbound-prospecting/backlog/billing-e2e-and-price-drift-guard_NOTE_05-09-26.md` ← required; the live-Gumroad probe scenario is recorded in the same stub under its founder-double-opt-in section. |
| Price drift across 4 hand-maintained surfaces | A) Write a Node drift-guard script comparing `plans.ts` against `index.html` JSON-LD (~2h) — out of this phase's blast radius. B) Add build-time injection into the static page — a build-system change, clearly out of scope. C) Accept as known-gap with the Agent-Probe comparison recorded ← recommended. D) Backlog stub `process/features/outbound-prospecting/backlog/billing-e2e-and-price-drift-guard_NOTE_05-09-26.md` ← required; one combined stub covers both the billing-e2e and price-drift items. |
| Legal copy sufficiency (NFR-20) | A) — . B) — . C) Accept as CONDITIONAL pending counsel — the artifacts exist and are dated; sign-off is an operator gate ← recommended. D) Operator item recorded in the phase report (G-2/G-3 alongside) ← required. |
| `pricing/page.tsx` inbound cards still duplicate `plans.ts` | A) Refactor to import `plans.ts` (~1h) — deliberately rejected as D3 (unrelated inbound refactor inside a billing-risk phase). B) — . C) Accept ← recommended. D) Backlog stub `pricing-page-plans-consolidation_NOTE_05-09-26.md` ← required. |

## Missing Test Areas

| Area | Why untestable in this plan | Resolution chosen |
|---|---|---|
| Real Gumroad transaction lifecycle | Billed live provider; founder double opt-in required | Agent-Probe with opt-in, else backlog `billing-e2e-and-price-drift-guard_NOTE_05-09-26.md` |
| Authed billing UI flow | The repo-wide gap is **Playwright DB fixture seeding**, not auth — `apps/web/e2e/auth.setup.ts` already provides an authed session (05-09-26 arbitration, log item D2) | Backlog `billing-e2e-and-price-drift-guard_NOTE_05-09-26.md` + shared `playwright-db-fixture-seeding_NOTE_05-09-26.md` |
| Legal adequacy of drafted copy | Requires counsel, not a test | Operator item (G-2, D7) |
| Outbound-only dashboard pixel-nag absence | `dashboard/layout.tsx` is outside this phase's blast radius | Read-only finding in the phase report; cross-phase gap surfaced |

---

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| `tests/integration/test_inbound_meter_unchanged.py` — inbound counters byte-identical after a full outbound journey (flag ON, mock ON), with the non-vacuity assertion | Fully-Automated | **AC-18** — `proven by:` inbound-meter-isolation integration test; `strategy: Fully-Automated` |
| Exhaustion stops paid provider steps with `outbound_credits_exhausted`; a mailbox send in the same run still succeeds | Fully-Automated | **AC-18** (exhaustion clause) — `proven by:` exhaustion case in `test_inbound_meter_unchanged.py`; `strategy: Fully-Automated` |
| `tests/unit/test_outbound_plan_limits.py` — per-tier limits, restrictive fallback, grace, Python↔TS drift guard, `monthly_identified_count` source tripwire | Fully-Automated | **AC-18** (separate meter with its own limits) — `proven by:` outbound plan-limit unit suite; `strategy: Fully-Automated` |
| `tests/integration/test_outbound_billing_webhook.py` — outbound Ping writes `outbound_plan`/`outbound_period_end`, `User.plan` untouched; replay no-op; revoke/cancel lifecycle; unknown email 200 no-op; usage endpoint tenancy | Fully-Automated | **AC-1 (SKU leg)** — `proven by:` outbound billing webhook integration suite; `strategy: Fully-Automated` |
| `tests/integration/test_gumroad_webhook.py` — all 12 pre-existing inbound cases pass unchanged | Fully-Automated | **AC-18** (inbound path unchanged) — `proven by:` inbound Gumroad regression suite; `strategy: Fully-Automated` |
| Flag OFF ⇒ `/api/v1/outbound/usage` 404 and no outbound pricing/plan/usage surface renders | Fully-Automated | **AC-19** — `proven by:` flag-off sweep (`pytest -m integration -k outbound` + `npm run lint`); `strategy: Fully-Automated` |
| Full integration lane green with the outbound flag ON against real local PG `:5433` + Redis `:6379` | Hybrid | **AC-19** (flag-ON journey against real infra) — `proven by:` flag-ON integration lane; `strategy: Hybrid` |
| Copy grep: no deliverability number, no auto-send implication, in any of the 3 copy surfaces | Fully-Automated | **NFR-20** (honest-claims leg) + D6 — `proven by:` forbidden-claim grep gate; `strategy: Fully-Automated` |
| Two-SKU presentation reads as two independently purchasable products; outbound-only buyer sees no pixel requirement | Agent-Probe | **AC-1** (presentation leg) — `proven by:` pricing-page two-SKU probe; `strategy: Agent-Probe` |
| Usage screen shows per-paid-action cost and a clear exhaustion state | Agent-Probe | **AC-18** (usage-history leg) — `proven by:` usage-screen clarity probe; `strategy: Agent-Probe` |
| Price agreement across `plans.ts` / `pricing/page.tsx` / `index.html` JSON-LD / visible `.pc-price` | Agent-Probe | **AC-1** (pricing-surface truthfulness) — `proven by:` four-surface drift comparison; `strategy: Agent-Probe` |
| Sub-processor list published with dated last-review; dated supplier-diligence file written | Agent-Probe | **NFR-20** — `proven by:` sub-processor + diligence artifact review; `strategy: Agent-Probe` |
| Live/sandbox Gumroad purchase of the second product | Agent-Probe (needs-live-provider, founder double opt-in) | **AC-1 (SKU leg, live)** — `proven by:` live Gumroad purchase probe; `strategy: Agent-Probe` |

**Residuals kept CONDITIONAL (vacuous-green ban):** the billing e2e gap, the automated price-drift
guard, and counsel sign-off on the legal copy are **Known-Gap residuals, not proving strategies**.
Each has a required backlog stub (see Gap Resolution Options) and its associated gate stays
**CONDITIONAL** — no behavior in this phase may be declared PASS on a Known-Gap alone.

---

## Test Infra Improvement Notes

1. **Billing e2e is absent repo-wide** (`process/context/tests/all-tests.md` §Known Gaps: "no e2e for
   billing or exports"), and it is blocked behind the same missing harness that already blocks the
   privacy-hold Clear e2e. **Naming correction (05-09-26 arbitration, log item D2): that harness is
   Playwright DB fixture seeding, not a Clerk auth harness** — `apps/web/e2e/auth.setup.ts` already
   logs in and stores a token, so authentication is solved; seeded database state is not. This phase
   adds the first outbound billing UI — the argument for building the seeding harness is now
   stronger. Shared backlog stub: `backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md`.
2. **Recorded Gumroad Ping fixtures.** `tests/integration/test_gumroad_webhook.py` builds payloads
   by hand. Once a real second-product Ping is captured (Agent-Probe, founder opt-in), commit it as
   a fixture — hand-built payloads are the exact class of test that hid the ip-org as2org
   camelCase/snake_case bug. Recommend a small `tests/fixtures/gumroad/` directory.
3. **No automated Python↔TS↔static-HTML price-drift guard.** Three surfaces are hand-maintained and
   `index.html:25` documents that fact. B5 adds a Python↔TS drift test; the static HTML leg remains
   manual. A Node script comparing `plans.ts` against the JSON-LD offers would close it.
4. **The integration lane builds its schema with `create_all`, never alembic.** This phase ships no
   migration, so it is not exposed — but any future outbound billing column must remember that
   migration-only DDL is invisible to the integration lane (the coop F-B / partial-index lesson).

---

## Phase Completion Rules

- Code-complete with gates unrun = 🔨 CODE DONE.
- Public launch of the SKU is an **operator action gated on G-2** and is explicitly not part of ✅ VERIFIED for this phase.
- A live Gumroad transaction is needs-live-provider; otherwise the webhook is proven against recorded payload fixtures and the live leg is a named known-gap.
- A phase status of ✅ VERIFIED requires: every Fully-Automated gate green, the Hybrid flag-ON lane
  green against real local infra, every Agent-Probe judged and recorded, every Known-Gap carrying a
  written backlog stub, and user confirmation.
- **Flag-OFF-only evidence is vacuous** (this repo has been burned twice: ip-org G8/G10 and the
  icp_fit silent no-op). The flag-ON run against real infra is mandatory.

---

## Acceptance Criteria (phase-level)

- An Outbound-only purchase yields a workspace with zero sites and no pixel prompt anywhere.
- Outbound credit limits are enforced from the workspace's outbound plan, independently of the inbound plan.
- Credit exhaustion stops paid provider actions with a clear message and does **not** stop mailbox sends.
- No inbound counter or budget moves as a result of any outbound activity.
- With the flag off, no outbound pricing, plan or usage surface renders.
- The sub-processor list is published with a dated last-review; the supplier-diligence file exists and is dated.
- No published deliverability number, no auto-send implication, on any copy surface.

---

## Exit Gate

```bash
# Preflight — never use `which docker`
lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'

.venv/bin/python -m pytest tests/unit -m unit -q
DATABASE_URL=postgresql+asyncpg://...@localhost:5433/... .venv/bin/python -m pytest tests/ -m integration -q
cd apps/web && npm run lint
grep -rniE "deliverab|97%|auto-?send|sends automatically" \
  apps/web/public/beam/index.html apps/web/src/app/pricing/page.tsx \
  marketing/beam-content-writer/references/product-facts.md
# Expected: 0 failed; the inbound-meter-unchanged test green with the outbound flag ON;
# the grep returns no violating hit
```

- All checklist items checked; phase report written; supplier-diligence file dated and recorded;
  every Known-Gap has a backlog stub; the G-2 three-option decision is recorded for the founder.

---

## Blockers That Would Justify BLOCKED Status

- G-2 returns an opinion that forbids the outbound model as designed (→ hard stop, escalate to founder; this is a program-level decision, not a phase fix).
- Gumroad cannot express the add-on relationship required (→ feasibility probe before redesign).
- Phase 2's `PLAN_OUTBOUND_CREDITS` block is absent from `apps/api/services/billing.py` at EXECUTE time (entry-gate failure — Phase 5 is an appender, not a creator).

---

## Phase Loop Progress

`R → I → P → PVL → E → EVL → UP` (SKIPS SPEC).

- [ ] 1. RESEARCH — research-agent: prior phase reports read; test context loaded; plan drift checked; the three UNVERIFIED Gumroad items resolved
- [ ] 2. INNOVATE — innovate-agent: approach decided; Decision Summary written
- [ ] 3. PLAN-SUPPLEMENT — plan-agent: phase plan updated (or "n/a — research clean")
- [ ] 4. PVL — vc-validate-agent: full V1-V7; validate-contract written
- [ ] 5. EXECUTE — checklist done; per-section test gates green
- [ ] 6. EVL — gates green; follow-up stubs registered; EVL HANDOFF SUMMARY written
- [ ] 7. UPDATE PROCESS — phase report written, umbrella state updated, commit done

**Validate-contract required before execute.**

---

## Strategy Recommendation (vc-agent-strategy-compare, per-phase)

Score 5/7 (S1, S2 — billing surface, S4, S6, S7). **Recommended: parallel subagents — 2 legs**:
(1) billing/webhook/limits/usage backend (`vc-execute-agent`, **opus** — billing is a high-risk
class), (2) pricing/plans/marketing copy surfaces (`vc-execute-agent`, **fable** — prose and static
copy). Disjoint files; `api-types.ts`/`api.ts` owned by leg 1. PVL: 2 `vc-validate-agent` legs
(**fable**) — one adversarial on "find any path where outbound activity moves an inbound counter",
one on copy-vs-code claim accuracy. Rejected: sequential (copy work needlessly serialized behind
billing); agent team (no mid-run coordination need — the two legs share no file).

---

## Resume and Execution Handoff

1. **Selected plan file path:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-05-billing-sku-copy_PLAN_05-09-26.md`
2. **Last completed step:** not started (plan authored at outer PLAN, 05-09-26)
3. **Validate-contract status:** pending — vc-validate-agent has not run for this phase
4. **Supporting context loaded:** `process/context/all-context.md`; `process/context/tests/all-tests.md`
   (full, incl. Debugging Quick Reference + Known Gaps); the program SPEC, INNOVATE decisions,
   research index and Legs B + D; `phase-blast-radius-registry.md`; source reads of
   `apps/api/services/billing.py`, `apps/api/routers/{billing,webhooks}.py`, `apps/api/config.py`
   Gumroad block, `apps/web/src/lib/plans.ts`, `apps/web/src/app/pricing/page.tsx`,
   `apps/web/public/beam/index.html`, and the existing billing test files
5. **Next step for a fresh agent:** spawn `vc-research-agent` for Phase 5 RESEARCH (loop step 1) with
   two mandatory objectives — (a) resolve the three `UNVERIFIED` Gumroad payload questions, and
   (b) confirm Phase 2's `PLAN_OUTBOUND_CREDITS` block and Phase 1's `workspaces.outbound_plan` /
   `outbound_period_end` columns exist on disk. **The `routers/webhooks.py` vs `routers/billing.py`
   blast-radius conflict was arbitrated on 05-09-26 in favour of `routers/billing.py` and is no
   longer an EXECUTE precondition.**

---

## Validate Contract

vc-validate-agent writes this section
