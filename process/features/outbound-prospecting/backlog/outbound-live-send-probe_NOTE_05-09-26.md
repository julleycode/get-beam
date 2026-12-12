---
name: report:outbound-live-send-probe
description: "Founder-double-opt-in probe scenarios: real Gmail/M365 outbound send + live Apollo/PDL provider calls — every needs-live-provider leg in the program, recorded so each is repeatable"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: report
  feature: outbound-prospecting
  phase: cross-phase
---

# Live-provider probes — outbound send and paid data calls

**Status:** open, blocked on **founder double opt-in** (billed and/or outward-facing).
Created at the outer-PLAN consistency review, 05-09-26.

Every leg below is `cost-class: needs-live-provider`. None may be dispatched by an agent on its own
authority — the umbrella's hard stops list "real mail to a real recipient" and "live billed provider
call" explicitly. This note exists so each probe is repeatable rather than re-derived.

## Legs

### L1 — Real Gmail send acceptance (Phase 4a, AC-12)
**Defers from:** `phase-04a-outreach-core_PLAN_05-09-26.md` §Gap Resolution ("Real Gmail acceptance
of our MIME").
**Scenario:** one approved single-step campaign, one contact whose address is a mailbox the founder
controls, sent from a connected Gmail account under the per-mailbox daily cap.
**Asserts:** the MIME is accepted; `List-Unsubscribe` + `List-Unsubscribe-Post` survive transit; the
one-click POST reaches `/unsubscribe` and suppresses; the source line and postal address render as
composed; the message does not land in spam from a warm mailbox.
**Never:** a recipient the founder does not control.

### L2 — Real M365 send + thread-metadata read (Phase 4b, AC-14)
**Defers from:** `phase-04b-mailbox-signals_PLAN_05-09-26.md`.
**Also gated on:** G-7 for the Gmail read half (`g7-google-restricted-scope_NOTE_05-09-26.md`).
**Scenario:** send via Graph to a founder-controlled mailbox, reply from it, confirm the poller
classifies the reply and halts remaining steps.
**Asserts:** reply and hard-bounce classification against real headers; no body is stored or logged;
polling touches only Beam-created thread ids.

### L3 — Live Apollo OAuth partner handshake (Phase 2, AC-5)
**Also gated on:** operator gate **G-4** (Apollo partner-app approval).
**Scenario:** one full connect → search → disconnect cycle on a real Apollo account.
**Asserts:** the documented OAuth endpoints match what was scaffolded; no `settings.apollo_api_key`
is read anywhere on the outbound path (the AST tripwire proves this statically, but the live run is
what proves the scaffolding is real).

### L4 — Live PDL search (Phase 2)
**Also gated on:** operator gate **G-1** (PDL written licensing confirmation).
**Scenario:** one small ICP search against the live PDL API.
**Asserts:** the real response shape matches the fixtures; the country field is populated often
enough for the jurisdiction fence to be usable rather than a blanket exclusion (umbrella Risk 3).

## Standing lesson this note carries

Hand-built fixtures hid a real defect once already in this repo (the ip-org as2org
camelCase-vs-snake_case bug: fixtures invented a shape, masking a 100 % skip rate). Whenever a leg
above is finally run, **commit the captured payload as a fixture** rather than leaving the
hand-written one in place.

## Definition of done

Each leg is either run once under explicit founder opt-in with its payload captured as a fixture, or
formally descoped. Until then every AC above stays CONDITIONAL, never PASS.
