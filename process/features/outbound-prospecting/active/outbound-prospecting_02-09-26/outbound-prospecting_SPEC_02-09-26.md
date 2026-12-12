---
name: spec:outbound-prospecting
description: "Program-level product-discovery SPEC for Beam's Outbound SKU — pixel-free prospecting via licensed providers (BYOK Apollo OAuth, Beam-owned Hunter/MillionVerifier/PDL), per-contact provenance as the marketed differentiator, campaign-level human approval, customer-mailbox sending, US-only launch, a new Workspace tenancy layer above Site, and a prospect store walled off from the cross-tenant identity graph"
date: 02-09-26
feature: outbound-prospecting
metadata:
  node_type: spec
  type: spec
  feature: outbound-prospecting
  status: locked — founder decisions 1–7 fixed 02-09-26
---

# Outbound Prospecting — Program SPEC

> **Program-level (umbrella) SPEC.** Written once in the outer loop; governs every inner phase of the program proposed in §Phase Program Recommendation. The inner loop never writes its own SPEC. Written for user review: plain language, no file paths, no library names, no schema, no code.

**TL;DR:** Beam gets a second, separately purchasable product — **Outbound** — that needs no pixel. A customer describes who they sell to, Beam finds matching people through licensed data providers, verifies every address before it can be sent to, shows the customer exactly where each prospect came from (and says so in the first email), and the customer approves the target list and every message template once per campaign. Mail goes out only from the customer's own Gmail or Microsoft mailbox, capped per day, US recipients only, with one-click unsubscribe and a postal address on every message. Prospect data lives in the customer's own workspace with an expiry and never enters Beam's shared identity graph. Inbound (the pixel product) is untouched. The honest pitch: outbound sells because US cold-email law is legible, not because it is lighter — and the pixel-free SKU is the one configuration that actually removes inbound legal exposure for that buyer.

---

## Summary

Today Beam only reaches people who already visited a customer's site. Outbound adds the other half: acquiring people the customer does *not* yet have. A customer buys "Outbound" on its own (no pixel) or alongside "Inbound." They define an ideal customer profile, Beam searches licensed providers for matching people, finds and verifies work emails, records the source of every field, and drafts a sequence. The customer approves the filter, the reviewed list, and every step's template; then Beam sends from the customer's own mailbox at a safe daily pace, halting per contact on any reply, bounce, or opt-out. Replies land in the customer's own inbox — Beam never answers. Launch is US recipients only; Germany and Vietnam are hard-blocked; the EU is off until a later phase. Outbound is metered on its own credit meter, never against inbound quotas. Underneath, a new **Workspace** becomes the customer's home so an outbound-only customer never needs a Site. The differentiator Beam will market is **provenance**: "for every prospect, we show you where the data came from, on what date, from which source — and we put that source in the first email." Later, the closed loop nobody ships — "a company visited your pricing page, here are three verified people there, approve and send from your Gmail" — becomes the reason to own both SKUs.

### Problem and why now

| Question | Answer |
|---|---|
| What is missing | Beam can only message people the pixel already saw. Customers with thin traffic, or who will not install a pixel, get no value. |
| Why the founder's original premise was half right | Outbound *is* easier to sell — CAN-SPAM is a twenty-year-old opt-out regime with no private right of action, so a US buyer's legal team has a template for it. It is *not* legally lighter: outbound imports data-broker, provider-licensing, and mailbox-provider obligations of its own. |
| What actually removes inbound exposure | Only the **pixel-free Outbound SKU** does — for that buyer, no fingerprint, no visitor record, no cross-tenant graph write ever happens. Bundling outbound onto the pixel would not reduce any risk. |
| Why now | The repo already holds ~80% of the plumbing (imported "phantom" contacts flow through segments, campaigns, suppression and approval unchanged). The blockers are policy — the emailability guard, pixel-keyed tenancy, inbound-only billing, and a transactional mail pipe whose terms forbid cold email — and those need a deliberate product decision, now made. |
| Market gap | The cheapest true inbound+outbound product is $20/seat (Unify); the next is $600/mo (Amplemarket). Beam's Free/Pro/Max already sits in that void. |

### Target users and the two SKUs

| SKU | Who buys it | Requires pixel? | What they get |
|---|---|---|---|
| **Inbound** (existing) | Site owners who want to know who visited and reach them | Yes | Unchanged. |
| **Outbound** (new) | Indie makers, DTC founders, solo B2B sellers who need pipeline they do not have | **No** | ICP search → verified emails → provenance → approved sequence → sent from their own mailbox. |
| Both | Customers who want warm outbound triggered by real visits (Phase 6) | Yes, for the inbound half | Visitor's company → verified ICP people at that company → approved draft referencing the visit. |

Inbound stays as-is; Outbound is additive; a pure-outbound customer never installs a pixel.

## User Stories / Jobs To Be Done

- **US-1 (outbound-only founder):** As a founder with no meaningful site traffic, I want to buy Outbound without installing a pixel, so that I can start building pipeline the day I sign up.
- **US-2 (ICP definition):** As a seller, I want to describe who I sell to (titles, seniority, company size, industry, US location) and see a ranked list of matching people, so that I target the right strangers instead of everyone.
- **US-3 (verified addresses only):** As a seller, I want every address to be verified before Beam lets me send to it, so that my own mailbox reputation is never burned by guesses.
- **US-4 (provenance):** As a seller, I want to see where each prospect's data came from — provider, date, which field, confidence, and when it expires — and have that source stated in the first email, so that I can honestly answer "how did you get my email?"
- **US-5 (Apollo BYOK):** As a seller who already pays for Apollo, I want to connect my own Apollo account through Apollo's official sign-in flow, so that my Apollo data and credits are used under my own agreement.
- **US-6 (campaign approval):** As a seller, I want to approve the ICP filter, the final reviewed list, and every step's message template once per campaign, so that nothing goes out I have not seen — without approving each individual email.
- **US-7 (own mailbox, own reputation):** As a seller, I want Beam to send from my own Gmail/Workspace or Microsoft 365 mailbox at a safe daily pace, so that I am the sender, replies come to me, and no burner domain is involved.
- **US-8 (hard stops):** As a seller, I want a contact's sequence to stop automatically the moment they reply, bounce, unsubscribe, or ask to be forgotten, so that I never follow up on someone who already answered or opted out.
- **US-9 (compliance by default):** As a seller, I want every message to carry one-click unsubscribe, my postal address, and honest headers without me remembering, so that I am CAN-SPAM compliant by construction.
- **US-10 (jurisdiction safety):** As a seller, I want Beam to refuse recipients outside the US at launch (and never send to Germany or Vietnam), so that I cannot accidentally break a stricter country's law.
- **US-11 (separate budget):** As a customer who also has Inbound, I want outbound credits to be their own meter, so that prospecting never eats my visitor-identification quota and I can see exactly what I spent on each.
- **US-12 (data privacy):** As a seller, I want my prospect data kept in my own workspace with an expiry and never mixed into Beam's shared identity graph, so that my purchased lists are mine and Beam's data-broker exposure stays minimal.
- **US-13 (team):** As a workspace owner with teammates, I want the same viewer/member roles I already have to apply to outbound lists and campaigns, so that I do not manage two permission systems.
- **US-14 (warm outbound, Phase 6):** As a customer with both SKUs, I want Beam to notice a company visiting my pricing page, find three verified ICP-matching people there, and draft a note referencing that visit for my approval, so that outbound is warm instead of cold.
- **US-15 (operator):** As the Beam operator, I want everything behind a default-OFF flag, working end-to-end in mock mode, with an audit trail of who approved what, so that I can ship dark, test without spending provider credits, and reconstruct any campaign later.
- **US-16 (prospect / data subject):** As someone Beam's customer emailed, I want one click to opt out and a way to have my data erased that cannot be undone by a re-import, so that "unsubscribe" means it.

## What The User Wants (Behavioral Outcomes)

Observable from the outside, in journey order:

1. **Pixel-free start.** Signing up for Outbound creates a workspace with zero sites. The dashboard never asks the outbound-only customer to install a pixel; inbound-only screens (visitors, sessions, site selector) are absent or empty rather than broken.
2. **Existing customers see no change.** On upgrade day, every existing customer lands in a default workspace that already contains all their sites, with all inbound behavior identical.
3. **ICP search with visible sourcing.** The customer sets filters and gets a candidate list. Each candidate shows the provider it came from and the retrieval date. No email address is shown as "verified" until it has passed verification; unknown or pattern-guessed addresses are labeled as such and cannot be sent to.
4. **Apollo connects only via Apollo's sign-in.** There is no Apollo API-key paste box anywhere. Customers without an Apollo account still get search through Beam's own licensed providers.
5. **Verification before sendable.** Every address passes a verification check before it can be added to a campaign. Failed/risky/catch-all addresses stay visibly unsendable.
6. **Provenance is first-class.** Each prospect has a "where this came from" record: provider, date, field, confidence, expiry. The first email in every sequence contains a plain-language source line generated from that record.
7. **One approval per campaign, three things approved.** Activating a campaign requires the customer to approve (a) the ICP filter, (b) the reviewed list as it stands, (c) every step's template. Nothing sends before all three are approved. Adding contacts or editing a step after approval re-requires approval for that piece.
8. **Personalization stays inside the template.** If the AI proposes a token that is not derived from an approved template, that message waits for human review; otherwise it is suppressed — it never sends silently.
9. **Own mailbox only, paced.** The customer connects Gmail/Workspace or Microsoft 365. Beam sends from that mailbox at a configurable cap between 30 and 50 per day per mailbox. If no mailbox is connected, the campaign cannot activate. Beam's own transactional mail service is never used for outbound.
10. **Replies are the customer's.** Replies arrive in the customer's own inbox. Beam does not read or answer them; the only thing Beam does with a reply signal is halt that contact's sequence.
11. **Hard stops per contact.** Reply, bounce, unsubscribe click, new suppression entry, or erasure request stops that contact's remaining steps immediately and visibly.
12. **Compliance footer always present.** Every outbound message carries one-click unsubscribe headers, a visible unsubscribe link, the customer's postal address, and a truthful From/Reply-To. A campaign cannot activate until the workspace has a postal address on file.
13. **Suppression checked at send time.** A suppression added after approval still blocks that contact. Beam also silently applies a cross-tenant, hash-only "never again" list; it is never shown or enumerable.
14. **US-only, DE/VN hard-blocked.** Contacts whose country is not the United States are excluded before approval with a clear reason. Germany and Vietnam are refused with no override anywhere. EU/EEA is off by default and shows "unavailable until a later release," not a toggle.
15. **Own meter.** An "Outbound credits" balance appears with its own plan limits and its own usage history. Searching, revealing, finding and verifying consume it; sending from the customer's own mailbox does not. Running out stops the paid steps with a clear message and never touches inbound counters.
16. **Data stays home and expires.** Prospect data is visible only within its workspace, shows an expiry, disappears (or is refreshed on demand) after it, and never appears in another workspace or in any shared Beam record.
17. **Teammates just work.** Viewers can see lists and campaigns; members can edit and approve; only the owner can connect billing or a mailbox — same roles as today.
18. **Dark by default, honest in mock.** With the flag off, no outbound screen, route, or credit exists. With mock mode on, the whole journey runs end-to-end with deterministic fake providers and no network.
19. **Warm outbound (Phase 6).** For a workspace with both SKUs, a qualifying visit surfaces "3 people at this company" with provenance; the draft references the visited page; approval and sending follow the exact same rules as cold outbound.

## Flow / State Diagram

### Happy path — cold outbound

```
[sign up / open dashboard]
        |
        v
{Outbound SKU active?} --no--> [outbound surfaces hidden]
        | yes
        v
[Workspace (0..n sites)] --> [connect mailbox (Gmail / M365 OAuth)] --> [postal address on file]
        |                                                                       |
        v                                                                       |
[define ICP filter] --> [search licensed providers] --> [candidate list + provenance]
        |                       |
        |                       +--> {country == US?} --no--> [excluded, reason shown; DE/VN: hard refuse]
        v
[find email] --> [verify] --> {verified?} --no--> [unsendable, labeled]
        | yes
        v
[reviewed list] --> [draft sequence steps from templates]
        |
        v
[approve: filter + list + every step template] --> {all three approved AND mailbox AND postal?}
        |                                                    | no --> [cannot activate]
        | yes                                                |
        v                                                    |
[send from customer mailbox, <= cap/day/mailbox] <-----------+
        |
        +--> before EACH send: {suppressed (tenant or hash-list)?} --yes--> [skip, log]
        +--> before EACH send: {token outside approved template?} --yes--> [hold for review / suppress]
        |
        v
[first email carries source line + unsubscribe + postal + honest headers]
        |
        v
[reply / bounce / opt-out / suppression / erasure] --> [contact sequence HALTED, visible]
        |
        v
[replies live in customer's own inbox; Beam does nothing further]
```

### Per-contact state

```
found --> verified --> in_list --> approved --> sending --> done
  |          |            |           |           |
  +-unverified/guessed --> unsendable (terminal until re-verified)
  +-non-US ------------> excluded (terminal for this launch)
  +-DE / VN -----------> refused (no override, ever)
  suppressed / opted-out / bounced / replied / erased --> halted (terminal; erasure = tombstone)
  ttl expired ---------> expired (hidden; re-query on demand mints a new provenance record)
```

### Tenancy on upgrade day

```
[every existing user] --> [gets exactly one default Workspace] --> [all their Sites re-parented under it]
[new Outbound-only user] --> [Workspace with zero Sites]
[team seat (owner-keyed today)] --> [grants the same viewer/member role on the owner's Workspace(s)]
```

## Acceptance Criteria (Testable Outcomes)

Scenario names come from the test-context routing done in RESEARCH (pytest unit lane, pytest integration lane with local Postgres + Redis, the disposable-container lane for migrations, Playwright e2e). Strategy tags: Fully-Automated / Hybrid / Agent-Probe. "Needs-container" is not a valid deferral in this repo.

- **AC-1 — Outbound-only signup needs no pixel.** A new customer with only the Outbound SKU lands in a workspace with zero sites, sees outbound surfaces, and is never prompted to install a pixel; inbound-only surfaces are absent, not erroring. **False if:** any outbound screen requires a site id or a site selector to render.
  - proven by: integration scenario `outbound_workspace_zero_sites_dashboard_and_routes` + e2e scenario `outbound-only onboarding hides pixel step` (Playwright, behind the Clerk auth-harness known-gap)
  - strategy: Hybrid (backend Fully-Automated; browser leg Hybrid)
- **AC-2 — Existing customers are backfilled invisibly.** After the upgrade migration, every existing user owns exactly one default workspace containing all of their sites, and the full existing integration lane passes unchanged. The migration applies and reverts cleanly from an empty database. **False if:** any pre-existing site-scoped test changes outcome, or any user ends up with zero or two default workspaces.
  - proven by: integration scenario `workspace_backfill_one_default_per_user_all_sites_reparented` + full integration-lane regression baseline + disposable-container migration round-trip gate
  - strategy: Fully-Automated
- **AC-3 — Workspace tenancy is enforced like site tenancy.** Any outbound object requested with a workspace the caller does not own or belong to returns "not found" (never "forbidden"); viewer/member/owner roles from team seats apply with the same minimum-role rule as sites. **False if:** a foreign workspace id leaks existence, or a viewer can approve a campaign.
  - proven by: integration scenarios `workspace_foreign_id_404_never_403`, `workspace_team_role_min_role_matrix`
  - strategy: Fully-Automated
- **AC-4 — ICP search returns candidates with provenance and no unverified email.** Searching with filters returns a ranked list where every row names its provider and retrieval date, and no address is displayed as verified before verification. **False if:** any candidate shows a provider placeholder address as real, or lacks provider/date.
  - proven by: integration scenario `icp_search_mock_providers_provenance_on_every_row` + unit scenario `apollo_placeholder_email_never_treated_as_address`
  - strategy: Fully-Automated
- **AC-5 — Apollo is connect-by-OAuth only; Beam holds no Apollo key.** No API-key paste input for Apollo exists; no Beam-level Apollo key setting is consulted by outbound; disconnecting Apollo removes access immediately. Live partner approval is the residual. **False if:** any outbound code path can run against a Beam-owned Apollo key or a pasted key.
  - proven by: unit scenario `outbound_never_reads_beam_apollo_key` + integration scenario `apollo_oauth_connect_disconnect_mock` + e2e `no Apollo key paste box on connectors page`; live OAuth handshake against a real Apollo partner app
  - strategy: Fully-Automated (all but the live handshake) / Agent-Probe (real partner handshake — needs Apollo approval, cannot be automated before it exists)
- **AC-6 — Verification is mandatory before sendable.** An address becomes sendable only after a passing verification result; failed, risky, catch-all, and pattern-guessed addresses are labeled unsendable and cannot be added to a campaign. **False if:** any path marks an address sendable without a stored passing verification.
  - proven by: integration scenario `verify_gate_blocks_unverified_and_catch_all` + unit scenario `pattern_guess_never_labeled_verified`
  - strategy: Fully-Automated
- **AC-7 — Provenance is recorded per contact and stated in the first email.** Every prospect carries provider, date, field, confidence, expiry; the first rendered message of every sequence contains a source line built from that record; the dashboard shows the record. **False if:** a rendered first email lacks the source line or a prospect lacks any of the five fields.
  - proven by: integration scenario `provenance_record_five_fields_and_first_email_source_line` + e2e `prospect detail shows provenance card` (Hybrid)
  - strategy: Hybrid
- **AC-8 — The shipped emailability guard is not widened.** Enrichment provenance from company-level providers stays non-emailable exactly as today; prospects pass through a separate outbound gate; the existing regression test still passes byte-for-byte in intent, and the guard's tripwire covers every call site with the full argument set. **False if:** any company-level enrichment identity becomes emailable, or the existing gate test is edited to pass.
  - proven by: existing unit gate `outbound identity gate regression` (unchanged) + new unit scenario `prospect_gate_is_separate_from_identity_gate` + unit tripwire `is_emailable_identity_called_with_all_args_everywhere`
  - strategy: Fully-Automated
- **AC-9 — Prospect data never crosses the wall.** After a full search→verify→send journey, the cross-tenant identity graph and every other shared store have exactly as many rows as before; a second workspace cannot read or infer the first's prospects. **False if:** any shared-store row count changes, or any cross-workspace read succeeds.
  - proven by: integration scenario `prospect_flow_leaves_beam_identity_graph_untouched` + `cross_workspace_prospect_isolation`
  - strategy: Fully-Automated
- **AC-10 — Prospects expire and erasure is permanent.** A prospect past its expiry is hidden and unsendable; an erasure request removes the record and leaves a tombstone so re-importing or re-searching the same person does not resurrect it. **False if:** an expired prospect is sendable, or a re-import after erasure creates a live record.
  - proven by: integration scenarios `prospect_ttl_expiry_hides_and_blocks_send`, `erasure_tombstone_blocks_reimport_and_research`
  - strategy: Fully-Automated
- **AC-11 — Jurisdiction gating: US only, DE/VN hard-blocked, EU off.** Non-US contacts are excluded before approval with a reason; German and Vietnamese contacts are refused with no override flag, setting, or role that permits them; EU/EEA shows unavailable, not a toggle. **False if:** any configuration sends to a DE/VN address.
  - proven by: unit scenario `jurisdiction_gate_matrix_us_allow_de_vn_refuse_eu_off` + integration scenario `send_loop_refuses_de_vn_even_with_every_flag_on`
  - strategy: Fully-Automated
- **AC-12 — Sending only from the customer's own mailbox, capped.** An outbound campaign cannot activate without a connected Gmail/Workspace or Microsoft 365 mailbox; sends go through that mailbox; the per-mailbox daily cap (30–50) is enforced and visible; Beam's transactional mail service refuses any outbound-campaign message. **False if:** an outbound message is ever handed to the transactional service, or the daily cap is exceeded.
  - proven by: integration scenarios `outbound_activation_requires_mailbox`, `daily_mailbox_cap_enforced`, `transactional_sender_refuses_outbound_category` + one real Gmail and one real M365 send smoke
  - strategy: Fully-Automated (gates) / Hybrid (live mailbox smoke — real provider accounts, run once before enable)
- **AC-13 — Campaign-level approval, three things, nothing before.** No message sends until the ICP filter, the reviewed list, and every step template are approved; editing a step or adding contacts after approval re-requires approval for that piece; the audit trail records who approved what and when. **False if:** any send precedes all three approvals, or an edited step sends without re-approval.
  - proven by: integration scenarios `no_send_before_three_approvals`, `edit_after_approval_reverts_that_piece`, `approval_audit_trail_who_what_when`
  - strategy: Fully-Automated
- **AC-14 — Hard stops halt the contact.** A reply signal, hard bounce, unsubscribe click, new suppression entry, or erasure request halts all remaining steps for that contact immediately and is visible on the contact. **False if:** any later step sends after any of the five events.
  - proven by: integration scenario `hard_stop_matrix_five_events_halt_sequence` (each event simulated)
  - strategy: Fully-Automated
- **AC-15 — Off-template AI tokens never send silently.** A generated message containing a token not derived from an approved template is held for human review; if review is unavailable it is suppressed and logged; approved-template renders send normally. **False if:** an off-template message sends without review.
  - proven by: unit scenario `off_template_token_detection` + integration scenario `off_template_message_held_or_suppressed_never_sent`
  - strategy: Fully-Automated
- **AC-16 — Compliance footer and headers on every message.** Every outbound message carries one-click unsubscribe headers, a visible unsubscribe link processed within 48 hours, the workspace postal address, and honest From/Reply-To; a workspace without a postal address cannot activate a campaign. **False if:** any rendered message lacks any of these, or activation succeeds without an address.
  - proven by: unit scenario `render_has_one_click_headers_postal_and_link` + integration scenario `activation_blocked_without_postal_address` + `unsubscribe_click_suppresses_within_48h`
  - strategy: Fully-Automated
- **AC-17 — Suppression is checked at send time, both lists.** A tenant suppression or role-address rule added after approval blocks that contact at send time; the cross-tenant hash-only list also blocks silently and is never exposed by any screen or endpoint. **False if:** a post-approval suppression is sent to, or the hash list can be enumerated.
  - proven by: integration scenarios `post_approval_suppression_blocks_at_send`, `role_address_blocklist_blocks`, `cross_tenant_hash_list_blocks_and_is_not_enumerable`
  - strategy: Fully-Automated
- **AC-18 — Outbound credits are their own meter.** Paid outbound steps decrement the outbound meter and appear in usage history; the inbound identified-visitor counter and per-site daily identification budget are unchanged after any outbound activity; exhausting credits stops paid steps with a clear message and never affects sending from the customer's mailbox. **False if:** any inbound counter moves, or sending is blocked by credit exhaustion.
  - proven by: integration scenarios `outbound_meter_decrements_inbound_counters_frozen`, `credit_exhaustion_stops_paid_steps_not_send`
  - strategy: Fully-Automated
- **AC-19 — Dark by default, full mock parity.** With the flag off, no outbound route, screen, credit, or scheduler is reachable and all existing lanes are unchanged; with the flag on and mock mode on, the entire journey (search, find, verify, OAuth connect, send, unsubscribe, bounce) completes with zero network calls and deterministic results. **False if:** any new external call lacks a mock branch, or flag-off leaks any surface.
  - proven by: integration scenarios `outbound_flag_off_all_routes_404_no_scheduler`, `outbound_full_journey_mock_zero_network` (network-blocked fixture)
  - strategy: Fully-Automated
- **AC-20 — Warm outbound from inbound (Phase 6).** In a workspace with both SKUs, a qualifying visit surfaces up to three verified ICP-matching people at the visitor's company with provenance; the draft references the visited page; the visitor identity itself is never the recipient; approval, jurisdiction, suppression, mailbox, and credit rules are identical to cold outbound. **False if:** the identified visitor record is emailed, or any cold-outbound gate is bypassed.
  - proven by: integration scenario `warm_outbound_visit_to_three_verified_people_same_gates` + unit scenario `visitor_identity_never_becomes_prospect_recipient`
  - strategy: Fully-Automated

## Out Of Scope

Explicitly not built in this program, even though related:

| Item | Why excluded |
|---|---|
| Lookalike companies | No clean licensed API; needs an owned corpus Beam will not build. |
| Google Maps / Places-derived local-business dataset | Prohibited by Google's terms (no storing names/addresses; 30-day lat/long cache only). |
| Beam-owned sending domain pool or warmup network | Turns Beam into an abuse-desk; contradicts "your domain, your reputation." |
| Autonomous reply handling or meeting booking | Replies stay in the customer's inbox; Beam does not read or answer them. |
| LinkedIn automation beyond the existing one-click extension | Scheduled/queued LinkedIn automation is a ban risk for the customer and a lawsuit risk for Beam. |
| EU / UK launch | Deferred until an LIA (legitimate-interest assessment) and an Article 14 notice block exist; DE remains hard-blocked regardless. |
| Apollo Data Reseller contract | Non-public pricing and terms; Beam ships BYOK-via-OAuth only. |
| Any change to the pixel or inbound identification flow | Inbound is additive-untouched by decision 7. |
| Per-message (individual email) approval mode | Campaign-level approval is the locked model; per-message is not offered. |
| Sending via Beam's transactional mail service | Provider terms forbid cold email; would also endanger transactional mail. |
| Contributing prospect data to the identity co-op or shared graph | Decision 4: never. |

## Constraints

### Founder decisions (locked 02-09-26 — not re-openable in later phases)

| # | Decision |
|---|---|
| 1 | Two SKUs, Inbound and Outbound, separately purchasable. Outbound needs no pixel. Inbound unchanged. |
| 2 | Hybrid licensing: Beam-owned keys for Hunter (find/verify), MillionVerifier (verify), People Data Labs (ICP search — gated on written confirmation of the display-to-customers clause). Apollo is customer-BYOK only via Apollo's OAuth partner flow; Beam never holds an Apollo key; no API-key paste box for Apollo. |
| 3 | Campaign-level human approval (filter + list + every step template); hard stops per contact on reply/bounce/opt-out/new suppression/erasure; off-template AI tokens require review or are suppressed. Sending only from the customer's own Gmail/Workspace or Microsoft 365 via OAuth, 30–50/day/mailbox. Never via Beam's transactional service. Beam never answers replies. |
| 4 | US recipients only at launch; Germany and Vietnam hard-blocked with no override; EU/EEA off by default, unlockable only in a later phase after LIA + Art 14 notice block exist. Prospect data is per-workspace with a TTL and never written to the cross-tenant identity graph or any shared store. |
| 5 | Outbound is a separate add-on credits meter with its own plan limits; never metered against the monthly identified-visitor count or the per-site daily identification budget. |
| 6 | A new Workspace entity above Site; outbound objects hang off the Workspace; existing Sites become children; an outbound-only Workspace has zero Sites. |
| 7 | Inbound stays, additive. |

### Non-negotiable product guardrails carried forward

| Guardrail | Requirement |
|---|---|
| Emailability guard semantics | The shipped rule that company-level enrichment guesses (Apollo/Hunter provenance on an *identity*) are never emailable stays exactly as is. Prospects get their **own** tier and gate; the shipped guard is never widened, and its tripwire is extended to every call site with the full argument set. |
| Never auto-send beyond approved scope | No message leaves without the three approvals; no autonomy path is added for outbound (the engage-learning program owns the only autonomy surface and outbound does not use it). |
| Suppression at send time | Tenant list + hash-only cross-tenant list, both checked immediately before each send, never at campaign-build time only. |
| Provenance is first-class and marketed | Provider, date, field, confidence, TTL per contact; source line in the first email; shown in the UI. |
| Message hygiene | RFC 8058 one-click unsubscribe, visible link, physical postal address, honest From/Reply-To/Subject, "advertisement" identification where not obvious, on every message. |
| Verified only | Mandatory verification pass before sendable; no pattern-guessed or provider-inferred address is ever presented as verified. |
| Mock parity | Every new external call works with mock mode on, deterministically, with zero network — including the customer-mailbox send path and the existing Apollo/Hunter clients that lack it today. |
| Default OFF | All new behavior behind a default-OFF flag; flag-off leaves zero surface. |
| Prompt safety | Provider-returned bios, titles, and company text entering any prompt are hostile input and go through the existing sanitize/fence path. |
| Tenancy posture | Unknown or foreign workspace ids read as "not found," never "forbidden." |
| PII logging | Prospect email addresses and message bodies are never logged; keys/ids/masked only. |

### Non-functional and compliance requirements (US-only launch)

Mapped to the Leg D 22-item compliant-outbound checklist.

| Checklist # | Control | Status for this program |
|---|---|---|
| 1 | Working opt-out link in every message | Adopt (exists; extend to outbound) |
| 2 | RFC 8058 one-click unsubscribe headers, processed within 48h | Adopt — new |
| 3 | Opt-out honored ≤10 business days; suppression checked at send time | Adopt — 48h target, send-time check |
| 4 | Physical postal address in every message (workspace field) | Adopt — new; blocks activation if missing |
| 5 | Honest From / Reply-To / Subject | Adopt — customer mailbox is the sender |
| 6 | Identify as advertisement where not obvious | Adopt — template requirement |
| 7 | Per-contact lawful-basis + source record | Adopt — the provenance record |
| 10 | Global tenant suppression list | Adopt (exists) |
| 11 | Cross-tenant hash-only suppression, silent, non-enumerable | Adopt — new |
| 12 | Bounce/complaint handling; hard bounce → do-not-email; complaint monitor | Adopt — extend to mailbox path |
| 13 | Role/generic address blocklist | Adopt — new |
| 14 | Recipient-jurisdiction gating (US allow; DE/VN refuse; EU off) | Adopt — new; CA/AU/SG are simply "non-US, excluded" at launch |
| 15 | Erasure propagation + permanent tombstone | Adopt — new for prospects |
| 16 | Retention limits on prospect data with documented policy | Adopt — the TTL |
| 18 | CCPA opt-out honoring for California prospects; GPC on Beam's own site | Adopt — opt-out path; site GPC already exists |
| 19 | Audit log of who approved what against which contact set | Adopt — new |
| 20 | Provider DPAs, published sub-processor list, dated supplier-diligence file | Adopt — operator deliverable, gates launch (Phase 5) |
| 21 | Never harvested/dictionary/pattern-guessed addresses presented as verified | Adopt — verification gate |
| 22 | SPF/DKIM/DMARC/PTR/TLS on the sending domain; Beam refuses otherwise | Adopt — pre-activation check on the connected mailbox's domain |
| 17 | California data-broker registration + DROP polling | **Gated on counsel opinion** (open item) — not a code deliverable of this program beyond the erasure tombstone |
| 8 | Art 14 notice text in first email to EU/UK recipients | **Deferred with EU** |
| 9 | Documented LIA per outbound use case | **Deferred with EU** |

Other non-functional requirements:

| Area | Requirement |
|---|---|
| Cost ceiling | Real provider cost per verified email is $0.02–0.06; the credit meter must make each paid action visible so the customer never pays blind, and Beam-owned provider spend must be capped per workspace per day. |
| Rate limits | Provider rate limits are per Beam account for Beam-owned keys; search and verify must queue and back off rather than fail the customer. |
| Deliverability | Per-mailbox daily cap 30–50; complaint rate monitored; a mailbox crossing the complaint threshold is paused automatically. |
| Latency | Search results and verification may be asynchronous; the UI shows progress rather than blocking. |
| Observability | Structured logs with ids only; no prospect PII or message bodies. |
| Marketing/legal copy | Public product, pricing, privacy, and terms pages gain Outbound copy; the anti-bot stance ("AI drafts, you approve, you send from your own mailbox") is the marketed posture; never claim "a human reads each email" once sequences ship. |

### Data requirements (stated as requirements, not schema)

| Data need | Requirement |
|---|---|
| Workspace | The customer's tenancy home. Owns: SKU entitlements, outbound credits, sending mailboxes, postal address, prospect lists, outbound campaigns, audit trail. Has 0..n Sites. Every existing user gets exactly one default Workspace on upgrade; all their Sites are re-parented; no visible change. |
| Workspace ↔ team seats | At launch: one Workspace per owner user. A team seat (today: owner-keyed, account-level, viewer/member) grants the same role on the owner's Workspace; the owner's plan entitlement continues to gate shared access exactly as today. No second permission system. The boundary (whether plan and seats later move onto the Workspace) is an open item, not a launch requirement. |
| Prospect store | Per-workspace records of found people: identity fields, verification status and result, sendability, jurisdiction, lifecycle state (found / verified / in list / approved / halted / expired / erased), expiry. Never keyed to a Site. Never written to the cross-tenant identity graph, the identity co-op, or any shared store. Not a pixel visitor. |
| Provenance record | One per prospect per sourced field set: provider, retrieval date, which field(s), confidence, expiry. Drives the first-email source line and the UI card. |
| TTL | Every prospect record carries an expiry; expired records are hidden and unsendable; re-query mints a fresh provenance record. Provider-specific caching limits are honored per provider. |
| Erasure tombstone | Hash-only, permanent; blocks re-import and re-search resurrection; feeds the cross-tenant suppression list. |
| Outbound credits meter | Per workspace; own plan limits; own usage history; consumed by paid provider actions only; never by mailbox sends; never touches inbound counters. |
| Sending mailbox | Per workspace, OAuth-connected Gmail/Workspace or Microsoft 365; daily cap; health (complaint rate, auth status); owner-only management. |
| Apollo connection | Per workspace, OAuth partner flow only; revocable; never a stored pasted key. |
| Suppression | Tenant list (exists) + cross-tenant hash-only list + role-address rules. |
| Audit trail | Who approved which filter/list/template, when, against which contact set; every hard stop with its trigger. |
| Recipient country | Resolved per prospect from provider data (not from IP), stored with the record, used by the jurisdiction gate. |

### Dependencies on in-flight work

| In-flight item | Relationship and requirement |
|---|---|
| Team seats / RBAC (untracked, in progress) | Deliberately has no workspace entity and keys seats on the owner user. This program must add Workspace **on top** without breaking it: the minimum-role access pattern is the one to reuse; seats stay owner-keyed at launch. PLAN must assume the new access-check signature. |
| ICP-fit semantic scorer (active, PVL cycle 3) | Reusable for ranking search results; owns its own fields. Outbound ranks with it when available and degrades gracefully without it. |
| Engage learning agent Phase 3b (planned) | Owns the only autonomy surface and the draft-status vocabulary. Outbound adds no second autonomy path and must not collide on that vocabulary. |
| Proxycurl removal (active) | Proxycurl is dead; outbound must not reintroduce any LinkedIn-scraping provider. |
| Quick-fix: emailability guard 3-argument call sites | **Done today** — all call sites pass the full argument set; this program extends the tripwire to cover them (AC-8). |
| Quick-fix: Apollo endpoint path | **In progress in another session** — the deprecated search path is being moved to the current one. Outbound's Apollo client work (Phase 2) starts from the fixed endpoint; do not duplicate the fix. |
| Roster ranking (built, unwired) | Second consumer candidate for picking the best people at a company (Phase 6). |
| Marketing-claims copy reconciliation (backlog) | Phase 5 legal/marketing copy pass folds it in. |

## Open Questions

**Intent questions: None.** All seven founder decisions are locked; no product ambiguity remains that would change the requirements above.

The following are **external gating items** with an owner. They do not block this SPEC or INNOVATE; each gates a named phase and is carried into PLAN as that phase's entry gate.

| # | Item | Owner | What it gates |
|---|---|---|---|
| G-1 | Written confirmation from People Data Labs that the current agreement still licenses displaying PDL data to Beam's customers | Founder (contract) | Beam-owned PDL search in Phase 2; until then ICP search runs on Hunter Discover + customer-BYOK Apollo only |
| G-2 | Counsel opinion on California data-broker registration — (i) for the existing cross-tenant identity graph, (ii) for outbound resale | Founder (counsel) | Public launch of Outbound (Phase 5); also an inbound exposure item independent of this program |
| G-3 | California SB 690 status (private CIPA pen-register claims) | Founder (monitor) | The inbound-risk narrative in marketing copy (Phase 5) only; no code |
| G-4 | Apollo OAuth partner-app approval | Founder (Apollo) | Live Apollo BYOK in Phase 2 (mock/OAuth scaffolding proceeds; AC-5 live leg is Agent-Probe until granted) |
| G-5 | Workspace-vs-team-seats long-term boundary — do plan entitlement and seats eventually move from the owner user onto the Workspace? | Founder + INNOVATE (recommend) | Nothing at launch (1 Workspace per owner, seats stay owner-keyed); shapes Phase 1's forward-compatibility note only |
| G-6 | Outbound credit pricing per paid action (search page, reveal, find, verify) and plan tier limits | Founder | Phase 5 billing/SKU; Phases 1–4 use operator-configurable placeholder prices |

## Background / Research Findings

Extracted from the four RESEARCH legs (02-09-26); only what shaped the requirements.

**Legal framing (Leg D).** Outbound does not reduce inbound exposure — CIPA/CCPA/data-broker exposure attaches to the pixel and the cross-tenant graph. The US is a pure opt-out regime with no private right of action under CAN-SPAM; Germany requires prior express opt-in with no B2B exemption; Vietnam requires express consent with a national do-not-advertise register; the rest of the EU is unresearched and treated as red. Every mainstream transactional email service (SendGrid, Resend, Postmark, SES) bans purchased lists and cold outreach. The single most valuable compliance feature to market is per-contact provenance — it is simultaneously the GDPR Article 14 source requirement, the CASL burden of proof, and the FTC supplier-diligence answer, and a "pre-warmed domain pool" competitor structurally cannot make the claim. Customer-owned Gmail/Workspace or Microsoft 365 via OAuth at 30–50/day/mailbox puts the legal sender and reputation on the customer with zero new vendor contracts.

**Licensing (Leg C).** Apollo's terms (updated 10 Aug 2026) prohibit BYOK-in-product except via its OAuth partner flow, prohibit a Beam-owned multi-tenant key, and treat Beam as a potential competitor at Apollo's sole discretion. Apollo search is free but returns no emails — the placeholder address returned for unrevealed people is a non-empty string that today's code would treat as real. People Data Labs is the only provider whose standard agreement (2023 archive of a 2022 doc) licenses displaying data to your own customers — confirm in writing. Hunter has the best economics and is silent on redistribution; MillionVerifier is a plain verifier with sandbox keys. Google Places and LinkedIn scraping are prohibited. Realistic cost is $0.02–0.06 per verified email; licensing, not cost, is the binding constraint.

**Competitive shape (Leg B).** explee is a managed cold-email service renting its own pre-warmed domain pool at $0.03 per email sent with autonomous replies; its data is aggregated, not proprietary; its terms push all liability onto the customer while it keeps the infrastructure. The inbound+outbound market has nothing between Unify ($20/seat) and Amplemarket ($600/mo). Positioning gaps Beam can own: "your domain, your reputation," honest symmetric compliance (API-only, no owned people database), and warm outbound from cold inbound — the closed loop nobody ships. Traps to avoid: owning a domain pool, autonomous reply handling, liability-transfer theatre.

**Repo reality (Leg A).** Imported "phantom" contacts already flow through segments, campaigns, suppression, approval, CRM push, and export unchanged — the outbound data model largely exists. The blockers are policy: the emailability guard refuses Apollo/Hunter provenance by design (and its regression test exists precisely to catch a one-line widening); everything is keyed to a pixel Site; billing meters identified visitors; the transactional mail path lacks a mock branch and its terms forbid cold email. The in-flight team-seats feature deliberately has no workspace entity and derives access at request time from owner-keyed rows. Pre-existing defects surfaced: the guard called with one of three arguments at two call sites (fixed today), the unit marker silently deselecting the guard tests, no mock branch for the Apollo/Hunter clients or the send path, the deprecated Apollo search path (fix in progress), stale free-tier comments, and a 28× understated PDL cost estimate.

**Founder input (verbatim intent, 02-09-26):** "TWO SKUs — Inbound (pixel) and Outbound (NO pixel required), separately purchasable… A pure-outbound customer never installs a pixel." "Apollo is customer-BYOK ONLY, via Apollo's OAuth 2.0 partner flow; Beam never holds an Apollo key of its own." "Cold mail never goes through Beam's SendGrid." "US recipients only at launch; Germany and Vietnam hard-blocked with no override." "Prospect data… is NEVER written to `beam_identity_graph` or any cross-tenant store." "A NEW Workspace entity ABOVE Site (the founder explicitly rejected the `Site.tracking_enabled=False` shortcut)." "Inbound stays, additive."

---

## Phase Program Recommendation (for PLAN to consume)

Seven phases, sequential unless marked. Starts from the research index's proposal; research contradicts none of it. Phase 6 is the differentiator and the reason to own both SKUs.

| Phase | Name | Delivers | Entry gate | Notes |
|---|---|---|---|---|
| 0 | Prerequisites | Mock parity on the mailbox send path and the existing Apollo/Hunter clients; guard tripwire extended to every call site; unit-marker blindness fixed so guard tests actually run; Apollo endpoint fix landed (other session); PDL and counsel requests sent (G-1, G-2). | None | Small, unblocks every later automated gate. Nothing user-visible. |
| 1 | Workspace + prospect store + prospect gate tier | Workspace entity; default-workspace backfill; tenancy checks reusing the min-role pattern; prospect store with lifecycle, TTL, tombstone, wall from shared stores; the separate prospect emailability gate. | Phase 0 | Highest-risk phase (migration touches every user). Must carry a forward-compat note for G-5. ACs 2, 3, 8, 9, 10. |
| 2 | Provider clients + metering | Hunter find/verify, MillionVerifier, PDL search (behind G-1), Apollo OAuth connect (behind G-4), verification gate, provenance recording, outbound credits meter, per-workspace spend caps, rate-limit queuing. | Phase 1 | ACs 4, 5, 6, 7 (record half), 18. |
| 3 | ICP definition + search UI | ICP filter surface, ranked candidate list with provenance, exclusion reasons (jurisdiction), verification status, list review. | Phase 2 | ACs 1 (UI half), 4 (UI), 7 (UI), 11 (UI half). Reuses the semantic ICP scorer when available. |
| 4 | Outreach + compliance | Mailbox OAuth (Gmail/Workspace + M365), daily cap, three-part approval, template-bound personalization, first-email source line, RFC 8058 + postal + honest headers, send-time suppression (both lists), role-address rules, hard stops, audit trail, domain-auth pre-check. | Phase 2 (can start in parallel with Phase 3 once Phase 2 lands) | ACs 12–17. Heaviest compliance surface; high-risk class (auth + outward-facing sends). |
| 5 | Billing + SKU + legal copy | Two-SKU purchase, outbound credit plans (G-6), pricing/product/privacy/terms copy, sub-processor list, supplier-diligence file, data-broker posture (G-2). | Phases 3 + 4 | Parallel-safe with late Phase 4 once Phase 2 is done. Gates public launch. |
| 6 | Warm outbound from inbound — **the differentiator** | Qualifying-visit trigger → company → up to three verified ICP people with provenance → draft referencing the visited page → identical approval/send gates. | Phases 4 + 5; requires both SKUs on the workspace | AC-20. Candidate second consumer of the built-but-unwired roster ranker. |

Recommended stopping points if blocked: after Phase 4 the product is usable dark for design partners; after Phase 5 it is sellable; Phase 6 is additive.

## Risks

| Risk | Likelihood / impact | Mitigation in this SPEC |
|---|---|---|
| Apollo deems Beam a competitor and denies partner approval | Medium / medium | Apollo is BYOK-only and optional; Hunter + MillionVerifier (+ PDL) carry the product without it. |
| PDL does not confirm the display-to-customers clause | Medium / medium | PDL search is gated (G-1); launch can run on Hunter Discover + BYOK Apollo. |
| Workspace migration disrupts existing users | Low / high | AC-2 demands invisible backfill, full-lane regression, and a clean round-trip from an empty database; Phase 1 is treated as high-risk with a manual evidence pack. |
| Collision with the in-flight team-seats design (which rejects a workspace entity) | Medium / medium | Launch keeps seats owner-keyed and one Workspace per owner; G-5 is explicitly deferred; the min-role pattern is reused, not replaced. |
| A flag-gated feature proven only with the flag off (repo has been burned twice) | High / high | AC-19 requires the flag-ON journey to run in mock; Phase gates must include flag-ON runs against real local infrastructure. |
| Customer mailbox gets rate-limited or flagged by Google/Microsoft | Medium / medium | 30–50/day cap, complaint monitor with auto-pause, domain-auth pre-check, verified-only addresses. |
| California data-broker registration applies (possibly already, for the graph) | Medium / medium | G-2 gates launch; erasure tombstone and provenance are built regardless; registration is an operator action, not code. |
| Off-template AI copy sends something harmful | Low / high | AC-15: hold or suppress, never silent send; prompt-safety fence on all provider text. |
| Provenance line in the first email reads as creepy and hurts reply rate | Medium / low | Template-controlled wording; the requirement is that the source is stated, not how; measure reply rate in Phase 6 learning loops later. |
| Repo-wide test infrastructure fragility (shared test DB, Docker daemon drops) | Medium / medium | Known and documented; disposable-container lane exists; PLAN must pin local URLs explicitly. |

---

## SPEC Gaps (inner-loop reference)

> **Convention note — not part of the umbrella SPEC body.** This program SPEC is frozen once INNOVATE/PLAN begins. When an inner-loop phase discovers a scope gap versus this umbrella SPEC, it does **not** edit this file. The phase report records the gap under its own `## SPEC Gaps` heading plus a backlog note, and the loop continues. UPDATE PROCESS scores SPEC achievement per acceptance criterion at closeout; any unmet criterion becomes a backlog note.
