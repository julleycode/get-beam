---
name: outbound-prospecting-research-d
description: "Legal posture inbound vs outbound (CIPA, FTC, CCPA and data-broker registration, GDPR Art 14, per-jurisdiction cold-email rules), compliance checklist, sending infrastructure options, and the LinkedIn outbound leg"
feature: outbound-prospecting
phase: RESEARCH
date: 02-09-26
type: reference
status: research-complete, awaiting founder decisions before SPEC
---

# Leg D — Legal posture (inbound vs outbound) + sending infrastructure

Produced 02-09-26 by a read-only external research scout (opus). **Not legal advice.** Everything sourced; UNVERIFIED items tagged. Retrieval disclosure: ftc.gov, ico.org.uk and Apollo's knowledge base returned 403 to direct fetch and were retrieved via r.jina.ai; leginfo.legislature.ca.gov and rfc-editor.org were blocked by network policy (those points rest on secondary sources); the Google Workspace AUP fetch returned geo-localized Vietnamese text (translation by the agent, re-read in English before quoting).

## BLUF

**The founder's premise is half right and the wrong half is the expensive one.** Outbound does not reduce inbound exposure — it adds a second, differently-shaped legal surface while the pixel keeps shipping. Three findings dominate:

1. Beam's inbound fingerprinting is squarely inside the fact pattern that legitimized the CIPA pen-register wave (Greenley v. Kochava blessed "unique fingerprinting" as a pen register — and the defendant there was a vendor, not a website). Beam runs fp2 + fp3 fingerprints and a cross-tenant identity graph.
2. Beam's existing SendGrid pipe cannot legally carry cold outbound. Twilio SendGrid, Resend, Postmark and Amazon SES all prohibit purchased lists, scraped/harvested addresses, and third-party-sourced consent. Routing outbound through the same account that sends Beam's transactional mail risks losing both.
3. Outbound likely makes Beam a registrable data broker in California ($6,000/yr, DROP deletion polling every 45 days from 1 Aug 2026) — and Beam's cross-tenant identity graph may already trigger that today, independent of outbound.

## 1. Inbound risk reality check

### 1a. The CIPA wave

| Item | Fact | Date | Source |
|---|---|---|---|
| Statutory damages | $5,000 per violation, Cal. Penal Code §637.2, no proof of harm | — | consentpixel.com/blogs/cipa-lawsuit-tracker/ |
| Theory origin | Greenley v. Kochava, 684 F. Supp. 3d 1024 (S.D. Cal.) — SDK that "identifies consumers, gathers data, and correlates that data through unique fingerprinting" is a pen register; MTD denied. First federal case citing §638.51 | 27 Jul 2023 | privacylaw.proskauer.com (opinion PDF); klgates.com |
| Volume | 50k–100k CIPA claims (suits + demand letters) since 2022; 49 active suits tracked | Aug 2026 | consentpixel.com |
| Pushback | Multiple CA courts held §638.51 doesn't reach internet comms or data collected "about visitors' devices, from visitors' devices" | 2024–Mar 2025 | insideclassactions.com (Covington) |
| 2026 status | Split persists; theory "remains viable"; IP-only capture gets skeptical treatment | 2026 | btlaw.com (Barnes & Thornburg) |

### 1b. Who gets sued

Both, but the website operator is the primary defendant; vendors are pulled in on "aided and abetted" theories (Barnes & Thornburg 2026).

| Case | Court / filed | Defendant type | Relevance |
|---|---|---|---|
| Rounds v. Development Dimensions Int'l | — | Website operator | Closest analogue: alleges the 6sense SDK used "geolocation, device, browser-cookie data to de-anonymize visitors." Vendor's tech, customer is the named defendant. |
| Conner v. Toyota | L.A. Cty. Sup. Ct., 15 Jul 2026 | Website operator | Fingerprinting theory; tracking after opt-out |
| Hartigan v. Ulta | S.D. Cal., 11 Aug 2026 | Website operator | Ongoing |
| Frasco v. Flo Health | N.D. Cal., verdict 1 Aug 2025 | App + vendors | $59.5M settlement — the anchor number |
| Greenley v. Kochava | S.D. Cal., 27 Jul 2023 | Vendor (data broker) | Fingerprinting = pen register |
| Named as vendors elsewhere | — | Meta (pixel), FullStory, Hotjar, Microsoft Clarity | consentpixel.com |

RB2B / Retention.com / Warmly / Opensend / Customers.ai / Vector / Kount as named CIPA defendants: NOT FOUND in six targeted searches (UNVERIFIED — absence of found evidence; PACER needed).

### 1c. California SB 690 — the swing factor

As introduced (passed Senate 3 Jun 2025): broad CIPA exemption for "commercial business purpose" — superseded. As amended: limits §638.51 website/app/mobile claims to Attorney General enforcement only (kills the private pen-register cause of action). Cleared the Legislature; Senate concurred 28 Aug 2026; awaiting the Governor as of 31 Aug 2026. NOT law. Sources: nortonrosefulbright.com, spencerfane.com, duanemorris.com. If signed, the private §638.51 demand-letter engine against websites largely stops.

### 1d. FTC — the supply-chain theory that maps onto Beam

| Action | Date | Outcome | Why it matters |
|---|---|---|---|
| FTC v. Kochava, D. Idaho | MTD granted May 2023 → amended complaint survived 3 Feb 2025 → proposed settlement 4 May 2026 | Settled | Long, expensive, survivable |
| X-Mode/Outlogic; InMarket | Jan 2024 | Banned from selling precise location data | — |
| Gravy Analytics / Venntel; Mobilewalla | Orders 3 Dec 2024; finalized Jan 2025 | Consent orders | Mobilewalla faulted for a "superficial" review of its suppliers' consent disclosures — exactly Beam's RB2B / Leadpipe / Capturify / PDL / Hunter / Apollo chain. Signing a DPA is not diligence. |

Sources: ftc.gov press release (Gravy/Venntel); federalregister.gov (Mobilewalla); ftc.gov Kochava timeline; whitecase.com.

### 1e. State privacy / GPC enforcement

| Action | Amount | Date | Holding |
|---|---|---|---|
| Cal. AG v. Sephora | $1.2M | Aug 2022 | Third-party trackers = "sale"; ignoring GPC is a violation |
| CPPA v. Honda | — | Mar 2025 | First CPPA enforcement action |
| CPPA v. Todd Snyder | $345,178 | 1 May 2025 | GPC ignored ~40 days via misconfigured consent tool |
| CPPA "Data Broker Strike Force" + registration enforcement advisory | — | 17 Dec 2025 | cppa.ca.gov |

Beam's GPC/DNT → sticky `do_not_resolve` is the correct control. The privacy-hold Clear endpoint is the surface a plaintiff would attack; have counsel bless it.

### 1f. EU

| Action | Amount | Date | Holding |
|---|---|---|---|
| CNIL v. KASPR | €240,000 | 5 Dec 2024 | Chrome extension harvesting LinkedIn contact details incl. restricted-visibility users; 160M-contact DB; 5-year retention; no Art 13/14 information. Ordered to stop + delete. |
| ICO v. Experian | Enforcement notice, no fine | Upper Tribunal 23 Apr 2024 | ICO lost on all five grounds; survived: a narrowed Art 14 notice duty to 5.3M people whose data came from open sources. |

### 1g. Candid conclusion on the premise

| Question | Answer |
|---|---|
| Beam-as-vendor inbound risk | Real, medium, mostly non-CIPA. CIPA vendor liability exists (Greenley) and Beam's fp2/fp3 is the blessed fact pattern, but plaintiffs prefer the operator and SB 690 may remove the private hook. Larger vendor exposures: CCPA "sale" + data broker registration for the cross-tenant graph, and the FTC/Mobilewalla supplier-consent-diligence theory. Neither addressed by adding outbound. |
| Beam's customers' inbound risk | Real and immediate (Rounds v. DDI pattern). A live sales objection and churn/indemnity vector today. |
| Does outbound reduce it? | No. Exposure attaches to shipping the pixel and writing the graph. Outbound is additive and imports data-broker registration, GDPR Art 14, CASL, UWG §7, ESP AUP termination risk. It reduces inbound risk only if inbound is de-emphasized — an outbound-only SKU with no pixel, or pixel default-off. Honest framing: diversification + a better sales story, not risk reduction. Reselling Apollo/PDL contacts makes the California data-broker definition fit better, not worse. |

## 2. Outbound risk map by recipient jurisdiction

| Jurisdiction | Consent basis | B2B exemption? | Mandatory in message | Opt-out SLA | Penalty | Verdict |
|---|---|---|---|---|---|---|
| US — CAN-SPAM | Opt-out; no consent needed | None needed ("no exception for business-to-business email") | Honest headers; non-deceptive subject; identify as ad; valid physical postal address; opt-out mechanism | 10 business days | Up to $53,088 per email; criminal exposure for harvested/dictionary-attack addresses | GREEN |
| Canada — CASL | Consent required (express or implied) | Partial: implied consent via conspicuous publication (address published by the person, no "no unsolicited CEM" statement, message relevant to role); CRTC: higher bar than mere public availability (Blackstone Learning) | Sender ID + contact + unsubscribe | 10 business days | AMP up to CAD $1M individual / $10M organization per violation | AMBER — pattern-guessed / provider-inferred emails fail this test |
| UK — PECR + UK GDPR | Corporate bodies: no consent needed | Yes — best in Europe; individuals, sole traders, unincorporated partnerships need consent/soft opt-in | Sender ID + opt-out; UK GDPR Art 14, LIA, right to object still apply | Prompt; suppression list | ICO PECR up to £500k; UK GDPR up to £17.5M / 4% | GREEN-AMBER — best EU-adjacent launch market |
| France — CNIL | Opt-out for B2B | Yes if message relates to professional role, sender identified, easy opt-out every message; generic role addresses (contact@, info@) outside | Sender ID + opt-out | Absolute right to object | GDPR scale; SOLOCAL €900k (date UNVERIFIED) | AMBER |
| Germany — UWG §7(2) no. 2 | Prior express opt-in | NO exemption, no legitimate-interest route | — | — | Up to €300,000 per case + Abmahnung industry | RED — block by default |
| Netherlands, rest of EU/EEA | Varies | Varies | — | — | — | UNVERIFIED per-country — treat as RED until researched |
| EU — GDPR overlay | Art 6(1)(f) legitimate interest available for B2B with documented LIA; does not override national ePrivacy opt-in | — | Art 14 notice (see §3) | Right to object absolute | €20M / 4% | AMBER/RED |
| Australia — Spam Act 2003 | Consent express or inferred | Yes — conspicuous publication of a work address + message relevant to role; ~2 years reasonable post-transaction | Business name + contact; functional unsubscribe ≥30 days; "5 working days" figure UNVERIFIED | | Up to AUD 2.22M/day individuals, AUD 11.1M/day corporations | AMBER |
| Vietnam — Decree 91/2020/NĐ-CP (eff. 1 Oct 2020) | Express prior consent | No | — | — | VND 5–10M no consent; VND 80–100M for contacting the national Do-Not-Advertise register (khongquangcao.ais.gov.vn) | RED |
| Singapore — Spam Control Act + PDPA | Opt-out for bulk unsolicited | Yes — B2B excluded from DNC; addresses must be lawfully sourced (not scraped); DNC covers phones not email | Unsubscribe ≥30 days; `<ADV>` label UNVERIFIED | 30-day facility | PDPA penalties | AMBER |

Sources: FTC CAN-SPAM Compliance Guide; CRTC CASL FAQ + implied-consent guidance; ICO PECR electronic mail marketing; CNIL prospection commerciale; GDPR Art 14 (gdpr-info.eu); Decree 91/2020 full text (luatvietnam.vn) + PwC Vietnam brief; Norton Rose (Spam Act); Mondaq Singapore; srd-rechtsanwaelte.de (UWG §7).

Most useful line: the US is a pure opt-out regime with no B2B carve-out needed, per-email penalties enforced only by the FTC/State AGs (no private right of action under CAN-SPAM), and no Article-14 analogue. US-first is a categorically different compliance shape.

## 3. Data-broker / provider-chain obligations

3a. Controller vs processor — no processor shield. ZoomInfo: independent controller, C2C DPA, customer relies on legitimate interests. Apollo: does not state status; no mention of Art 14; "You're responsible for configuring Apollo according to your organization's privacy requirements"; EU toggles only when Apollo can geolocate. Implication: Beam is an independent controller of every prospect record; so is Beam's customer; Beam cannot inherit a provider's Art 14 notice.

3b. GDPR Article 14 — the operational killer. Notice within one month, or at the latest at the time of the first communication (Art 14(3)). Art 14(5) exemptions do not save cold email: you are already writing to the person; the notice block costs nothing. Art 14(2)(f) requires disclosing the source. Experian narrowed but preserved the Art 14 duty for open-source-sourced data.

3c. CCPA "sale": Sephora establishes that disclosing PI to third parties for value is a "sale"; showing a customer purchased prospect data for money is a disclosure for monetary consideration → CCPA opt-out duties for California prospects; feeds registration.

3d. Data broker registration

| State | Definition | Registration | Penalty | Does Beam-outbound fit? |
|---|---|---|---|---|
| California (Civ. Code §1798.99.80, Delete Act) | "knowingly collects and sells to third parties the personal information of a consumer with whom the business does not have a direct relationship" | Annual Jan 1–31, $6,000 fee for 2026; DROP account; from 1 Aug 2026 poll DROP every 45 days; SB 361 (8 Oct 2025) expanded disclosures | $200/day, no cap | YES on its face — and the existing cross-tenant `beam_identity_graph` arguably already fits |
| Texas | Collects, processes, or transfers personal data not collected directly + threshold (≥50% revenue or ≥50,000 individuals) | Annual, Secretary of State | $100/day, max $10k/yr | Likely yes past 50k individuals |
| Vermont (Act 171) | "Brokered personal information" excludes publicly available info relating to a consumer's business or profession | Annual + opt-out disclosure | $50/day, max $10k/yr | Probably NO for a pure B2B professional-contact product — strongest carve-out; design toward it |
| Oregon | Collects and sells or licenses brokered personal data | Annual, DCBS | $500/day, max $10k/yr | Likely yes |

Sources: cppa.ca.gov data broker registry + regs; calawyers.org four-state comparison; Vermont AG Act 171 guidance; privacyrights.org (DROP). Statute text not fetched directly (network policy) — verify with counsel.

3e. DPA / sub-processor: signed DPA with every provider (mostly C2C); published sub-processor list; documented supplier-consent diligence file (Mobilewalla makes a superficial review the violation itself).

## 4. Compliant-outbound requirements checklist

| # | Control | MUST/SHOULD | Driven by | Beam today |
|---|---|---|---|---|
| 1 | Working opt-out link in every message | MUST | CAN-SPAM, CASL, PECR, CNIL, Spam Act | Has |
| 2 | RFC 8058 one-click: `List-Unsubscribe-Post: List-Unsubscribe=One-Click` + HTTPS `List-Unsubscribe` URI, DKIM-signed, no cookies/auth, process within 48h | MUST (Google bulk); SHOULD always | Google/Yahoo Feb 2024 | New |
| 3 | Opt-out honored ≤10 business days; suppression checked at send time, not campaign-build time | MUST | CAN-SPAM, CASL | Partial |
| 4 | Valid physical postal address in every message (customer's address, needs a field) | MUST | CAN-SPAM; CASL/Spam Act | New |
| 5 | Honest From/Reply-To/Subject | MUST | CAN-SPAM (criminal exposure) | Partial |
| 6 | Identify as advertisement where not obvious | MUST | CAN-SPAM | New |
| 7 | Per-contact lawful-basis + source record (provider, date, field, confidence) | MUST | GDPR Art 14(2)(f), accountability; CASL burden of proof | New — highest-value new schema |
| 8 | Art 14 notice text in first email to EU/UK/EEA recipients (identity, purposes, legal basis + interests, categories, source, retention, right to object, right to complain) | MUST (EU/UK) | GDPR Art 14(3) | New |
| 9 | Documented LIA per outbound use case | MUST (EU/UK) | Art 6(1)(f) | New |
| 10 | Global tenant suppression list | MUST | All | Has |
| 11 | Cross-tenant suppression — hash-only, non-enumerable, applied silently at send time, never surfaced | SHOULD | Minimization | New |
| 12 | Bounce/complaint handling; `do_not_email` on hard bounce; complaint-rate monitor <0.3% (target <0.10%) | MUST | Google/Yahoo/Microsoft | Partial |
| 13 | Role/generic address blocklist (info@, contact@, sales@, support@, abuse@, postmaster@) | SHOULD | Deliverability; SendGrid AUP | New |
| 14 | Recipient-jurisdiction gating: hard-block DE and VN; default-off EU/EEA; allow US and UK-corporate; amber-gate CA/AU/SG | MUST (DE/VN) | UWG §7, Decree 91 | New (recipient country resolution via existing geoip/ip-org) |
| 15 | DSAR / erasure propagation to sourced data + permanent tombstone so re-import cannot resurrect | MUST | GDPR Arts 15–17; CA Delete Act DROP | Partial |
| 16 | Retention limits on prospect data + documented policy (KASPR faulted for 5-year retention) | MUST | GDPR Art 5(1)(e) | Partial |
| 17 | CA data broker registration + DROP account + 45-day polling | MUST if definition fits | Delete Act | New — check whether inbound already triggers it |
| 18 | CCPA opt-out-of-sale for prospects + GPC honoring on Beam's own site | MUST | CCPA, Sephora, Todd Snyder | Partial |
| 19 | Audit log: who approved which campaign/message, when, against which contact set | SHOULD | All | New |
| 20 | Provider DPAs + published sub-processor list + dated supplier-consent diligence file | MUST | Mobilewalla; GDPR Art 28/26 | New |
| 21 | Never use harvested/dictionary-generated addresses; no pattern-guessed emails presented as verified | MUST | CAN-SPAM criminal provision; CASL | New — constrains Hunter/Apollo pattern-inference |
| 22 | SPF + DKIM + DMARC + valid PTR + TLS on every sending domain; Beam verifies and refuses otherwise | MUST | Google/Yahoo/Microsoft | New |

## 5. Sending infrastructure

| Path | Legal/AUP status | Ceiling | Verdict |
|---|---|---|---|
| (a) Customer's own Gmail/Workspace via OAuth (Beam today) | Published cap 2,000 external recipients/day on paid Workspace; over-limit = 1–24h block; practical safe cold volume 100–150/day/inbox (trade consensus); Google Workspace AUP prohibits "large volumes of unwanted email, promotions, advertisements or other solicitations" | ~100–150/day/mailbox | Recommended default |
| (b) Customer's SendGrid / transactional ESP | SendGrid prohibits purchased or rented lists; recipients who have not affirmatively consented; unsolicited bulk; addresses obtained from the internet or social media; generic aliases without consent; third-party/lead-generator consent. Postmark, Resend, SES likewise prohibit cold outreach | — | DO NOT USE for cold outbound |
| (c) Dedicated cold-email platform, white-labeled/embedded | Purpose-built; makes Beam an outbound-infrastructure reseller | High | v2 — as BYO-account connector, not resale |

Sources: workspace.google.com/terms/use_policy (geo-localized fetch); support.sendgrid.com prohibited content/uses + opt-in requirements; resend.com/legal/acceptable-use; mailreach.co (Workspace limits).

Cold-email platform comparison (trade-press pricing, UNVERIFIED at the cent level):

| Provider | Domains + mailboxes? | Warmup | Rotation | API | White-label | Price | Min contract |
|---|---|---|---|---|---|---|---|
| Instantly | Separate paid modules (Pre-Warmed Accounts, DFY) | ✅ | ✅ | ✅ (advanced API gated to Light Speed) | Not headline | $47 / $97 / $358 per mo | Monthly |
| Smartlead | SmartSenders add-on ~$13–19/domain/yr + ~$4–9/mailbox/mo | ✅ | ✅ | ✅ from Pro | ✅ ~$29/client/mo, isolated workspaces + per-client API token | $39 / $94 / $174 / $379 per mo | Monthly |
| EmailBison | ✅ dedicated server + IP per client | ✅ | ✅ | ✅ | ✅ full white-label, agency pricing | UNVERIFIED | UNVERIFIED |
| Salesforge (+ Mailforge / Infraforge / Warmforge) | ✅ | ✅ Warmforge | ✅ | ✅ Open API, webhooks | ✅ whitelabel reseller program, 20% rev-share | Mailforge ~$3/mailbox/mo; Infraforge $4/slot/mo + $14/yr per .com | UNVERIFIED |
| Maildoso | ✅ SMTP-first | ✅ | ✅ | UNVERIFIED | UNVERIFIED | From $0.49/mailbox at scale; 30 mbx $75/mo; 300 $570/mo | UNVERIFIED |
| Zapmail | ✅ real Google Workspace / M365 mailboxes | ✅ | ✅ | UNVERIFIED | UNVERIFIED | ~$3.00–3.50/mailbox/mo | UNVERIFIED |
| Mailreach | ❌ warmup + monitoring only | ✅ | ❌ | UNVERIFIED | UNVERIFIED | UNVERIFIED | — |
| Plusvibe, Superwave | UNVERIFIED — no source retrieved | | | | | | |

Range: $0.40–$4.50 per inbox/month.

Bulk-sender requirements: Google (from 1 Feb 2024) all senders: SPF or DKIM, valid PTR, TLS, spam rate <0.3% (recommend <0.10%); bulk = 5,000+/day to Gmail adds SPF and DKIM, DMARC, aligned From, one-click unsubscribe; "Don't send messages to people who didn't sign up." Microsoft (from 5 May 2025) 5,000+/day: SPF + DKIM + DMARC (min p=none); rejected `550 5.7.15`. Yahoo mirrors Google (specifics UNVERIFIED). At 1k/month (~33/day) or 10k/month (~330/day) per domain a customer is below both bulk thresholds, but the <0.3% spam rate and auth rules apply to all senders; ship RFC 8058 unconditionally anyway.

Recommendation for a solo founder shipping in weeks: ship (a), do not ship (b), defer (c) to v2 as BYO-account. Keep customer-owned mailbox OAuth (Gmail/Workspace, add Microsoft 365), capped at 30–50/day/mailbox: puts the legal sender, domain reputation and abuse liability on the customer; zero new vendor contracts and COGS; avoids the SendGrid/Resend/SES AUP violation; matches "AI drafts, the human approves and sends" literally. Move Beam's transactional mail off any account that might ever touch outbound. Counter-position to explee's pre-warmed pool: "We send from your domain, not a burner." v2: BYO-key connector to Smartlead/Instantly rather than white-label resale.

Where "human approved" sits: the law cares about content, footer, opt-out, lawful basis, sender identity — not who pressed send. Sequences are legal if every step carries the footer + opt-out and suppression is re-checked immediately before each send. Campaign-level approval (human approves ICP filter + every step's copy template) is the defensible middle; do not market "a human reads each email" once sequences ship. The genuinely risky move: AI generates per-recipient copy AND auto-sends with no human seeing that variant — rule: any AI-personalized token not derived from an approved template must be human-reviewed or the send is suppressed. Hard stops: any reply, bounce, opt-out, new suppression, erasure request → sequence halts for that contact.

## 6. LinkedIn outbound leg

| Fact | Date | Detail |
|---|---|---|
| hiQ v. LinkedIn, 9th Cir. No. 17-16783 | 18 Apr 2022 | Narrow CFAA reading: public scraping not "without authorization" |
| …but hiQ lost | 6 Dec 2022 | Consent judgment: $500,000, liability under trespass to chattels and misappropriation, permanent injunction, delete all code and data |
| LinkedIn v. Nubela (Proxycurl), N.D. Cal. | Filed 24 Jan 2025 | Breach of contract, fraud, CFAA, UCL, Lanham Act, misappropriation |
| Proxycurl shut down | 4 Jul 2025 | Settled; permanent injunction requiring deletion (28 Jul 2025); ~$10M revenue business |
| User-side enforcement | 2025–2026 | LinkedIn UA prohibits automation incl. headless browsers and detectable extensions; bans described as permanent (secondary-sourced, UNVERIFIED); Sales Navigator API "not currently accepting new partners" |

Risk tier for Beam's extension: (a) user-triggered one-click send, user's own session, human-paced, no bulk fetch — customer risk medium (technically a UA violation, no bot-like signature), Beam risk low — KEEP. (b) scheduled/queued automation — customer risk high (permanent loss of professional identity), Beam risk medium-high (Proxycurl proves LinkedIn sues the tool vendor) — never ship as default. (c) server-side scraping / Beam-side LinkedIn corpus — existential; hard ban. Note: Beam's stack listed Proxycurl (API dead 4 Jul 2025) — a removal plan `proxycurl-removal_22-08-26` already exists.

## 7. Positioning / sales implication

"Outbound is legally safer" is false as stated; "easier to sell" is true for a different reason: outbound is a familiar, twenty-year-old, opt-out regulatory regime in the US with no private right of action, so a US buyer's legal team has a template for it, whereas visitor de-anonymization is an unfamiliar category with $5,000-per-violation demand letters circulating. Outbound sells more easily because it is legally legible, not legally lighter. An outbound-only SKU with no pixel is the one configuration that genuinely reduces inbound risk to zero. The single most important compliance feature to market: a per-contact provenance record — "for every prospect, we show you where the data came from, on what date, from which source, and we put that source in the first email" — it is the GDPR Art 14 requirement, the CASL burden-of-proof, the Mobilewalla supplier-diligence answer, and the one claim a "pre-warmed domains" competitor structurally cannot make. Sell provenance, not volume.

## 8. Questions for the founder (Leg D)

Q1 Launch geography: (A) US-only, hard-block everything else ← RECOMMENDED · (B) US + UK-corporate · (C) US + UK + FR/NL · (D) Global with per-country gating.
Q2 Sending infrastructure: (A) customer's own Gmail/Workspace + Microsoft 365 via OAuth, 30–50/day/mailbox cap ← RECOMMENDED · (B) Beam's SendGrid — AUP violation, will also take down transactional mail · (C) white-label resale of Smartlead/EmailBison/Salesforge · (D) BYO-key connector to Smartlead/Instantly (v2).
Q3 Autopilot follow-ups: (A) per-message approval only, no sequences · (B) campaign-level approval: human approves ICP filter + every step's copy template; hard stops on reply/bounce/opt-out/new suppression; AI tokens outside an approved template require review ← RECOMMENDED · (C) full autopilot with AI per-recipient copy.
Q4 EU/EEA recipients: (A) blocked by default; DE and VN hard-blocked with no override; other EU/EEA unlockable only after customer completes an LIA and Beam's Art 14 notice block ships ← RECOMMENDED · (B) blocked by default, one-click override · (C) allowed with warning.
Q5 Data broker posture (answer before outbound ships): (A) written counsel opinion on whether (i) the existing cross-tenant `beam_identity_graph` and (ii) planned outbound resale each trigger CA Civ. Code §1798.99.80 ← RECOMMENDED · (B) register in California proactively as a trust badge · (C) design to Vermont's carve-out · (D) defer.
Q6 Product shape: (A) one product, pixel + outbound bundled · (B) two SKUs: "Inbound (pixel)" and "Outbound (no pixel)", separately purchasable ← RECOMMENDED (only configuration under which "để không bị dính legal" becomes literally true) · (C) outbound as an add-on that requires the pixel.

## Open / unverified items

1. No CIPA docket found naming RB2B, Retention.com, Warmly, Opensend, Customers.ai, Vector or Kount (PACER check needed).
2. CA SB 690 gubernatorial action — pending as of 31 Aug 2026; re-check before finalizing any inbound risk narrative.
3. Australia "5 working days" unsubscribe SLA — unverified.
4. Singapore `<ADV>` label — unverified.
5. Netherlands and remaining EU/EEA ePrivacy implementations — not researched; treat as RED.
6. Yahoo Feb 2024 specifics — assumed to mirror Google.
7. CNIL SOLOCAL €900k date/docket — secondary source only.
8. Plusvibe, Superwave, Mailreach — no usable source.
9. EmailBison pricing/minimum — not published.
10. Google Workspace AUP English wording — re-read before quoting.
11. CA Civ. Code §1798.99.80 statutory text and RFC 8058 normative text — blocked by network policy; secondary sources.
12. Proxycurl in Beam's live waterfall — API died 4 Jul 2025 (removal plan exists).

**Status:** DONE_WITH_CONCERNS. Concerns: SB 690 signature and CA data-broker applicability of the existing graph are decision-critical and unresolved; the "vendors get sued" conclusion rests on Greenley v. Kochava plus vendor-naming in pixel/session-replay cases, not a direct visitor-ID analogue; several jurisdictional details and most infra pricing are secondary-sourced or unverified.
