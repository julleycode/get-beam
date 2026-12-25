---
name: note:engage-linkedin-social-key-erasure
description: "KG-3: LinkedIn contacts get no engage memory because no erasable key can be derived."
date: 17-08-26
feature: campaigns-outreach
metadata:
  node_type: memory
  type: report
  feature: campaigns-outreach
  phase: phase-2
---

# LinkedIn contacts are not remembered

**Status:** open known-gap, accepted before EXECUTE. Written at EXECUTE 24-12-26.
**Origin:** engage-learning-agent Phase 2.

`EnrichmentProfile` stores `linkedin_url`, not a handle, so the erasure enqueue cannot rebuild the key
a LinkedIn reply would have been written under. `contact_key()` therefore returns None for every
platform except X/Twitter: no memory row and no `contact_bidx`.

**Fix idea:** normalize both sides to the public profile slug, add LinkedIn to `contact_key()`, and
collect that key in `graph_erasure._collect_match_keys` in the same change.
