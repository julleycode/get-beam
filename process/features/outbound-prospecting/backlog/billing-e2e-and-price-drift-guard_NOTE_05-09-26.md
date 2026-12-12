---
name: report:outbound-billing-e2e-and-price-drift-guard
description: "Phase 5 residuals — no billing e2e exists repo-wide, real Gumroad second-product Ping payload unverified, and four hand-maintained price surfaces have no drift guard"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: report
  feature: outbound-prospecting
  phase: phase-5
---

# Billing e2e, live Gumroad payload, and price-drift guard

**Status:** open. Created at the outer-PLAN consistency review, 05-09-26.
**Defers from:** `active/outbound-prospecting_02-09-26/phase-05-billing-sku-copy_PLAN_05-09-26.md`
§Gap Resolution Options and §Missing Test Areas.
**Acceptance criterion:** **AC-18** (outbound credits metered separately; inbound counters never
move). Its mechanism is Fully-Automated in the integration lane; the residuals below are the browser
rendering, the live payload shape, and cross-surface price consistency.

## R1 — No billing e2e exists in this repo

`process/context/tests/all-tests.md` §Known Gaps: "no e2e for billing or exports". Phase 5 adds the
first outbound billing UI, which strengthens the case for building one.

Blocked on **Playwright DB fixture seeding**, not authentication — see
`playwright-db-fixture-seeding_NOTE_05-09-26.md`. The usage-screen gate stays **CONDITIONAL** behind
an Agent-Probe until an authed, seeded billing e2e lands.

Target spec when unblocked: `apps/web/e2e/billing-outbound.spec.ts`.

## R2 — Real Gumroad second-product Ping payload unverified

`tests/integration/test_gumroad_webhook.py` builds payloads by hand. The product-discrimination
branch Phase 5 adds keys on a product identifier field whose exact name in a live second-product
Ping is **UNVERIFIED** at plan time.

Requires a real Gumroad transaction → **founder double opt-in**, billed. When it is run, commit the
captured Ping as a fixture under `tests/fixtures/gumroad/`. Hand-built payloads are precisely the
class of test that hid the ip-org as2org shape bug.

Mitigation already in the plan: the branch is additive and the inbound path is byte-unchanged, with
all 12 existing `test_gumroad_webhook.py` cases as the regression gate — so a wrong field name fails
closed (outbound purchases are not recognised) rather than corrupting inbound billing.

## R3 — No price-drift guard across four hand-maintained surfaces

Prices are maintained by hand in:

1. `apps/api/services/billing.py` (`PLAN_OUTBOUND_CREDITS`)
2. `apps/web/src/lib/plans.ts` (`OUTBOUND_PLANS`)
3. `apps/web/src/app/pricing/page.tsx`
4. `apps/web/public/beam/index.html` — static JSON-LD, served at `/` via a `next.config.mjs` rewrite

Surface 4 is the dangerous one: it is a static file outside the React tree, and it has drifted
before (see the memory note on Beam marketing JSON-LD). Nothing mechanically compares the four.

Proposed fix, out of Phase 5's blast radius: a small Node script diffing `plans.ts` against the
`index.html` JSON-LD, wired into the validator suite. Phase 5 ships an Agent-Probe comparison
recorded in its report instead.

Note this residual gets worse at **G-6**, when placeholder prices are replaced with real ones across
all four surfaces at once.

## Definition of done

R1: a seeded billing e2e exists and the usage-screen gate is PASS. R2: a real Ping is captured and
committed as a fixture. R3: an automated drift guard runs in the validator suite, or the static
JSON-LD stops carrying prices.
