---
name: note:engage-track-record-e2e-auth-harness
description: "KG-4: the dashboard track-record panel has no e2e lane to prove that it renders."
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
integration tests. The panel is `apps/web/src/components/engage-track-record.tsx`; it renders nothing on
404. Only its number formatting is unit-tested.

- Proving that it renders needs the repo-wide Clerk Playwright auth harness, which does not exist yet.
