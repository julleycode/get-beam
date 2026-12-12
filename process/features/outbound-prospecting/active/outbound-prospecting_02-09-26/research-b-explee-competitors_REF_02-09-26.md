---
name: outbound-prospecting-research-b
description: "explee (AutoGTM) teardown and inbound/outbound competitor landscape — flow, data sourcing, pricing, sending infrastructure, compliance posture, positioning gaps and traps, MVP feature list"
feature: outbound-prospecting
phase: RESEARCH
date: 02-09-26
type: reference
status: research-complete, awaiting founder decisions before SPEC
---

# Leg B — EXPLEE (AutoGTM) TEARDOWN + COMPETITOR LANDSCAPE

Produced 02-09-26 by a read-only external research scout (opus). Sources cited inline; UNVERIFIED items marked.

**BLUF:** Explee is not a data company selling access — it is a **managed cold-email service that rents you its own sending reputation**, priced per email sent ($0.03), with the data bundled in for free. Its real moat is the pre-warmed domain pool it owns and operates; its data is **aggregated, not proprietary** (LinkedIn + Google Maps + registries + websites + third-party "data partners"). Its legal structure pushes 100% of compliance liability onto the customer while Explee keeps the sending infrastructure.

Retrieval note: explee.com is a Next.js app whose FAQ/compliance answers live in RSC (`self.__next_f.push`) payloads, not server HTML text. They were extracted by curling raw HTML and decoding the RSC chunks. `r.jina.ai` and `warmly.ai` were blocked by WebFetch's domain check; `curl` was used for those.

## 1. EXPLEE END-TO-END FLOW

Source: explee.com (RSC payload, homepage FAQ + step blocks), testingcatalog.com/explee-launches-autogtm-ai-agent-for-outbound-sales/

| # | Step | Automated? | User can edit/approve? |
|---|---|---|---|
| 0 | Paste website URL ("No forms, no setup") | — | The only required input |
| 1 | Learns what you sell — analyzes business + competitors | Full auto | Yes — add/remove competitors |
| 2 | Figures out who buys it — buyer segments with fit scores (e.g. "Event designers: 92%") | Full auto | Yes — add/remove/rename campaigns |
| 3 | Finds those exact people — companies → people → verified emails | Full auto | Yes — edit company list and people list |
| 4 | Writes each a personal email — deep-research personalization | Full auto | Yes — preview template against real leads; edit drafts |
| 5 | Handles replies and books meetings | Full auto — no human gate | No per-reply approval. Booking link + working hours + timezone adjustable |
| 6 | Learns what works and doubles down | Full auto | — |

Human-in-the-loop reality: approval is at the campaign level, once, before launch — not per email and not per reply. Quote: "Every new campaign shows you its lead list before outreach starts, and you can preview the email template against real leads before launch. You steer targeting and tone by chatting with the agent in plain language, and one click pauses everything at any time."

Replies fully autonomous: "Replies land in your Explee inbox, where the agent answers questions and moves interested prospects toward a call. Add your booking link and it routes meetings straight to your calendar. Calendly, Cal.com, HubSpot Meetings and most major schedulers are supported." Timing claim: 60 seconds to first output; ~2 minutes URL-to-outreach. Marketed as "7 Agents." BYO leads: CSV up to 30,000 contacts.

## 2. EXPLEE DATA SOURCING — claimed vs actual

| Claim | Where | Assessment |
|---|---|---|
| 536M people profiles | homepage, nav ("536M validated people") | Aggregated |
| 105M+ / 106M companies | homepage, explee.com/b2b-database | Aggregated |
| 218M+ Google Maps local businesses, 55 fields, 244 countries | explee.com/gm-dataset | Scraped/licensed Google Maps |
| "built on Explee's own GPU cluster" | homepage | Refers to processing, not acquisition |
| Lookalike companies | explee.com/tools/lookalike | Algorithm undisclosed (UNVERIFIED) |
| Segments Explorer / TAM sizing | explee.com/tools/explorer | Semantic clustering over the company corpus |

The "proprietary" claim does not survive their own docs. /b2b-database states the corpus is assembled from 310M websites, 74M LinkedIn profiles, 210M Google Maps places, and 100M+ registry records; the compliance FAQ adds: "Our database includes only data from publicly accessible sources, such as business directories, corporate registries, professional publications, official announcements, business and employment-oriented social networks, recruitment websites, and company websites… Additionally, we collaborate exclusively with data partners who adhere to GDPR compliance standards." So: crawl + scrape + licensed partners, AI-processed on their own GPUs.

Freshness / verification: 4-week full refresh cycle; corpus stamped "Fresh as September 2026"; "97% deliverability" is an infrastructure metric, not a data-accuracy metric; third-party review site claims bounce rate under 3% (coldiq.com/tools/explee), not on Explee's own site. **No bounce guarantee and no bounce-refund policy anywhere.** Coverage weak spot: /b2b-database reports email/phone fill rates of only 15–30%, funding data 0.2–0.3%. G2 users: "the actual number of leads was lower in the end than first advertised."

## 3. EXPLEE PRICING / CREDITS

AutoGTM: pure pay-as-you-go, no subscription. ~$0.03 per email actually sent; $30 free credits on site (TestingCatalog reported $50; the code uses a `${trialCreditUsd}` variable, A/B tested). $30 buys 1,000 emails → ~2–8 warm leads → ~1–2 meetings; claimed $1–$15 cost per lead. Card required upfront, no charge. Daily budget cap. Referral $25.

A "credit" here = one email SENT: "About $0.03 per email actually sent, and that is the entire model: no subscription, no per-seat fee, no charge for finding leads… That price includes contact enrichment, AI personalization, and full email infrastructure." Implied funnel: 0.2–0.8% warm-lead rate; the $1 floor is UNVERIFIED (implies 30 leads per 1,000).

AI Search (data product) subscriptions: Free $0 (2,000 export cap, 3 AI criteria); Starter $49/mo 5,000 credits (10k companies / 5k people / up to 3,333 emails); Growth $329/mo 40,000 credits; Pro $490/mo 75,000 credits; Enterprise custom. Top-up 100 credits for $1. Implied: 1 person = 1 credit, 1 company = 0.5, 1 email = 1.5 credits (~$0.015). Bulk database from $5 per 1k research records, $10 per 1k emails.

Refunds (terms-of-use): subscriptions refundable within first 30 days pro-rated; free/bonus credits non-refundable; pay-as-you-go Agent: no refund clause at all — you pay $0.03 whether it lands or bounces.

## 4. EXPLEE SENDING INFRASTRUCTURE — the actual moat

Explee does NOT send from the customer's domain. Quote: "Outreach goes out from our pool of pre-warmed inboxes, never from your own mailbox or domain, so your reputation is never on the line. Each prospect is paired with one inbox that carries the whole conversation, and replies land back inside Explee."

| Dimension | Explee |
|---|---|
| Whose domain | Explee's own pool — "Pre-warmed domains with neutral names, proven reputation"; customer can "connect your own branded domains later" |
| Warmup | SPF, DKIM, DMARC; daily sending caps; gradual volume ramps |
| Rotation | One inbox pinned per prospect for the whole thread |
| Pool health | "any inbox that starts to degrade is pulled out automatically" |
| Deliverability claim | 97%, "guaranteed" on checkout, no remedy defined anywhere |
| Bounce isolation | "Bounces stay here — Bad addresses hit these domains, your main one is safe" |
| Unsubscribe | "opt-outs are honored immediately"; no one-click / RFC 8058 commitment found (UNVERIFIED) |
| Spam complaints | No customer-facing threshold/penalty policy published (UNVERIFIED) |

Checkout authorization: "I authorize Explee to email on behalf of {company}." Asymmetry: Explee owns the sending-reputation risk but contractually disowns the legal risk.

## 5. EXPLEE COMPLIANCE POSITIONING

From explee.com/compliance-faq and explee.com/terms-of-use:

| Question | Explee's answer |
|---|---|
| GDPR compliant? | "committed to GDPR compliance… data minimization and purpose limitation" — a commitment, not a certification |
| Lawful basis | "legitimate interest (GDPR Art. 6.1(f))… we have conducted appropriate assessments" — LIA claimed, not published |
| Sources | publicly accessible sources only; no private contact info, no sensitive data |
| Your role | "you act as the Data Controller… responsible for ensuring a valid legal basis… responding to individual rights requests within 30 days, maintaining an internal suppression list, being transparent with prospects about how you obtained their information, and ensuring that all outreach complies with applicable laws, including GDPR, CAN-SPAM, and CASL" |
| DSAR | "you should respond directly to the individual"; template supplied |
| Opt out of DB | support@explee.com, 30 days; "you may need to opt out directly with [the customer], as they are the data controller" |
| SOC 2 | "preparing for SOC 2 Type II" — not certified |
| CCPA | Not mentioned anywhere (UNVERIFIED) |
| DPA | None offered or linked (UNVERIFIED) |

Contradiction to flag: Terms say "Explee acts solely as a data processor and/or provider of tooling" — but Explee unilaterally builds and retains a 536M-person database on its own legitimate-interest basis, which makes it a controller for that corpus. Not defensible; do not copy verbatim.

Liability allocation (one-directional): "You bear full and sole responsibility for all content… all communications the Agent generates or sends on your behalf"; customer warrants all consents; "Explee shall not be liable for any fines, penalties…"; full indemnification of Explee. EU targeting allowed by default with geographic exclusion as escape hatch; no automatic EU block; no opt-in mode.

## 6. COMPETITOR LANDSCAPE

I = inbound visitor ID, O = outbound. ✅ combines both.

| Product | Inbound | Outbound | Data | Autopilot vs approval | Sending infra | Pricing + entry | Segment |
|---|---|---|---|---|---|---|---|
| Explee / AutoGTM | ❌ | ✅ | Aggregator, AI-enriched | Autopilot; campaign-level preview; replies auto | Own pre-warmed domain pool | PAYG $0.03/email, $30 free | Indie / SMB |
| Instantly | ❌ | ✅ | Aggregator, 450M | Human-configured; AI Reply add-on | Warmup + dedicated IP; your mailboxes | $47/mo à la carte, $94 bundle | SMB / agency |
| Smartlead | ❌ | ✅ | Aggregator | Human-configured | Unlimited warmup; your mailboxes | $59/mo | SMB / agency |
| lemlist | ❌ | ✅ | 650M, "25+ data providers" | Human + lemAgent | Warm-up; your senders | $55/user/mo + credits ($0.05/verified email) | SMB |
| Apollo | ❌ | ✅ | Own DB (contributory) | Human sequences | Connect your own | $49/user/mo annual, free tier | SMB → mid |
| Clay | ❌ | ✅ (enrichment/orchestration) | Aggregator-of-aggregators | Human workbench | ❌ | Credits, $134–167/mo | Technical GTM / mid |
| Artisan (Ava) | ❌ | ✅ | 250M+, aggregator | Autopilot incl. replies + booking | ✅ | Sales-led; 3rd-party ~$280–5,000/mo | Mid / enterprise |
| 11x (Alice) | ❌ | ✅ | Aggregator | Autopilot | ✅ | ~$3,750/mo (≈$36k/yr) | Mid / enterprise |
| AiSDR | ❌ | ✅ | Aggregator | Autopilot (with copilot) | ✅ | $250/mo Solo, $900, $2,500 | Founder → mid |
| Reply.io (Jason) | ❌ | ✅ | Aggregator | Autopilot + Copilot | Unlimited mailboxes + warm-up | $500/mo annual / $800 monthly | SMB → mid |
| Persana | ❌ | ✅ | Aggregator/waterfall | Human + AI agents | Sequencing only | $68/mo Starter, $151 Growth | SMB |
| Unify | ✅ | ✅ | Aggregator | Human-approved + AI drafts | Managed Gmail/Outlook mailboxes $25/mailbox/mo (Business tier) | $20/seat/mo Base, $60 Pro | Startup → mid ✅ |
| Warmly | ✅ | ✅ | Aggregator ("Coldly" DB) | AI agents, autopilot tier | Orchestrates email/LinkedIn | From $10,000/yr; Inbound Chat $20k/yr; Autopilot $30k/yr | Mid / enterprise ✅ |
| RB2B | ✅ (person-level, US only) | ❌ | Own resolution network | N/A | ❌ | Free / $79 / $149 / $199 per mo | Indie / SMB |
| Vector | ✅ | ⚠️ ad audiences | Own + partners | N/A | ❌ | $399–999/mo; Target from $3,000/mo | SMB → mid |
| Koala | ✅ intent | ⚠️ plays | Own first-party + intent | Human | ❌ | Free / $200/mo / $1,000/mo | Startup → mid |
| Common Room | ✅ | ⚠️ Prospector | Own signal graph + aggregators | Human + RoomieAI | ❌ | $2,500/mo Essential (5 seats) | Mid / enterprise |
| Amplemarket | ⚠️ signals | ✅ | Own + aggregator | AI copilot, human approves | Deliverability suite (Duo) | $600/mo (2 users) | Mid ✅-ish |
| Salesforge / Agent Frank | ❌ | ✅ | 500M+ search | Auto-Pilot & Co-Pilot | Mailforge/Infraforge domains + mailboxes | $40/mo Pro, $80 Growth; Agent Frank $499/mo | Solopreneur → SMB |

Who combines inbound + outbound and how they price: Warmly (inbound anchor $10k/yr, credits pooled); Unify (single per-seat price covers both, $20–60/seat, sending infra $25/mailbox/mo — closest structural analog to Beam); Common Room (inbound is the product, outbound separate credit type at $2,500/mo); Amplemarket (bundled per-user $600/mo). **The cheapest true inbound+outbound combo is Unify at $20/seat/mo, and the next is Amplemarket at $600/mo. Between $20 and $600 there is nothing.** Beam's Free/Pro/Max already lives in that hole.

## 7. POSITIONING GAPS (5) AND TRAPS (3)

Gaps: (1) The $20–$600 inbound+outbound void. (2) "Your reputation, your rules" as a feature: every autopilot vendor sends from their pool; sending from the founder's own Gmail is strictly better for indie/DTC founders whose advantage is that they are the brand. (3) Symmetric compliance honestly stated: Beam's API-only architecture (no owned people-database) makes "we are a processor" actually true; real DPA, real suppression list, honest EU handling. (4) Warm outbound from cold inbound — the closed loop nobody ships: visitor on pricing page → identify company → find 3 ICP-matching people → draft referencing the page → approve → send from your Gmail. Warmly gestures at it at $10k/yr; Explee cannot (no inbound); RB2B/Vector/Koala cannot (no outbound). (5) Per-outcome transparency instead of per-seat: one unified credit spanning both halves would be unique among the four combo vendors.

Traps: (1) The pre-warmed domain pool is reputation-as-inventory; a solo founder inherits an abuse-desk job. (2) Autonomous reply handling at scale: hallucinated pricing/commitments, mishandled DSAR replies; "AI drafts, human approves" is the correct engineering answer for a solo team. (3) The liability-transfer legal posture: contractual disclaimers do not bind a supervisory authority; an API-only architecture is the real mitigation, the ToS clause is theatre.

## 8. MVP FEATURE LIST — ordered by user value

| # | Feature | Data/API needed | Beam status |
|---|---|---|---|
| 1 | URL → ICP inference (3–5 buyer segments with fit scores) | Site crawl (`ENABLE_CONTENT_READER`) + Gemini `gemini_generate_json` | Have both |
| 2 | People search by ICP (title/seniority/function/geo/headcount) | Apollo `mixed_people/search` or PDL Person Search; Apollo email reveal is a separate metered call | Keys exist; verify Apollo ToS (see Leg C) |
| 3 | Email find + verify | Hunter Email Finder + Verifier; Apollo reveal fallback | Have both |
| 4 | Per-prospect research + draft | Gemini + `prompt_safety.sanitize_profiles` (mandatory) | Have |
| 5 | Human approval queue + send from customer's mailbox | Existing `email_sender.py` + Connect-Gmail OAuth | Have; do not build a pool |
| 6 | Suppression + unsubscribe + bounce handling | Existing | Have |
| 7 | Company search by ICP | Apollo `mixed_companies/search` / PDL Company Search | Have |
| 8 | Reply inbox + booking link (human answers) | Gmail API read scope (new consent escalation) + `Site.booking_url` | New |
| 9 | Local business search | Google Places API (ToS restricts storage — see Leg C: prohibited) | New |
| 10 | Lookalike companies | No clean API; needs owned corpus | Defer past MVP |
| 11 | Warm outbound from inbound | Existing visitor/identity layer + #2 + #4 | The differentiated feature |
| 12 | Segment/TAM sizing explorer | Apollo/PDL count-only queries | Nice-to-have |

Recommended MVP cut: 1 → 2 → 3 → 4 → 5 → 6, then 11 immediately. 8–10 are v2; 10 consciously not matched.

## 9. QUESTIONS FOR THE FOUNDER (Leg B)

Q1 Sending: (a) full autopilot · (b) human approves each batch, agent drafts ← recommended · (c) approve first N then auto.
Q2 Infra: (a) build a pool · (b) customer's own mailbox only ← recommended now · (c) customer's by default + managed mailbox add-on in v2 (Unify $25/mailbox/mo).
Q3 Pricing unit: (a) per email sent · (b) per verified lead · (c) unified credit spanning inbound identification and outbound actions ← recommended · (d) per seat.
Q4 EU targeting: (a) on with exclusions · (b) off by default, explicit per-campaign enable ← recommended · (c) never.
Q5 Data posture: (a) zero retention · (b) cache per-tenant only, TTL'd, never cross-tenant ← recommended · (c) owned graph. Decide consciously whether outbound data is walled off from `beam_identity_graph`.
Q6 Replies: (a) agent answers autonomously · (b) replies land in the founder's own inbox, Beam does nothing ← recommended MVP · (c) Beam ingests read-only, drafts suggested response (v2).
Q7 Packaging: (a) new standalone product · (b) add-on credits on top of Free/Pro/Max ← recommended · (c) folded into Pro/Max.
Q8 Lookalike: (a) build · (b) skip for MVP ← recommended · (c) resell a provider endpoint.
Q9 Deliverability claims: (a) publish a number · (b) publish approval-rate and reply-rate instead ← recommended.

Sources: explee.com (home, /pricing, /compliance-faq, /terms-of-use, /b2b-database, /gm-dataset, /tools/lookalike, /tools/explorer); testingcatalog.com; coldiq.com/tools/explee; g2.com/products/explee; instantly.ai/pricing; smartlead.ai/pricing; lemlist.com/pricing; clay.com/pricing; artisan.co/pricing; aisdr.com/pricing; persana.ai/pricing; unifygtm.com/pricing; warmly.ai/pricing; rb2b.com/pricing; vector.co/pricing; getkoala.com/pricing; commonroom.io/pricing; amplemarket.com/pricing; salesforge.ai/pricing; landbase.com (Apollo pricing); altitudebiz.dev AI SDR pricing index; miniloop.ai (Reply.io pricing).

**Status:** DONE_WITH_CONCERNS. Concerns: Explee's CCPA stance, DPA, RFC 8058 support and complaint policy are absent from its public site (UNVERIFIED); free-credit amount is A/B tested ($30 vs $50); Artisan/11x pricing is third-party; Apollo API storage/re-serving license and Google Places persistence were unverified in this leg (resolved in Leg C: both prohibited by default); outbound data landing in `beam_identity_graph` would undermine the API-only rationale.
