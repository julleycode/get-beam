---
name: note:engage-memory-handle-rename-drift
description: "KG-1: a contact who renames their X handle leaves engage rows an erasure request may not reach."
date: 17-08-26
feature: campaigns-outreach
metadata:
  node_type: memory
  type: report
  feature: campaigns-outreach
  phase: phase-2
---

# Renamed handles can leave un-erasable engage rows

**Status:** open known-gap, accepted before EXECUTE. Written at EXECUTE 24-12-26.
**Origin:** engage-learning-agent Phase 2.

`author_bidx` and `engage_outcomes.contact_bidx` are blind indexes of a handle, and a handle can
change. After a rename the erasure request computes a different key.

- `engage_contact_memory` rows are still reached when the request carries the same email
  (`email_bidx`), and the author keys found that way are added to the request.
- `engage_outcomes` rows under the old handle are missed unless a memory row links the two.

**Fix idea:** key on the platform's immutable author id. `Post` and `EnrichmentProfile` do not store
one today, so both would need a new column first.
