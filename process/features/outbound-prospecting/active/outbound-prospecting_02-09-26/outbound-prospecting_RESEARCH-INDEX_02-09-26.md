---
name: outbound-prospecting-research-index
description: "Index of the four RESEARCH legs for outbound prospecting — BLUF, per-leg scope, founder decisions pending, pre-existing defects surfaced"
feature: outbound-prospecting
phase: RESEARCH
date: 02-09-26
type: reference
status: research-complete, awaiting founder decisions before SPEC
---

# Outbound Prospecting — RESEARCH Index (02-09-26)

Four read-only research legs were produced 02-09-26 and are persisted verbatim in this task folder. This index links them, records the founder decisions still pending before SPEC, and lists pre-existing defects the research surfaced. No code was changed.

## BLUF

1. The founder premise "outbound = less legal + easier to sell, just Apollo API" is half right. Easier to sell: yes, because CAN-SPAM is a legible opt-out regime. Less legal: no, because CIPA/CCPA/data-broker exposure attaches to the pixel and the cross-tenant graph; only a pixel-free outbound SKU reduces it.
2. Apollo ToS (10 Aug 2026) prohibits BYOK-in-product except via the OAuth partner flow and prohibits a Beam-owned multi-tenant key. The sanctioned route is the Data Reseller Program, with unpublished pricing. Apollo sells visitor-ID, so Beam is a competitor in Apollo's sole discretion.
3. People Data Labs §2.2 is the only standard agreement found that licenses displaying provider data to your own customers (2023 archive; confirm). Hunter has the best economics and is silent on redistribution. Google Places and LinkedIn scraping are prohibited. Realistic cost is $0.02–0.06 per verified email, so licensing, not cost, is the constraint.
4. The repo already has ~80% of outbound via phantom visitors in `contact_importer.py` and a throttled Apollo search. The blockers are policy: `is_emailable_identity` refuses apollo/hunter provenance, tenancy is keyed to a pixel `Site`, billing meters identified visitors, and the SendGrid AUP forbids cold email.
5. explee is a managed cold-email service sending from its own pre-warmed domain pool at $0.03 per email sent, with autonomous replies; its data is aggregated, not proprietary. The inbound+outbound market gap sits between Unify ($20/seat) and Amplemarket ($600/mo).
6. Recommended shape: US-only launch, customer-owned Gmail/M365 OAuth sending, campaign-level human approval with hard stops, DE/VN hard-blocked, a per-tenant prospect store walled off from `beam_identity_graph`, and per-contact provenance as the marketed differentiator.

## Research legs

| Leg | File | Scope |
|---|---|---|
| A | `research-a-repo-map_REF_02-09-26.md` | Internal repo map — what outbound reuses as-is, conflicts with, and must not break (phantom visitors, `is_emailable_identity` guardrail, pixel-keyed tenancy, billing units, in-flight work, test gaps) |
| B | `research-b-explee-competitors_REF_02-09-26.md` | explee (AutoGTM) teardown + inbound/outbound competitor landscape, positioning gaps and traps, MVP feature list |
| C | `research-c-apollo-provider-licensing_REF_02-09-26.md` | Apollo API capability map + ToS analysis, alternative-provider licensing table, unit economics, integration notes, repo call-site defects |
| D | `research-d-legal-sending-infra_REF_02-09-26.md` | Legal posture inbound vs outbound (CIPA, FTC, data broker, GDPR Art 14, per-jurisdiction rules), compliance checklist, sending infrastructure, LinkedIn leg |

## Founder decisions pending (asked 02-09-26)

1. Product shape — one product vs two SKUs (incl. a pixel-free outbound SKU).
2. Data licensing posture — BYOK-only vs Beam-owned keys on signed reseller agreements vs hybrid.
3. Provider anchor — PDL search + Hunter email/verify + MillionVerifier vs Apollo-first.
4. Sending + approval model — campaign-level approval + customer-owned mailboxes vs per-message vs autopilot.
5. Launch geography and jurisdiction gating.
6. Pricing unit — separate outbound credits vs unified credit vs BYOK flat fee.
7. Tenancy without a pixel — `Site` with `tracking_enabled=False` vs new `Workspace` entity.

## Pre-existing defects surfaced (not caused by this work)

- `is_emailable_identity` called with 1 of 3 args at `hot_alert.py:88` and `outcome_digest.py:226`; neither file is in `_GUARDED_FILES`.
- `-m unit` deselects `test_outbound_identity_gate.py`.
- `MOCK_EXTERNAL_APIS` not honored on the email send path nor in `apollo.py` / `hunter.py`.
- `apollo.py:44` calls the deprecated `/v1/mixed_people/search` path and treats the placeholder `email_not_unlocked@domain.com` as a real address.
- `config.py:975-976` provider free-tier comments stale (Hunter 50/mo, Apollo 900 credits/seat/year).
- `api_pricing.py` PDL estimate `0.01` vs $0.28 self-serve.
