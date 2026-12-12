---
name: outbound-prospecting-research-a
description: "Internal repo map — surfaces an Apollo-API-driven outbound prospecting capability would reuse, extend, or must not break (phantom visitors, is_emailable_identity guardrail, pixel-keyed tenancy, billing units, in-flight work, test gaps)"
feature: outbound-prospecting
phase: RESEARCH
date: 02-09-26
type: reference
status: research-complete, awaiting founder decisions before SPEC
---

# RESEARCH Findings — Outbound Prospecting Capability (Leg A: internal repo map)

Produced 02-09-26 by vc-research-agent (opus). Read-only; no repo mutation.

## Context Envelope

```yaml
context-envelope:
  feature: campaigns-outreach (candidate — recommend NEW folder, see Q8)
  phase: RESEARCH
  session-goal: Map repo surfaces an Apollo-API-driven outbound prospecting capability would reuse, extend, or must not break
  branch: main
  worktree: main
  context-group: none (root all-context.md + tests/all-tests.md)
  blast-radius-packages: apps/api/services/identity_providers, apps/api/services/{campaign_sender,contact_importer,identity_classification,usage_limits,billing}, apps/api/routers/{contacts,campaigns,segments,api_keys}, apps/api/models/{visitor,campaign,segment,api_usage}, apps/web/src/lib/{plans.ts,api.ts}
  active-plan: none (research only)
  test-runner: pytest (unit + integration lanes) | playwright (web/pixel/extension e2e)
  validate-contract: none
```

## TL;DR

**Beam already contains ~80% of an outbound product.** `contact_importer.py` already mints **"phantom visitors"** — contactable identities for people who never visited the site — and every downstream system (segments, campaign_sender, dashboards, suppression, CRM push) works on them unmodified. An Apollo-sourced prospect is structurally the same object as an imported CSV contact. **Apollo people-SEARCH is already wired** (`mixed_people/search`), just crippled to `per_page: 1`.

The two real blockers are **guardrails, not plumbing**: (1) `is_emailable_identity()` hard-refuses `apollo`/`hunter` provenance by design — an Apollo prospect is un-emailable today; (2) everything is keyed to `Site.site_id`, and a `Site` is a tracked website with a pixel — a tenant with no pixel has no home for outbound.

## Scope and Blast Radius

| In scope (outbound would touch) | Out of scope (do not disturb) |
|---|---|
| `apps/api/services/identity_providers/{apollo,hunter,base}.py` | Pixel ingest (`apps/pixel/`, `routers/events.py`) |
| `apps/api/services/identity_classification.py` (the guardrail) | EvalLayer / agent detection (`agent_*`) |
| `apps/api/services/contact_importer.py` + `routers/contacts.py` | Identity co-op ledger (`identity_coop.py`) — separate credit system |
| `apps/api/services/campaign_sender.py`, `email_rate_limiter.py`, `suppression.py` | ip-org / RPKI / CAIDA pipeline |
| `apps/api/agents/{segmenter,campaign_planner,prompt_safety}.py` | Onboarding canary / reveal |
| `apps/api/services/{billing,usage_limits,usage_logger,api_pricing}.py` | Ads audiences (`services/ads/`) — reusable but untouched |
| `apps/api/models/{visitor,campaign,segment,api_usage,api_key}.py` | |
| `apps/web/src/lib/{plans.ts,api.ts,api-types.ts}`, `dashboard/{contacts,campaigns,segments}` | |

## Key Facts

### Q1 — REUSABLE as-is

| Surface | File:line | Why it works for outbound unchanged |
|---|---|---|
| Phantom-visitor pattern | `apps/api/services/contact_importer.py:1-20` | Each imported row becomes a PHANTOM `Visitor` (`visitor_id = f"import:{contact_id}"`, `is_imported_contact=True`) plus a seeded `IdentifiedVisitor`; every existing join (segments, campaign_sender, dashboards, aggregator) works unmodified. This is the outbound data model, already built and shipped. |
| Imported-contacts router | `apps/api/routers/contacts.py:1-13` | Framed as "CREATES identities … so a customer can reach their own list through Beam's existing campaign guardrails before those contacts ever visit the site." |
| Campaign send loop | `apps/api/services/campaign_sender.py:340-420` | Suppression, double-send unique constraint, hourly cap reserve/release, personalization — keyed on `(site_id, visitor_id)`, agnostic to origin. |
| Never-double-send | `apps/api/models/campaign.py:47-56` | DB-level `UniqueConstraint(campaign_id, visitor_id, channel)`. |
| Suppression | `apps/api/services/suppression.py`, `contact_importer.py:47-56` | `SUPPRESSED_SCOPES = (*GRAPH_WRITE_BLOCKING_SCOPES, "do_not_email", "do_not_sell")` applied at contact-mint time. Reusable for prospect mint. |
| Segments + segmenter | `apps/api/models/segment.py:11-28`, `agents/segmenter.py:59-70` | `SegmentMember` is `(segment_id, visitor_id, site_id)`; segmenter input built from `Visitor` + `IdentifiedVisitor` + `EnrichmentProfile`; phantom rows qualify. |
| Campaign planner + drafts + human approval | `agents/campaign_planner.py`, `models/draft.py:19-25` (`DraftStatus.pending/approved/rejected/sent`) | Channel- and origin-agnostic. |
| Prompt-injection fence | `agents/prompt_safety.py` (`sanitize_profiles`/`wrap_untrusted`) | Apollo-returned bios are hostile input by the same rule as visitor data. |
| CRM push / ads push / CSV export | `services/crm/`, `services/ads/`, `services/csv_exporter.py` | All read `IdentifiedVisitor`. |
| BYOK key vault | `routers/api_keys.py:1`, `services/key_vault.py`, `models/api_key.py` | Encrypted per-user provider keys with test-call validation; `ALLOWED_PROVIDERS` list. |
| Cost ledger | `models/api_usage.py:11-48` | `ApiUsageLog(site_id, provider, category, operation, units, cost_usd)`; categories `identity|enrichment|email|ai|osint`; adding `prospecting` is one string. |
| LinkedIn extension + phantommm | `apps/extension/README.md:1-12`, `services/phantommm_client.py:130-265` | `start_outreach` / `start_campaign` against LinkedIn with a user's own session — a ready outbound channel. |
| Retry / provider-unavailable taxonomy | `identity_providers/base.py:36-80` | `ProviderUnavailableError` vs `ProviderNotConfiguredError` vs `None`=no-match. |

### Q2 — CONFLICTS ("everything came from the pixel")

| Assumption | Evidence | Impact on outbound |
|---|---|---|
| A tenant = a tracked website | `models/site.py:11-23` — `Site(site_id, user_id, url, daily_resolution_budget)`; `Segment.site_id`, `Campaign.site_id`, `SegmentMember.site_id`, `CampaignTouchpoint.visitor_id` all key off it | A customer with no pixel has no `Site`, therefore no segments, campaigns, email cap bucket, budget. Either outbound requires a Site row (`Site.tracking_enabled` already exists, `site.py:60`) or every table needs a second tenancy key. **#1 architectural decision.** |
| Identity comes from a resolver run | `contact_importer.py` bypasses it by minting `resolution_provider="contact_import"` and `identity_status="identified"` | Precedent exists; a new `"apollo_prospect"` provider follows the same path. |
| Budget is "visitor lookups per day" | `services/usage_limits.py:68-80` counts DISTINCT `ResolutionLog.visitor_id`; `Site.daily_resolution_budget` default 50 | Metering prospects here would silently eat inbound budget. |
| Billing meters "identified visitors/mo" | `services/billing.py:60-63` `get_plan_limits`; `plans.ts:24,38,46` | Outbound volume is a different unit. |
| Segmenter prompt assumes retargeting | `agents/segmenter.py:20-21` "analyzing website visitors for retargeting"; output field `avg_intent_score` | Prospects have no intent score; needs an outbound prompt variant (additive). |
| Company table is IP-derived | `models/company.py:11-19` `Companies(site_id, domain, total_visitors, total_sessions, intent_score, first_seen/last_seen)` | A visit rollup, not a firmographic store. |
| `KnownContact` is the opposite of a lead | `models/known_contact.py:13-21` hash-only exclusion list | Not a prospect table. |

### Q3 — GUARDRAIL TENSION

| Guardrail | Exact enforcement point |
|---|---|
| "Company-level guesses are never emailable" | `services/identity_classification.py:119-160`. `COMPANY_LEVEL_PROVIDERS = {"hunter", "apollo"}` (`:34`). `is_emailable_identity()` returns `identity_level(provider) == "person"` → an Apollo-sourced contact is NOT emailable today. Docstring `:138-146`: "contacting them spams someone who never visited the site (CAN-SPAM / reputation / trust risk). A new provider must be added to `PERSON_LEVEL_PROVIDERS` explicitly to become emailable." |
| Call sites of that guard | `services/campaign_sender.py:363`, `routers/campaigns.py:737`, `services/csv_exporter.py`, `services/hot_alert.py:88`, `services/outcome_digest.py:226` |
| 50 emails/hour/site | `services/email_rate_limiter.py:24-40` `check_and_reserve_email`, Redis `email_rate:{site_id}:{hour}`, cap `settings.max_emails_per_hour_per_site` (`config.py:1514`). Fails OPEN on Redis error (`:37-40`). Reserved at `campaign_sender.py:405`. |
| Human approval gate | `models/draft.py:19-25` `DraftStatus` starts `pending`; `Campaign.status` default `"draft"` with `approved_at` (`models/campaign.py:32,35`) |
| Candidate-outreach hold | `campaign_sender.py:367-378` + `config.py:402` `candidate_outreach_enabled = False` |
| Public claim | `apps/web/public/beam/index.html` meta: "see who visits your site. reach out on their turf." — inbound only. `public/beam/privacy.html` has sections `cross-tenant identity network`, `gdpr`, `ccpa`, `your responsibilities as a beam user`. Any outbound launch needs a privacy/terms amendment. |

**Tension statement for SPEC:** explee-style autopilot sending is structurally incompatible with three shipped, regression-tested guardrails. Adding `"apollo_prospect"` to `PERSON_LEVEL_PROVIDERS` would be a one-line change that silently widens the highest-priority safety helper in the repo — `tests/unit/test_outbound_identity_gate.py` exists precisely to catch that.

### Q4 — APOLLO / HUNTER TODAY

| Question | Answer (file:line) |
|---|---|
| Where do the clients live? | `apps/api/services/identity_providers/apollo.py` and `.../hunter.py` — mixins on `IdentityResolver`. |
| Does Apollo people-SEARCH exist? | YES. `apollo.py:44-50` — `POST https://api.apollo.io/v1/mixed_people/search`, header `X-Api-Key`, body `{"q_organization_domains": domain, "per_page": 1, "page": page}`; page-cycled per already-identified count (`apollo.py:22`, `_count_identified_for_domain`). Only the domain filter is used — no title/seniority/location/headcount filters. |
| Apollo response fields consumed | `apollo.py:53-63` — `email`, `name`, `city`, `state`, `country`; hardcoded `confidence_score: 0.6`. |
| Hunter | `hunter.py:41-51` — `GET https://api.hunter.io/v2/domain-search`, params `domain, api_key, limit: 5, offset`. Returns `emails[0]`; confidence = `person.confidence/100`. Requests 5 and keeps 1 — `roster_ranking.py` (built, unwired) exists to fix that waste. |
| Cost accounting | Both hardcode `cost = 0.0` — `apollo.py:28`, `hunter.py:26`. Real Apollo credit consumption is not metered. `services/api_pricing.py` knows both providers. |
| Caching | `identity_providers/base.py:16-17` — `REDIS_RESOLUTION_PREFIX = "resolution:"`, `RESOLUTION_CACHE_TTL = 30 days`. Keyed per visitor, not per prospect query. |
| Mock mode | No mock branch in either client — short-circuit only on missing key / disabled flag (`apollo.py:39`, `hunter.py:38`). `MOCK_EXTERNAL_APIS` not honored. |
| Config | `config.py:975-976` (keys), `:1012-1013` (`hunter_enabled`/`apollo_enabled`, both default True) |
| Tests | No `test_apollo*` / `test_hunter*` file. Indirect coverage via `tests/unit/test_outbound_identity_gate.py` and `test_enrichment_fallback.py`. |

### Q5 — BILLING

| Layer | File:line | Unit |
|---|---|---|
| Plan limits | `services/billing.py:60-63`, `:83-88` (`get_effective_limit` = plan + referral bonus, cap) | monthly identified visitors |
| Counter | `User.monthly_identified_count`, incremented at `billing.py:164-168`, reset `:180` | per user |
| Daily identify budget | `usage_limits.py:56-80` (`get_site_daily_budget` → `Site.daily_resolution_budget`, default 50) | per site per day |
| BYOK escape | `usage_limits.py:25-52` `BYOK_REQUIRED_PROVIDERS = {anthropic, openrouter, rb2b, proxycurl, twitter, facebook}` → unlimited | all-or-nothing |
| Cost ledger | `models/api_usage.py:37-46` — `category` ∈ identity/enrichment/email/ai/osint; `units`, `cost_usd` | per external call |
| UI copy | `plans.ts:24/38/46`, `pricing/page.tsx:54` | |

Smallest additive outbound credit: new `category="prospecting"` in `api_usage_logs` (no schema change), new `Site.monthly_prospect_budget` column (mirroring `daily_resolution_budget`), new `PLAN_PROSPECT_LIMITS` dict in `billing.py` alongside `PLAN_SITE_LIMITS` / the in-flight `PLAN_SEAT_LIMITS` (`billing.py:32-42`). Do not touch `monthly_identified_count`.

### Q6 — DATA MODEL GAP

| Neighbor | Fit |
|---|---|
| Phantom visitor (`contact_importer.py`, `Visitor.is_imported_contact`) | Closest by far; capped at 5,000/site (`contact_importer.py:60`). |
| `KnownContact` | hash-only exclusion list |
| `Company` | visit rollup keyed on IP resolution |
| `EnrichmentProfile` (`models/enrichment.py`) | attaches to a visitor_id; reusable as the prospect's profile store |
| `beam_identity_graph` (`models/beam_identity.py`) | cross-tenant, consent-and-erasure-governed; writing bought Apollo data into it would be a serious compliance escalation |

### Q7 — IN-FLIGHT WORK (do not collide)

`git status --short` = 51 modified + 20 untracked. Dominant in-flight change is a TEAM SEATS / RBAC feature: new `apps/api/models/team_member.py`, `routers/team.py`, `schemas/team.py`, `services/team.py`, migration `a2d5f9c31e07_add_team_members.py`, `apps/web/src/app/dashboard/team/`, `app/team-invite/`, `lib/use-site-role.ts`, `tests/integration/test_team_{members,site_access}.py`. Router diffs are mechanical `verify_site_access(db, site_id, user)` → `verify_site_access(db, site_id, user, min_role="viewer")` (`routers/contacts.py:119,159,197`, `campaigns.py:73,174,201,925,1054`, `segments.py:27`). `billing.py` +23 = `PLAN_SEAT_LIMITS` + `get_seat_limit()` (`billing.py:32-42,74-80`). `plans.ts` / pricing one-liners: "Team seats" → "5 team seats". Collision risk LOW; PLAN must assume `min_role=` is the new signature. Also in flight: `visitors-identity/active/proxycurl-removal_22-08-26/`, `campaigns-outreach/active/icp-fit-semantic_18-08-26/`, `process/general-plans/active/e2e-full-sweep_02-09-26/` (reports `gaps-ai-campaigns`, `gaps-billing-quota`, `unit-lane_REPORT` usable as R5 input).

### Q8 — FEATURE FOLDER: recommend NEW folder `outbound-prospecting`

New multi-phase project (3+ phases); user frames it as a new product half; `campaigns-outreach` owns how we message people Beam already has, outbound owns how Beam acquires people it does not have (different blast radius: `identity_providers/`, `billing`). `campaigns-outreach/active/` already holds 4 in-flight task folders. Recommendation: `process/features/outbound-prospecting/{active,completed,backlog}/`, cross-referenced from `campaigns-outreach/_GUIDE.md`.

### Q9 — RELATED PLANS

| Plan | Relationship |
|---|---|
| `engage-learning-agent_17-08-26` (active, Phase 1 shipped `45b6da0`) | Overlaps hard on the guardrail. Phase 3b builds an "autonomous send" surface with an earned-confidence threshold and six safety rails — precisely the machinery outbound needs for autopilot. Do not build a second autonomy path. Owns `DraftStatus` enum changes. |
| `icp-fit-semantic_18-08-26` (active, PIVOT-B, PVL cycle 3) | Directly reusable: semantic ICP scoring via Gemini embeddings to rank Apollo results. Owns `visitors.icp_fit_v2`. |
| `marketing-claims-gap_16-08-26` (completed) | Phase 2 shipped deterministic `icp_fit` (`services/icp_fit.py`); Phase 1 shipped `Site.booking_url` (`site.py:117`). Lesson: flag-OFF-only evidence is vacuous. |
| `linkedin-extension_25-07-26` + `linkedin-extension-onboarding_26-07-26` (active) | Outbound channel that sidesteps CAN-SPAM email risk. |
| `roster-precision-wiring_07-08-26` (visitors-identity, planned) | `services/roster_ranking.py` (392 lines, pure, 44 tests, zero callers) ranks a batch of Hunter/Apollo employees; outbound would be its second consumer. |

## Library/API Findings

| API | Endpoint in use | Params | Notes |
|---|---|---|---|
| Apollo.io | `POST /v1/mixed_people/search` (`apollo.py:45`) | `q_organization_domains`, `per_page:1`, `page` | Auth `X-Api-Key`; richer filters unused; `timeout=10.0`, 3× retry via `@_http_retry`. |
| Hunter.io | `GET /v2/domain-search` (`hunter.py:42`) | `domain`, `api_key`, `limit:5`, `offset` | Returns `data.emails[]`. |
| Gemini | `services/gemini_client.py` | | `thinkingBudget: 0` on JSON calls. |
| SendGrid | `services/email_sender.py` | | No mock branch — `backlog/emailsender-no-mock-branch_NOTE_16-08-26.md`; `MOCK_EXTERNAL_APIS=true` still sends live mail (re-confirmed in `e2e-full-sweep/reports/gaps-ai-campaigns_02-09-26.md:296,307`). Hard blocker for outbound send testing. |

## Test Gap Analysis

### Part A — blast-radius files with zero / thin coverage

| File | Coverage today | Tier |
|---|---|---|
| `services/identity_providers/apollo.py` | ZERO direct test file | Fully-Automated (httpx mockable) |
| `services/identity_providers/hunter.py` | ZERO direct test file | Fully-Automated |
| `services/roster_ranking.py` | 44 unit tests, zero callers | already green |
| `services/usage_limits.py` `check_usage_allowed`/`increment_usage` | Zero unit-lane coverage (`e2e-full-sweep/reports/unit-lane_REPORT_02-09-26.md:358`) | Fully-Automated |
| `services/contact_importer.py` | `test_contact_importer.py`, `test_contact_import_merge.py`, `tests/integration/test_contact_import.py` — good | — |
| `services/campaign_sender.py` | `test_campaign_sender_tokens.py`, `test_campaign_double_send.py`, `test_campaign_mid_send_promotion_cutover.py` — good | — |
| `services/identity_classification.py` | `tests/unit/test_outbound_identity_gate.py` — covered | — |
| Apollo credit/cost metering | ZERO (`cost = 0.0` hardcoded) | Known-Gap (needs live provider) |
| Apollo live response shape | ZERO | Agent-Probe / needs-live-provider |

### Part B — behaviors with no asserting test

| Behavior | Asserting test exists? |
|---|---|
| An `apollo`-provenance identity is refused by the send loop | YES `tests/unit/test_outbound_identity_gate.py` — the regression wall SPEC must not knock down |
| `is_emailable_identity` called with all 3 args at every call site | NO — `unit-lane_REPORT_02-09-26.md:358` finds it called with 1 of 3 arguments at `hot_alert.py:88` and `outcome_digest.py:226`; neither in `_GUARDED_FILES`. Pre-existing defect. |
| Hourly email cap holds across the outbound path | Partial — `test_email_rate_limiter_release.py` covers release only |
| Prospect email checked against suppression before mint | analogous test for import; none for prospect |
| `-m unit` lane actually runs the guardrail files | NO — `-m unit` silently deselects 963 of 3030 tests including `test_prompt_safety.py`, `test_outbound_identity_gate.py`, `test_ssrf_guard.py` (`backlog/unit-marker-coverage-gap_NOTE_16-08-26.md`). |

### Part C — test infra state

- Unit lane: no DB/network required, but takes 380s instead of 35s when Postgres is unreachable.
- Integration lane needs PG :5433 + Redis :6379; Docker CLI off PATH; detect via `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'`. As of 02-09-26 Docker Desktop backend was crashing; lanes re-run on native Homebrew PG :5432.
- Integration conftest builds schema with `Base.metadata.create_all`, never alembic.
- The root env file's `DATABASE_URL` points at Supabase PRODUCTION and the web app's local env file points at prod Railway. Every lane must export local URLs explicitly.

## Infra Improvement Suggestions

1. `MOCK_EXTERNAL_APIS` on the send path (`services/email_sender.py`) — prerequisite for any outbound send test.
2. Mock branches for `apollo.py` / `hunter.py`.
3. Extend `_GUARDED_FILES` tripwire to `hot_alert.py` and `outcome_digest.py`.
4. Fix the `-m unit` marker blindness before any outbound guardrail gate is written.
5. Meter Apollo credits (`cost = 0.0` today).

## Open Questions (founder-only)

1. Autopilot vs approval: (a) keep human approval gate · (b) engage-learning-agent Phase 3b earned-autonomy threshold · (c) full autopilot for outbound only · (d) autopilot on LinkedIn, approval-gated on email
2. Tenancy without a pixel: (a) `Site` row with `tracking_enabled=False` · (b) new `Workspace` entity above `Site` · (c) outbound requires a pixel-installed site
3. Emailability of bought data: (a) separate `PROSPECT_LEVEL_PROVIDERS` tier with its own gate · (b) add to `PERSON_LEVEL_PROVIDERS` · (c) prospects LinkedIn-only
4. Pricing unit: (a) separate outbound credits meter · (b) unified "contacts/mo" pool · (c) BYOK-only flat platform fee
5. Does inbound stay: (a) additive · (b) de-emphasized · (c) sunset · (d) EU-off / US-only
6. Prospect data retention: (a) ephemeral · (b) per-tenant only, never into `beam_identity_graph` · (c) contributed to co-op graph
7. Scale of the ask: v1 probe or new product direction (one plan vs 4–6 phase program)

## Recommended Next Step

Phase program detected (≥3 independent work streams). Orchestrator must use agent-team for PLAN.

| Option (SPEC) | Shape | Cost | Fit |
|---|---|---|---|
| Sequential (RECOMMENDED) | One `vc-spec-agent` (fable) consumes all 4 legs + founder answers, writes one `*_SPEC_*.md` | 1 agent | Interdependent questions need one author |
| Parallel subagents | One spec-writer per theme | 4 agents | No inter-agent channel; inconsistent |
| Workflow | Pre-scheduled spec sections | 1 workflow | Section boundaries depend on founder answers |
| Agent team | TeamCreate + shared task list | 4+ agents | Over-engineered for one document; reserve for PLAN |

PHASE_COMPLETE: RESEARCH — findings summary written

**Status:** DONE_WITH_CONCERNS
**Concerns:** (1) pre-existing guardrail defect: `is_emailable_identity` called with 1 of 3 args at `hot_alert.py:88` and `outcome_digest.py:226`, not in `_GUARDED_FILES`; (2) `-m unit` deselects `test_outbound_identity_gate.py`; (3) `MOCK_EXTERNAL_APIS` not honored on the email send path; (4) vendor API shapes read from repo source only; (5) 51 modified + 20 untracked files from an in-flight team-seats/RBAC feature touch the same routers; nothing was modified by this session.
