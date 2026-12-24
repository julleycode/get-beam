---
name: note:engage-memory-handle-rename-drift
description: "KG-1 — a contact who renames their X handle can leave engagement keys an erasure request cannot reach."
date: 17-08-26
feature: campaigns-outreach
metadata:
  node_type: memory
  type: report
  feature: campaigns-outreach
  phase: phase-2
---

# KG-1 — handle-rename drift

**Status:** open known-gap, registered at Phase 2 EXECUTE (24-12-26).

**Gap.** Contact keys are a blind index of the X handle, and handles can change. After a
rename, an erasure request carries the new handle, so older rows no longer match on it.

**What still works.** `engage_contact_memory` is also matched by email, and the sweep uses
those rows to find the old handle key for `engage_outcomes`. Rows for a renamed contact
with no memory row (no email link) stay unreachable.

**Accepted by:** the owner, 17-08-26 (see the task folder's acceptances note).

**Fix.** Store the platform's immutable author id on `Post` at sync time and key on that.
Existing keys cannot be converted; they would have to be cleared.
