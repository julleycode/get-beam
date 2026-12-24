---
name: note:engage-forged-positives-and-handle-only-erasure
description: "Two open engage-learning gaps: a social contact who was never a visitor cannot be erased by handle, and positive outcomes can be forged or misattributed (blocks any autonomy gate)."
date: 24-12-26
feature: campaigns-outreach
metadata:
  node_type: memory
  type: report
  feature: campaigns-outreach
  phase: phase-3b
---

# Engage learning: two gaps left open on purpose

**Status:** open. Found in the review of Phases 2 and 3a. Not fixed on `engage-learning-fixes`.

## 1. A contact who was never a visitor cannot be erased by handle

**Gap.** An erasure request starts from a visitor on a site. With `engage_memory_enabled` ON,
`engage_outcomes.contact_bidx` is stored for any X author Beam replied to, visitor or not.
If that person asks to be erased by handle, nothing can create the request. The key stays,
and new ones keep being minted.

**What already works.** The sweep accepts a request that carries only `author_bidx_list`
(`test_erasure_deletes_memory_for_author_bidx_only_request`). Only the way in is missing.

**Fix.** An operator-only action that takes an X handle, derives the key with
`derive_author_bidx` and queues the request. Decide first how a requester proves they own
the handle.

**Needed before:** `engage_memory_enabled` is turned ON.

## 2. Positive outcomes can be forged or credited to the wrong person

**Gap.** Both positive signals come from outside and are not verified:

- `reply_received`: any account can reply to Beam's reply. The outcome is credited to the
  author of the original post, not to whoever replied. Only the site's own connected
  account is excluded.
- `attributed_visit`: `beam_` tags are visible in public replies, and ingest is public and
  unauthenticated. Anyone can click the link, or post the tag with invented visitor ids.

Counting distinct contacts limits the damage: many events on one post still count as one
contact. It does not stop someone spreading them over many posts.

**Effect today.** With `engage_outcome_learning_enabled` ON, bad data can skew which reply
approach is suggested. A human still approves every send.

**Blocks Phase 3b.** This must be resolved before any autonomy gate relies on these rates.

**Possible fixes.** Count a reply only when its `author_id` is the original post's author
(this needs the author id stored on `Post`, as in
`engage-memory-handle-rename-drift_NOTE_17-08-26.md`). Leave visits out of the rate the
autonomy gate reads, or require independent evidence for them. The accrual cap in
`engage-playbook-accrual-rate-cap_NOTE_17-08-26.md` helps but is not enough alone.
