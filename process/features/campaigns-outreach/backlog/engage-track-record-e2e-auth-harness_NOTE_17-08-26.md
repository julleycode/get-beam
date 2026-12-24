---
name: note:engage-track-record-e2e-auth-harness
description: "KG-4 — the dashboard track-record panel has no browser test because the Clerk Playwright harness does not exist."
date: 17-08-26
feature: campaigns-outreach
metadata:
  node_type: memory
  type: report
  feature: campaigns-outreach
  phase: phase-2
---

# KG-4 — track-record panel has no browser test

**Status:** open known-gap, registered at Phase 2 EXECUTE (24-12-26).

**Gap.** The panel is behind Clerk sign-in and there is no Playwright auth harness, the same
blocker as the billing, exports and visitors specs.

**Covered.** API endpoint (integration), rate formatting (vitest), lint and types.
**Not covered.** Rendering, the site picker, and that the panel is hidden when
measurement is off.

**Fix.** Unskip with the shared auth harness.
