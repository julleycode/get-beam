---
name: note:engage-linkedin-social-key-erasure
description: "KG-3 — contacts on LinkedIn and other platforms are not keyed, because their key could not be erased."
date: 17-08-26
feature: campaigns-outreach
metadata:
  node_type: memory
  type: report
  feature: campaigns-outreach
  phase: phase-2
---

# KG-3 — X/Twitter is the only keyed platform

**Status:** open known-gap, registered at Phase 2 EXECUTE (24-12-26).

**Gap.** `EnrichmentProfile` stores a LinkedIn URL, not a handle, so the erasure side cannot
derive the key the write side would use.

**Behavior today.** `derive_author_bidx` returns None for every platform except X. No
memory or contact key is stored elsewhere, so nothing un-erasable exists. The cost is that
non-X replies never produce a positive rate.

**Fix.** Define one LinkedIn identifier available on both sides, extend
`derive_author_bidx`, and add erasure tests before enabling the write.
