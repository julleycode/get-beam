---
name: note:engage-track-record-segment-dimension
description: "KG-2: the per-playbook track record has no segment dimension."
date: 17-08-26
feature: campaigns-outreach
metadata:
  node_type: memory
  type: report
  feature: campaigns-outreach
  phase: phase-2
---

# Track record is per playbook, not per segment

**Status:** open known-gap, accepted before EXECUTE. Written at EXECUTE 24-12-26.
**Origin:** engage-learning-agent Phase 2.

SPEC AC-8 and AC-11 imply a track record per segment. Drafts and outcomes carry no segment, so
`compute_track_record()` groups by site and strategy only, and the Phase 3b gate will key the same way.

**Fix idea:** put a segment on `Draft` at generation time, then add it to the GROUP BY.
