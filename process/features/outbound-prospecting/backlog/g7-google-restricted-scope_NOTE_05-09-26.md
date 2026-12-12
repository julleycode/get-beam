---
name: report:outbound-g7-google-restricted-scope
description: "G-7 operator gate — Google restricted-scope OAuth verification for the outbound mailbox read consent; blocks only Phase 4b's LIVE automatic reply/bounce halt leg"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: report
  feature: outbound-prospecting
  phase: phase-4b
---

# G-7 — Google restricted-scope verification (outbound mailbox read consent)

**Status:** open operator gate. Created at the outer-PLAN consistency review, 05-09-26.
**Deferred from:** `active/outbound-prospecting_02-09-26/phase-04b-mailbox-signals_PLAN_05-09-26.md`
§Gap Resolution / §Blockers.
**Acceptance criterion that defers to this note:** **AC-14** (automatic reply/bounce hard stop) —
its automatic half stays **CONDITIONAL** until the gate is granted. The manual-halt half is proven
by Phase 4a and is unaffected.
**Umbrella gate id:** G-7 (`outbound-prospecting-umbrella_PLAN_05-09-26.md` §Operator gates).

## What is blocked

Only the **live** reply/bounce polling leg. Reading Gmail thread metadata for messages Beam itself
sent still falls under Google's restricted-scope policy, which requires app verification plus (for
production) a third-party security assessment.

Not blocked, and must ship regardless: the Microsoft 365 provider, the complaint-monitor
auto-pause, the SPF/DKIM/DMARC pre-check, and the whole polling/classification code path behind its
own default-OFF flag with mock thread fixtures.

## Why it is not agent-work

Verification is a Google review process measured in weeks, requiring a published privacy policy, a
demo video, and a named responsible party. It is a founder/operator action end to end.

## Shipped behavior until granted

- Phase 4a's **manual** halt controls are the shipped behavior.
- Phase 4b's automatic-halt leg ships **flag-off**; its unit and integration gates run against mock
  thread fixtures, which is real evidence of the classification logic but not of live provider
  behavior.
- AC-14's automatic half is recorded as a named known-gap, gate **CONDITIONAL**, never PASS.

## Definition of done for this note

G-7 granted; the outbound consent screen shows the restricted scope in production; the live leg
re-tested with a real mailbox under founder double opt-in (see
`outbound-live-send-probe_NOTE_05-09-26.md`); AC-14 promoted from CONDITIONAL to PASS in the Phase
4b report.
