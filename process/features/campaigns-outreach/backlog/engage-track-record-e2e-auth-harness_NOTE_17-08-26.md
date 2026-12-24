---
name: note:engage-track-record-e2e-auth-harness
description: "KG-4: the dashboard track-record panel is not built, and has no e2e lane to prove it."
date: 17-08-26
feature: campaigns-outreach
metadata:
  node_type: memory
  type: report
  feature: campaigns-outreach
  phase: phase-2
---

# Dashboard track-record panel

**Status:** open known-gap, accepted before EXECUTE. Written at EXECUTE 24-12-26.
**Origin:** engage-learning-agent Phase 2.

`GET /api/v1/engagement/{site_id}/track-record` is live behind `engage_memory_enabled` and covered by
integration tests. The panel that would show it (plan step D5) was **not built** in the backend EXECUTE.

- Build the panel. It should render nothing on 404, like `components/outbound-card.tsx`.
- Proving that it renders needs the repo-wide Clerk Playwright auth harness, which does not exist yet.
