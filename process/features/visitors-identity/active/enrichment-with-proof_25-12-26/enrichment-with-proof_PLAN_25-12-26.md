---
name: plan:enrichment-with-proof
description: "Enrichment that shows its evidence: per-field sources and conflicts, resilient waterfall, email verification, provider phone, company facts, reach-out reasons, measurement CLI"
date: 25-12-26
feature: visitors-identity
---

# Enrichment With Proof - Plan

**Date**: 25-12-26
**Complexity**: COMPLEX (one plan, seven small phases)
**Status**: 🧪 Phases 1 to 6 built, automated gates green, two independent reviews done and their findings fixed. Nothing checked against a live provider. Phase 7 left: step 59 evidence pack and step 60 operator checks.
**Branch**: `enrichment-proof`. The repository is public: no real addresses, account ids, keys or customer names in code, tests, fixtures or this folder.

## TL;DR

- Beam will show where each enriched value came from, when, and where sources disagree. It competes on being right, not on volume.
- Two new tables: `enrichment_field_values` (one row per visitor, field and source) and `email_verifications`. No new columns on existing tables.
- Phase 1 goes first, in two commits (1A waterfall and caches, 1B evidence). Phases 2, 3, 4 and 6 own separate files; run them in parallel only with a separate worktree and test database each. Phase 5 (API and dashboard) follows 2-4. Phase 7 is the final check.
- Everything new is behind a flag that defaults to off, except the waterfall fix, owner-scoped provider caches and recording evidence.
- Provider phones never reach exports, CRM, ads, digests or prompts in this plan.
- Provider fields are known only from excerpts of vendor pages. Realistically phone needs PDL Pro and company facts come from Apollo; the page must look right when neither arrives.

## Overview

Validated 25-12-26 against the code; the defects found were fixed in place and are listed in the Validate Contract.

Today `services/enricher.py` overwrites profile columns with whatever the latest provider said and keeps no source, date or disagreement. A missing People Data Labs (PDL) key ends enrichment before Apollo is tried. Email checking stops at syntax and mail-server lookup, and the sender does not use it.

### Goals

1. Every displayed value has a source and date, or says "source not recorded".
2. Disagreement is visible, never silently resolved.
3. One unavailable provider does not stop the others or permanently fail a visitor.
4. Known-invalid addresses are not emailed. "Unknown" is never called "verified".
5. The owner sees why to contact someone now, with evidence for each reason.
6. Accuracy is measurable against known answers, with no invented numbers.

### Scope: what is cut

| Cut | Why |
|---|---|
| Second email verifier | The adapter allows it; nobody needs it yet |
| Paid phone reveal; SMS or dialling | Extra credits, legal exposure |
| Phone to CRM, ads or CSV, and the owner opt-in for it | Needs a consent decision first |
| LinkedIn scraping, follower counts | No licensed source |
| Calling Apollo and PDL for the same person to create conflicts | Doubles spend |
| Value history over time | Latest value per source is enough; job changes already have a table |
| Clicking to pick a conflict winner | Manual entry already wins |
| "Verify now" button | A bounded sweep covers it |
| Fuzzy or AI conflict matching | Deterministic normalization is explainable |
| Published accuracy numbers | None exist until an operator runs Phase 6 live |
| Phone blind index | Nothing reads it |
| `twitter` as an evidence source | It supplies only bio, followers, topics and avatar, none of which are evidence fields |
| Reading old-shape cache entries | Owner-scoped keys mean old entries are never read again |

## Requirements

Every criterion names its proving gate. Gates are listed in Verification Evidence.

- **AC-1** Each enriched field stores value, source, fetched date (null when unknown) and confidence (null when the provider gave none). `proven by:` G1 `strategy:` Fully-Automated
- **AC-2** Disagreeing sources are both kept and returned with `conflict: true`; equivalent values are not conflicts. `proven by:` G1, G2 `strategy:` Fully-Automated
- **AC-3** Rows from before this work show `not_recorded`; a legacy value about to be replaced is kept as source `unrecorded`. `proven by:` G2, G12 `strategy:` Fully-Automated
- **AC-4** With PDL missing, rejected or timing out, Apollo then the domain step still run. `failed` is set only when at least one people provider conclusively found nobody, none was unavailable, and the domain gave nothing. `proven by:` G3 `strategy:` Fully-Automated
- **AC-5** Email status is one of valid, invalid, catch_all, unknown, unchecked, with a date. An outage or unrecognised answer gives unknown. `proven by:` G6 `strategy:` Fully-Automated
- **AC-6** With the flag on, only `invalid` for the current address blocks campaign sending. With it off, behaviour and summary shape are unchanged. `proven by:` G7 `strategy:` Fully-Automated
- **AC-7** Provider phones are encrypted at rest, need their own flag, spend no reveal credit, and never appear in CSV exports, CRM, ads, digests, prompts, demo responses, logs, captured request logs or plaintext cache. (The legal subject-access export does include them.) `proven by:` G5 `strategy:` Fully-Automated
- **AC-8** Company facts come from responses already paid for; the extra lookup needs its own flag and a daily cap that fails closed. `proven by:` G4 `strategy:` Fully-Automated
- **AC-9** The LinkedIn headline is filled from PDL or Apollo; the page shows no row for facts nobody supplies. `proven by:` G4, G12 `strategy:` Fully-Automated
- **AC-10** Reach-out reasons are deterministic, each carries evidence, and none is produced for people Beam may not contact. `proven by:` G8 `strategy:` Fully-Automated
- **AC-11** Reasons enter draft prompts only cleaned and fenced; drafts stay pending human approval. `proven by:` G9 `strategy:` Fully-Automated
- **AC-12** The CLI reports coverage, precision, wrong-person rate and conflict rate per field and provider with sample size and interval, and refuses a rate below the minimum sample. `proven by:` G10 `strategy:` Fully-Automated
- **AC-13** Erasure, subject export, test-visitor cleanup and site deletion cover both tables; an in-flight enrichment cannot recreate rows for an erased visitor. `proven by:` G11 `strategy:` Fully-Automated
- **AC-14** Strangers get 404 for the new data, with flags on. `proven by:` G11 `strategy:` Fully-Automated
- **AC-15** Migration applies, reverts and re-applies on real Postgres; both tables have row-level security. `proven by:` G13 `strategy:` Fully-Automated
- **AC-18** A second site owner never receives the first owner's cached PDL or Apollo record. `proven by:` G3, G2 `strategy:` Fully-Automated
- **AC-19** Evidence about a previous person is never shown, exported or ranked after a visitor's email changes. `proven by:` G2 `strategy:` Fully-Automated
- **AC-16** Live provider payloads match the mapped fields. `proven by:` G15 `strategy:` Hybrid. Open until an operator runs it. It blocks turning the related flags on, not writing the code.
- **AC-17** The visitor page is readable with conflicts, no data, and full data. `proven by:` G14 `strategy:` Agent-Probe

## Schema Decisions

### `enrichment_field_values`

One row holds the latest value one source gave for one field. Multiple sources are multiple rows.

| Column | Type | Notes |
|---|---|---|
| id, created_at, updated_at | from `Base` | |
| site_id | String(50), FK `sites.site_id` ON DELETE CASCADE | |
| visitor_id | String(100) | string-pair convention, no FK |
| field | String(40) | validated against `EVIDENCE_FIELDS` in code |
| source | String(30) | CHECK list below |
| subject_bidx | String(64) null | `email_hash` of the address this value was looked up for; null when there was no address |
| value | JSONB null | non-personal values only. Declare `JSONB(none_as_null=True)`: the default writes JSON `null`, which is not SQL NULL, so the CHECK below would reject every encrypted row |
| value_ciphertext | Text null | Fernet over a JSON string |
| confidence | Float null | only what the provider reported, scaled 0-1 |
| confidence_basis | String(40) null | e.g. `pdl_likelihood`, `people_providers_unavailable` |
| fetched_at | timestamptz null | null = not known; never substituted with now |
| source_url | String(500) null | web source only, via `strip_url`, and only when exactly one page was read. With several pages, null: we do not know which page supplied the value |

- Unique `(site_id, visitor_id, field, source)`. That index also serves reads by visitor.
- CHECK: exactly one of `value`, `value_ciphertext` is set.
- CHECK source in: `manual`, `pdl`, `apollo`, `tinyfish`, `email_domain`, `unrecorded`.
- Encrypted fields: `phone`, `linkedin_url`, `linkedin_headline`, `twitter_handle`, `facebook_url`, `github_url`, `personal_website`.
- Plain fields: `job_title`, `company_name`, `company_size`, `industry`, `seniority_level`, `company_headcount`, `company_revenue_range`, `company_funding_total_usd`, `company_funding_stage`, `company_last_funding_date`, `company_technologies`.
- Company facts live only here, not on `enrichment_profiles`. One home per value.
- With no key, `encrypt_pii` returns plaintext and `email_hash` raises. The evidence writer therefore checks for a working key first and, without one, records nothing and logs once.
- Upserts use Core statements, which skip ORM `onupdate`; set `updated_at` explicitly.
- Rows live as long as the profile row. The 180-day purge clears only `social_context`, so it needs no change. There is no account-deletion route today; the foreign key covers a future one.

### `email_verifications`

| Column | Notes |
|---|---|
| site_id, visitor_id | unique together; same types and FK as above |
| email_bidx String(64) | blind index of the checked address. A mismatch with the current address reads as `unchecked` |
| status String(20) | CHECK valid, invalid, catch_all, unknown |
| reason String(40) | e.g. `invalid_format`, `disposable_domain`, `no_mx_record`, `provider_invalid`, `provider_unavailable`, `basic_checks_only` |
| provider String(20) | `basic` or `hunter` |
| checked_at timestamptz | when the answer was true: Hunter's `verification.date` if given (it may be a month old), otherwise now. Shown to the owner |
| updated_at (from `Base`) | when we last asked. Drives rechecks, so an old Hunter date cannot cause a paid call every sweep |

`unchecked` is never stored; it means no matching row.

### Migration

One file, `apps/api/migrations/versions/<rev>_add_enrichment_evidence.py`. Chain from the single head at execute time (`alembic -c apps/api/alembic.ini heads`); another branch may add one first. Two `create_table` calls, both with `ENABLE ROW LEVEL SECURITY`. No backfill: missing evidence is itself the honest answer. Head on 25-12-26 is `b3d9e6a2f174`. Railway migrates at boot, but on Cloudflare migrating is a separate operator step that must happen before this code is deployed; add the revision to `infra/cloudflare/beam-api/README.md`. Downgrade drops both tables. Always pin `DATABASE_URL` to a local disposable database.

## Behaviour Rules

### Which value is displayed

Rank: `manual` > `pdl` > `apollo` > `tinyfish` > `email_domain` > `unrecorded`.

1. A source always writes its own evidence row.
2. It updates the profile column only if no better-ranked source has a row for that field.
3. If the column holds a value with no evidence, store that value as `unrecorded` with a null date before replacing it. It then shows as an earlier value, not a silent loss.
4. A null or empty provider answer never deletes an existing value or row.
5. A corroborated job change updates the profile column whatever the provider rank, except over a `manual` value. Ranking it would keep a stale PDL employer on screen and re-detect the same change forever. For the same reason, a later provider answer that repeats the employer the latest job change replaced does not move the column back.
6. `run_recheck` stops when the visitor's latest `JobChangeEvent` already names the same normalized company. Without this, a manual employer that differs from the provider produces a new event and draft every cycle.
7. `displayed` marks the source whose value equals the profile column (ties go to rank). It is computed from the column, so it cannot contradict the page.

### When the person behind a visitor changes

Manual identify, reject-then-resolve and `_save_identified` can all replace a visitor's email. Without a guard, the old person's `pdl` row would outrank the new person's `apollo` answer.

An identity is an address plus a name. Nothing guesses whether two identities are one human being: names and addresses cannot show that, and each such guess either showed somebody else's details or destroyed the right ones.

- The identity changes when the address changes, or when a write on the same address replaces one non-empty name with another. Only Unicode form, case and spacing are evened out (`identity_rule.py`). Learning a missing name or address is no change, and neither is any provider answer.
- While the identity stays the same, nothing is cleared, whatever providers answer.
- On a change, `person_change.settle_identity_change` moves everything about the previous identity into one encrypted `previous_identities` row: profile columns, evidence, identity details, email check, job changes, segment memberships and pending drafts. Live tables only describe today's identity, so no reader has to check. If that write fails, the identity does not change either.
- When an identity returns, its values are current again. What is live stays; a better source is shown first; a value that could not be made live stays in history.
- Members see "Earlier details" and can say "Same person, keep these". Viewers get null.
- The identity is checked again, under the lock, before anything a slow lookup found is saved. Cached provider answers are keyed by address and name.
- Erasing a visitor, a site or an address covers history, and the subject export includes it. Retention is that of the profile: kept until one of those deletes it.

### Concurrency and erasure

"Insert only while the visitor row exists" is not enough: an uncommitted insert is invisible to the erasure, which then leaves it behind.

- `record` first runs `SELECT ... FROM visitors ... FOR NO KEY UPDATE` (`with_for_update(key_share=True)`), with autoflush off, before it reads ranks. This serializes two enrichments of one visitor. No row means erased: return "gone", write no evidence, and create no profile.
- Erasure and test cleanup lock the same visitor rows `FOR UPDATE` before their first delete. In erasure this comes after `enqueue_erasure`, which commits and would release the lock.
- `enrich_tier1` commits straight after the first profile write, so no lock is held during the Twitter, GitHub and TinyFish calls.
- Inside the savepoint use Core statements only and set profile attributes afterwards. A savepoint rollback expires ORM rows changed inside it, and reading them later raises.

### Conflict comparison

Two sources conflict when normalized values differ. Company: reuse `job_change_detector._normalize_company`. URLs: lowercase host, drop `www.`, query and trailing slash. Titles and industry: casefold and collapse whitespace. Size: an integer inside a range agrees with the range. Technology lists and funding dates never conflict. When unsure, show both; do not guess that they match.

### Waterfall outcomes

| Outcome | When | Next |
|---|---|---|
| hit | provider returned a person | stop |
| miss | conclusive no match (404 or empty) | next provider |
| not configured | no key or disabled | next provider; not counted as an answer |
| unavailable | configured, but any other status (including 402 out of credits), a transport error, a timeout, an unmapped 200, or the outage cap is spent | next provider |

- At least one miss, none unavailable, and no domain: `failed`, as today. A PDL-only installation therefore still reaches `failed`.
- No people provider configured: domain only, otherwise leave the status alone.
- Nothing found and any provider unavailable: leave `enrichment_status` as it was (`pending`).
- Domain-only result while a provider was unavailable: save it, set `partial`, and set `confidence_basis="people_providers_unavailable"` on the domain rows. `jobs/backfill_enrichment.py` also selects these, but only when no `pdl` or `apollo` row exists for the visitor and the marker is over 24 hours old; otherwise a repaired visitor would be selected forever. A later conclusive miss rewrites the domain rows without the marker. The resolution sweep never revisits identified visitors, so this operator-run job is the retry path.
- `_enrich_pdl` and `_enrich_apollo` keep returning a dict or None, because `routers/demo.py` and the job-change detector call them. A new keyword `strict=False` on `_enrich_apollo` raises `ProviderUnavailable` when true; only `enrich_tier1` passes it.
- **Outage spending cap.** When PDL was unavailable or not configured, each real Apollo request first claims `apollo_outage_daily_cap` (counted in `api_usage_logs`, all sites together). The claim comes after the cache check, so cache hits are free. Cap spent or not countable: treat Apollo as unavailable. An ordinary PDL miss is not capped, as today.
- Log the exception class only. PDL's request URL contains the address.

### Provider cache scope

Keys become `enrich:pdl:{scope}:{sha256(email)}` and `enrich:apollo:{scope}:{sha256(email)}`. This change has no flag.

- `scope` is the site owner's user id, looked up from `Site.user_id` and remembered per `Enricher`. If the lookup finds nothing, use `site:{site_id}`. The public demo uses `demo` and the measurement CLI uses `measure`.
- Reason: a PDL agreement excerpt says cached data may not be provided to more than one end user. Today one cached record serves every customer.
- Old keys are never read and expire within 7 days. The one-time cost is paying again for people looked up in the previous week.
- The 7-day life stays. Payloads add `_fetched_at` and `_likelihood`. Entries cached while a flag was off lack the newer fields; accept that until they expire.
- Phones appear in the returned dict and the cache only as ciphertext under `_phones_enc`, and only when the phone flag is on. The same dict reaches the public demo and the job-change check, so it must never hold a readable number.
- The company-facts cache is also PDL data and uses the same scope.

### Email verification order

1. Obviously broken (no `@`, empty side, or whitespace): `invalid`. A failure of the stricter existing pattern is `unknown`, because that pattern rejects international addresses.
   A disposable domain is `unknown` with reason `disposable_domain`, never `invalid`. The mailbox can receive mail, and the existing list contains real providers such as `sify.com`.
2. Mail-server lookup, three-way. Found: an MX record, or an A or AAAA record when there is no MX (mail falls back to the host). Conclusively none: NXDOMAIN, no MX, A or AAAA, or a null MX (`.`), giving `invalid`. Anything else is `unknown`. Each sweep first looks up a known good domain; if that fails, every DNS answer in the sweep is `unknown`, so a broken resolver cannot mark the whole list invalid. This is a new function. The existing `_check_mx` treats a DNS outage as "no mail server" and caches it for 7 days; its callers and behaviour are not changed here.
3. If the provider flag is off or the cap is spent: `unknown`, reason `basic_checks_only`. Never `valid`.
4. Hunter, using `status` (not the deprecated `result`):

| Hunter answer | Beam status |
|---|---|
| `valid` | `valid` |
| `invalid` | `invalid` |
| `accept_all` | `catch_all` |
| `webmail` (not SMTP-checked) | `unknown`, reason `webmail_unconfirmed` |
| `disposable` | `unknown`, reason `disposable_domain`: a warning, not proof the address is bad |
| `unknown`, anything unrecognised, any error | `unknown` |
| HTTP 202 (still running) | `unknown`, reason `provider_pending`; asked again on the normal schedule |

Every request sent counts against the cap, including 202, because whether it is billed is unknown.

**Limits on a wrong `invalid`:**

- An `unknown` never overwrites a `valid` or `invalid` for the same address, but it does move `updated_at`, so an outage is not retried every sweep.
- `valid` and `catch_all` are rechecked after 90 days, `invalid` and `unknown` after 7.
- An `invalid` whose `checked_at` is over 90 days old no longer blocks. A long outage cannot block someone forever.
- An address with a `server_verified` `visitor_emails` row is never blocked: the server has already seen it work.

The sweep runs on the scheduler, not inside sending. It skips suppressed, `do_not_email`, `do_not_resolve`, unconfirmed-capture and agent-origin people. It must **include** uploaded contacts. Do not use `human_only_visitor_filter` here, because it hides uploaded contacts, who are the cold-outbound audience.

### Phone rules

- PDL `mobile_phone` first, then `phone_numbers`. Accept only strings; PDL's self-serve plans may return booleans.
- Never set Apollo's `reveal_phone_number`. Never store an organization's switchboard number as a person's phone.
- Never write to `identified_visitors.phone`. That column feeds CSV, CRM, ads hashing and digests; keeping provider phones out of it isolates them by construction.
- Same viewers as the email address, including team viewers. No click-to-call link.
- `REQUEST_LOG_ENABLED` is on in production and can store sampled response bodies. Add `phone` to the redacted key names in `log_redaction.py`.

### Reach-out reasons

Pure function in `services/reach_out_reasons.py`; no model call, no input/output. Fixed order:

| Code | Condition |
|---|---|
| `job_change` | `JobChangeEvent` inside the existing 30-day window |
| `commercial_pages` | a pricing or other commercial page viewed, last seen within 14 days |
| `ai_referral` | `ai_source` set, last seen within 14 days |
| `repeat_visits` | sessions at or above the existing threshold of 3, last seen within 14 days |
| `company_fact` | funding or headcount fact; supporting only, never the sole reason |

Reuse constants and page checks from `signal_angle.py` and `agent_intent_signals.py`. Empty list for `do_not_email`, `do_not_resolve` or suppressed people, and for anyone `is_emailable_identity` or the candidate gate refuses (abuse-flagged, agent-origin, company-level, unconfirmed). `pages_visited` has no per-page time, so say "viewed pricing; last visit on ...", never "viewed pricing on ...". Page evidence uses `strip_url`. No score.

## Provider Field Evidence

"SDK" means PDL's TypeScript SDK 14.8.0 type declarations. "Excerpt" means a search excerpt of the vendor's own page, not the full page. Neither proves that Beam's plan returns the field.

| Beam field | Provider field | Status |
|---|---|---|
| headline | PDL `headline` | SDK; documented (excerpt): premium resume bundle |
| headline | Apollo `person.headline` | unverified, not found in documentation |
| seniority | Apollo `person.seniority` | already mapped; not found in documentation |
| phone | PDL `mobile_phone`, `phone_numbers` | SDK; documented (excerpt): base bundle, but may be a true/false flag on self-serve plans; Pro needed |
| phone | Apollo `phone_numbers` | documented (excerpt), only with a phone reveal (extra credits, asynchronous). Beam never asks for it, so expect none |
| headcount | PDL `job_company_employee_count` | SDK |
| headcount | Apollo `organization.estimated_num_employees` | documented (excerpt); already mapped |
| revenue range | PDL `job_company_inferred_revenue` | documented (excerpt): USD range text; premium, off by default |
| revenue | Apollo `organization.annual_revenue` | documented (excerpt) as an estimate; key name unverified |
| total funding | PDL `job_company_total_funding_raised` | documented (excerpt): whole number; premium, off by default |
| total funding | Apollo `organization.total_funding` | documented (excerpt) in USD; key name unverified |
| funding stage | Apollo `latest_funding_stage` | unverified |
| technologies | Apollo `organization.technology_names` | documented (excerpt) |
| company lookup | PDL `employee_count`, `inferred_revenue`, `total_funding_raised`, `latest_funding_stage`, `last_funding_date`, `technologies_used[].name` | SDK |
| PDL confidence | top-level `likelihood` | SDK, a number; scale not confirmed, so confidence stays null |
| email check | Hunter `/v2/email-verifier`: `status`, `verification.date`, HTTP 202 | documented (excerpt); one verification credit per call |

An Apollo revenue figure is an estimate: store its text form and label it "estimated". Do not turn it into a PDL-style range.

**Docs gate (before Phases 2 and 3 map a field):** record field name, type, source and the status above in the mapper docstring. Try the full vendor pages once. If they cannot be opened, map defensively and keep the flag off. This is a precondition for turning a flag on, not for writing the code. Mappers copy the existing `apollo_enrich_unmapped_response` pattern: log sorted key names, never values.

## Flags and Settings

All added in Phase 1 to `apps/api/config.py`, `infra/cloudflare/beam-api/config/flags.json` and `env-names.json`. The Cloudflare baseline stays at exactly 11 flags.

| Setting | Default | flags.json |
|---|---|---|
| `enrichment_extended_fields_enabled` (headline, company facts) | False | off: provider fields and licence unconfirmed |
| `company_facts_lookup_enabled` | False | off: extra provider spend |
| `provider_phone_enabled` | False | off: licence and privacy review |
| `email_verification_enabled` (free checks, send gate) | False | off: makes campaigns skip addresses, so an operator turns it on |
| `email_verify_provider_enabled` (Hunter) | False | off: provider spend, fields unconfirmed |
| `reach_out_reasons_enabled` | False | all |
| `company_facts_lookup_daily_cap` | 20 | variable |
| `email_verify_daily_cap` | 0 | variable |
| `apollo_outage_daily_cap` | 25 | variable |

Batch size (50) and recheck periods are module constants, not settings.

The Hunter cap starts at 0, so turning the flag on spends nothing until the operator picks a number. Beam's free plan was recorded as 50 credits a month, possibly shared with the domain search that identity resolution uses; 25 a day would empty it in two days.

## Data Flow

1. A visitor is identified. `enrich_tier1` tries PDL, Apollo, then the email domain.
2. `provider_mapping.py` turns a response into normalized fields plus metadata.
3. `enrichment_evidence.record(...)` locks the visitor row, writes evidence in a savepoint, and returns which fields may update the profile. If evidence writing fails, enrichment continues with today's behaviour and logs an error type.
4. If the visitor row is gone, nothing is written and no profile is created.
5. Separately, the verification sweep writes `email_verifications`; the campaign sender only reads it.
6. The visitor detail route assembles evidence, verification, facts and reasons. The drafter reads the same reasons through prompt safety.

## Touchpoints

| Phase | Files owned (no other parallel phase edits them) |
|---|---|
| 1 | `config.py`; `flags.json`; `env-names.json`; the migration; `models/enrichment_evidence.py`; `models/email_verification.py`; `models/__init__.py`; `services/enrichment_evidence.py`; `services/enricher.py`; `services/tinyfish_reader.py`; `services/job_change_detector.py`; `jobs/backfill_enrichment.py`; `services/proxy_ptr_sweep.py`; `routers/demo.py` (cache scope only); `infra/cloudflare/beam-api/README.md`; `routers/visitors.py` and `routers/sites.py` (erasure, export, cleanup, delete, manual identify) |
| 2 | `services/enricher.py` (after Phase 1); `services/provider_mapping.py`; `services/company_facts.py`; `services/identity_providers/pdl.py`; `services/api_pricing.py`; `services/log_redaction.py` |
| 3 | `services/email_verifier.py`; `services/email_verify_providers.py`; `services/campaign_sender.py`; `jobs/scheduler.py`; `tests/unit/test_scheduler_job_config.py` |
| 4 | `services/reach_out_reasons.py`; `services/auto_drafter.py`; `services/ai_reply.py` |
| 5 | `routers/visitors.py` (after Phase 1); `schemas/visitors.py`; `apps/web/src/lib/api-types.ts`; `apps/web/src/lib/enrichment-evidence.ts`; `apps/web/src/components/enrichment-evidence.tsx`; `apps/web/src/app/dashboard/visitors/[visitorId]/page.tsx`; `apps/web/src/app/dashboard/campaigns/page.tsx` (one summary line) |
| 6 | `scripts/measure_enrichment.py`; `services/enrichment_scoring.py`; `tests/fixtures/enrichment_truth.csv`; `docs/measure-enrichment.md` |

Python paths are under `apps/api/` unless they start with `scripts`, `tests` or `docs`. Each phase also owns its own new test files. Later phases must not edit `config.py`, `flags.json` or `env-names.json`; Phase 1 adds every setting. Phase 3 uses the existing `hunter` price entry, so it does not touch `api_pricing.py`.

## Public Contracts

Only `GET /api/v1/visitors/{site_id}/{visitor_id}` changes, and only by adding fields to `VisitorDetailOut`. Never add them to `VisitorOut`; that mistake caused an earlier outage of the list route. No new route.

```
enrichment_evidence: {
  "<field>": {
    status: "recorded" | "not_recorded",
    conflict: bool,
    sources: [{ value, source, fetched_at|null, confidence|null,
                confidence_basis|null, source_url|null, displayed: bool }]
  }
}
company_facts: { headcount, revenue_range, funding_total_usd,
                 funding_stage, last_funding_date, technologies } | null
email_verification: { status, reason|null, provider|null, checked_at|null } | null
reach_out_reasons: [{ code, label, evidence: [{ kind, value, source, observed_at|null }] }] | null
```

- `not_recorded` is returned for a populated profile field with no evidence. Empty fields are omitted.
- The web app may deploy first. Every new TypeScript field is optional, and missing or null means "feature off".
- Null means the feature is off. With verification on and no matching row, status is `unchecked`.
- Phone and extended fields are omitted when their flags are off, even if rows exist.
- The existing `phone` field keeps its meaning and is not filled from providers.
- Campaign send summary gains `skipped_invalid_email` only when the verification flag is on. In TypeScript it is optional.
- Unchanged: exports, CRM payloads, ads payloads, the paid enrichment route, demo responses.

## Blast Radius

- Packages: `apps/api`, `apps/web`, `infra/cloudflare/beam-api/config`, `scripts`, `tests`, `docs`.
- Risk classes: personal data, schema migration, provider spend, email sending. The high-risk evidence pack applies.
- Not touched: pixel, identity resolution, shared identity graph, billing plans, sign-in.
- Access: no new route. The detail route allows team viewers and the subject export requires a member, both as today.

## Phases

| Phase | Outcome | Depends on | Status |
|---|---|---|---|
| 1 Foundation | Evidence stored, waterfall resilient, erasure complete | none | 🧪 TESTING |
| 2 Provider fields | Headline, facts, phone | 1 | 🧪 TESTING |
| 3 Email verification | Statuses and send gate | 1 | 🧪 TESTING |
| 4 Reach-out reasons | Reasons and drafting | 1 | 🧪 TESTING |
| 5 API and dashboard | Visible to the owner | 2, 3, 4 | 🧪 TESTING |
| 6 Measurement CLI | Honest scoring | 1 | 🧪 TESTING |
| 7 Full verification | All flags on and off together | 5, 6 | ⏳ PLANNED |

Phases 2, 3, 4 and 6 have disjoint files. Phases 1 and 5 share `routers/visitors.py`, and 1 and 2 share `enricher.py`, so they are ordered. Recommended order: 1A, 1B, 2, then 3, 4 and 6, then 5, then 7. Run 3, 4 and 6 at the same time only with a separate worktree, Postgres and Redis each, because the integration suite rebuilds shared tables. A phase is done only when its gates pass with its flag on and off.

## Phase Completion Rules

- `🔨 CODE DONE`: code written, gates not yet green.
- `🧪 TESTING`: automated gates green with the phase's flags on and off; live or visual checks outstanding.
- `✅ VERIFIED`: automated gates green, data checked in Postgres, and the user has confirmed the result. A clean build or a 200 response alone is never enough.
- A phase with a failing or skipped gate does not advance its dependents.

## Implementation Checklist

### Phase 1 - Foundation

Commit 1A is steps 1, 2, 6, 7, 8, 10 and 11: no schema change, so it can ship first. Commit 1B is steps 3, 4, 5, 9 and 12 to 19; the domain marker and evidence calls belong here.

1. Set up Python 3.11 with `requirements.txt`, web dependencies, and disposable local Postgres and Redis. None of the packages are installed in this worktree. Record baseline unit, integration and web results before editing.
2. Add the flags and settings above to `config.py`, `flags.json` and `env-names.json`. Run `tests/unit/test_cloudflare_env_contract.py` and the Cloudflare config tests.
3. Add both models and register them in `models/__init__.py`.
4. Write the migration, chained from the single head at execute time, with row-level security.
5. Create `services/enrichment_evidence.py`: `EVIDENCE_FIELDS`, `ENCRYPTED_FIELDS`, `SOURCE_RANK`, `normalize_for_compare`, `record`, `load_evidence`, `has_conflict`. Follow "When the person behind a visitor changes" and "Concurrency and erasure". Upsert with the unique key in a fixed field order.
6. In `enricher.py`, replace the early returns for missing or rejected PDL with the outcome table. Catch a transient PDL or Apollo failure (`httpx.HTTPError`) and continue. Add `strict` and the outage cap claim to `_enrich_apollo`.
7. Add a mock branch to `_enrich_pdl` under `mock_external_apis`, only when a PDL key is set, matching the Apollo mock. Derive the company from the address domain; one fixed company for everyone would fake job changes and accounts.
8. Scope the PDL and Apollo cache keys to the site owner and store `_fetched_at`. Test through real Redis that a second owner causes a second provider call and never sees the first owner's record, and that two sites of one owner share it.
9. Route `_upsert_profile` through `record`, applying the display rules. Keep `email_domain` from replacing a provider value. Commit straight after this write.
10. Replace `.lstrip("www.")` in `_domain_enrichment` with `removeprefix("www.")`. The current code strips leading `w` letters from real domains.
11. Remove the email-prefix log fields on every line touched in `enricher.py`.
12. Record evidence in `enrich_from_web` after `_apply` (`_apply` has no database or visitor; use the stored fetch date), `record_job_change` (pass in the provider that answered, and apply display rules 5 and 6), and manual identify in `routers/visitors.py` (`manual`). Deep research, OSINT, content and GitHub readers write only `social_context`, so they need no change.
13. Extend `backfill_enrichment.py` to also select domain-only rows marked `people_providers_unavailable`. Keep dry run as default. The join must not return a visitor once per evidence row.
14. Add both tables to the visitor erasure list and test-visitor cleanup in `routers/visitors.py`, the site-delete list in `routers/sites.py`, and `_delete_proxy_visitors` in `proxy_ptr_sweep.py` (which also misses `enrichment_profiles` and `visitor_emails` today; add those too). Lock the visitor row first. Run each delete in the erasure loop in its own savepoint: today one missing table aborts the transaction, so the rest silently fail while the response says "deleted". That would happen on Cloudflare if this code ran before the migration.
15. Add both tables to the subject export, through `load_evidence`, with values decrypted and blind indexes left out.
16. On erasure, collect emails before deletion and clear their `enrich:pdl` and `enrich:apollo` Redis keys for this owner, plus the old unscoped keys. A Redis failure must not fail the erasure.
17. Write `tests/unit/test_enrichment_evidence.py`, `tests/unit/test_enrichment_waterfall_resilience.py` and `tests/integration/test_enrichment_evidence_flow.py`. Update `test_known_routing.py` or `test_enrichment_fallback.py` only where they assert the old early return. Unit tests use a fake database, where evidence writing fails and is swallowed, so they prove nothing about evidence; every evidence claim needs the integration test.
18. Add the six flags to the flag list in `tests/integration/test_tenant_isolation_sweep.py`. Extend the erasure, export, site-delete, proxy-sweep and cleanup tests with both tables, and assert the rows exist before each delete.
19. Run G1, G2, G3, G11 and G13.

### Phase 2 - Provider fields

20. Complete the docs gate for Apollo and PDL.
21. Create `services/provider_mapping.py` with pure mappers for PDL person, PDL company and Apollo person. Guard every type: a boolean where a string or list is expected is dropped. Move no existing mapping unless needed.
22. Call the mappers from `_enrich_pdl` and `_enrich_apollo` when the extended flag is on. Truncate the headline to its 500-character column.
23. Add phone extraction behind `provider_phone_enabled`; validate as digits with an optional leading plus and 7-15 digits; store as evidence only; cache as ciphertext. Add `phone` to `log_redaction.py`. Do not decode `_phones_enc` when the flag is off.
24. Assert in code review and test that no request contains `reveal_phone_number`.
25. Create `services/company_facts.py`, called from `enrich_tier1` after the first commit: when the lookup flag is on, a company domain is known and all facts are missing, claim the daily cap (Redis increment, fail closed) and call a new sibling of `enrich_company_by_domain` in `pdl.py`. Leave the existing function's return shape alone, because the paid route uses it. Cache by owner and domain for 30 days, misses included. Skip free-mail domains. Log the call with `log_api_call`.
26. Write `tests/unit/test_provider_mapping.py`, `tests/unit/test_company_facts.py` and `tests/integration/test_provider_phone_isolation.py`. The last first proves the phone **is** stored and readable through `load_evidence` (otherwise every "not found" check passes on an empty database). It then checks CSV, CRM mapping, ads contacts, digest, draft prompt, demo response, request-log redaction, logs, Redis and the raw table.
27. Run G4 and G5.

### Phase 3 - Email verification

28. Complete the docs gate for Hunter.
29. Create `services/email_verify_providers.py`: a small `verify(email) -> status, reason` interface and one Hunter implementation with timeout, retry on transient errors, mock branch and no URL logging, because the key is a query parameter. Never log `str(exc)` for the same reason.
30. Create `services/email_verifier.py`: three-way mail lookup, the order above, cap claim, stored result, `get_statuses(db, site_id, pairs)` for bulk reads, and the bounded sweep.
31. Register the sweep in `jobs/scheduler.py` only when the flag is on, with a second check at run time and an advisory lock, matching neighbouring jobs. `test_scheduler_job_config.py` pins 33 jobs, 27 of them interval jobs; raise both by one.
32. In `campaign_sender.py`, load statuses once per batch. In the loop, compare the stored blind index with the address about to be used, and skip a current `invalid` after the already-sent check and before the hourly slot is reserved. Read inside a savepoint: without it a failed read aborts the transaction and every later recipient fails too. If the read fails, log and send as today.
33. `routers/campaigns.py` needs no change: it has no email audience preview, and both send routes return the sender's summary. Cold outbound uses the same loop, so this gate covers it. The LinkedIn and `[TEST]` paths stay ungated.
34. Write `tests/unit/test_email_verifier.py`, `tests/integration/test_email_verification_send_gate.py`. Include changed address, DNS outage, a broken resolver, A-only and AAAA-only domains, null MX, provider 202/401/429/500/timeout, webmail, disposable, unknown value, catch-all, an old Hunter date (no repeat call next sweep), an expired `invalid`, a server-verified address, a failed status read followed by a successful send, an uploaded contact (cold send, both blocked and allowed), and flag off.
35. Run G6 and G7.

### Phase 4 - Reach-out reasons

36. Create `services/reach_out_reasons.py`: pure `build_reasons(...)` plus an async `load_reasons(db, visitor)` that reads the visitor, identity, latest job change, suppression state and facts.
37. Add an optional `untrusted_facts` parameter to `ai_reply.generate_draft`. Clean each value with `clean_text`, serialize, fence with `wrap_untrusted`, and label it as data. Do not reuse the "context from user" line.
38. In `auto_drafter.py`, pass reasons when the flag is on. A loading failure drafts without them. The rule that a recent post or trigger is required does not change.
39. Write `tests/unit/test_reach_out_reasons.py` and `tests/unit/test_reach_out_drafting.py`, with a hostile page title and company name, and an assertion that phone never appears.
40. Run G8 and G9.

### Phase 5 - API and dashboard

41. Add the response models to `VisitorDetailOut` and fill them in `get_visitor_detail`. A failed evidence read returns null and logs; it must not break the page.
42. Add matching optional types in `api-types.ts`, and one "invalid address skipped" line to the campaign summary on the campaigns page.
43. Create `enrichment-evidence.ts` with fixed copy: "Source not recorded", "Sources disagree", "Not checked", "Could not confirm" for unknown, "Domain accepts all addresses" for catch-all. Only `valid` may use the word verified.
44. Create `enrichment-evidence.tsx`: value, source and date per field; both values when they conflict; company facts; email status; reasons with evidence. Render as text. Allow only http and https links.
45. Use it on the visitor page. Remove any row for facts nobody supplies. Add no `tel:` link.
46. Write `tests/integration/test_visitor_detail_evidence.py`, `enrichment-evidence.test.ts`, and `enrichment-evidence-render.test.ts` using `renderToStaticMarkup`. Include a payload from an older API with none of the new fields.
47. Run G12, then G14.

### Phase 6 - Measurement CLI

48. Create `services/enrichment_scoring.py`: pure scoring with the shared normalizer and a 95% Wilson interval.
49. Create `scripts/measure_enrichment.py`. Input CSV: `email`, `full_name`, then any known fields. Modes: `--results FILE` (default, offline), `--mock`, and `--live --max-spend-usd N --provider NAME`.
50. Define metrics in the output header. Coverage: answered / rows with a known answer. Precision: correct / answered. Wrong-person rate: answered rows whose returned name contradicts the known name / rows with both names. Conflict rate: rows where providers disagree / rows with two or more answers.
51. Below `--min-sample` (default 30, by that metric's denominator) print "not enough data (n=N)" and no rate, in text and JSON alike.
52. Live mode requires the cap, an official price for the provider in `api_pricing.py`, and typed confirmation. It refuses if the price is unknown or zero, stops before the call that would exceed the cap, bypasses the database, uses the `measure` cache scope, and does not run in tests. Apollo's price is recorded as 0 today, so live Apollo runs are refused until a real price is entered.
53. Output aggregates only: no addresses or names. Refuse to read a truth file tracked by git, except the fixture. The fixture uses reserved example domains and is labelled synthetic.
54. Write `tests/unit/test_enrichment_scoring.py` and `tests/unit/test_measure_enrichment_cli.py`. Document use in `docs/measure-enrichment.md`.
55. Run G10.

### Phase 7 - Full verification

56. Run the full unit and integration suites with new flags off, then the new tests with all on together.
57. Run web tests, type check, lint and build; Cloudflare package tests; G13 again.
58. Compare with the step 1 baseline and report every difference.
59. Search the diff for real addresses, keys and account ids. Write the high-risk evidence pack in this folder's `harness/`.
60. Hand G15 to the operator. Do not mark the plan verified until the user confirms the page.

## Verification Evidence

Run from the worktree root with a local database only.

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| G1 `python -m pytest tests/unit/test_enrichment_evidence.py -q`: ranks, normalization, ranges, no key, null confidence, displayed source follows the column | Fully-Automated | AC-1, AC-2 |
| G2 `PYTHONPATH=. python -m pytest tests/integration/test_enrichment_evidence_flow.py -q`: asserts stored rows, encrypted ones included, on real Postgres; encryption key set, and any evidence-write-failed log fails the test; two sources; legacy value kept; email changed to another person; two concurrent sessions; job change over a stale PDL row; owner-scoped cache; evidence failure does not lose enrichment | Fully-Automated | AC-1, AC-2, AC-3, AC-18, AC-19 |
| G3 `python -m pytest tests/unit/test_enrichment_waterfall_resilience.py tests/unit/test_enrichment_fallback.py tests/unit/test_known_routing.py -q`: no key, 401, 402, timeout, miss, PDL-only miss still `failed`, all unavailable, outage cap spent, Redis down, cache hit costs no cap, domain-only retry selected once, `wix.com`, cache scope | Fully-Automated | AC-4, AC-18 |
| G4 `python -m pytest tests/unit/test_provider_mapping.py tests/unit/test_company_facts.py -q`: booleans, missing keys, cap spent, Redis down, flag on and off | Fully-Automated | AC-8, AC-9 |
| G5 `PYTHONPATH=. python -m pytest tests/integration/test_provider_phone_isolation.py -q`: every outlet, ciphertext at rest, no reveal parameter | Fully-Automated | AC-7 |
| G6 `python -m pytest tests/unit/test_email_verifier.py -q` | Fully-Automated | AC-5 |
| G7 `PYTHONPATH=. python -m pytest tests/integration/test_email_verification_send_gate.py tests/integration/test_campaign_double_send.py tests/unit/test_scheduler_job_config.py -q`: each status, campaign and cold sends, flag on and off | Fully-Automated | AC-6 |
| G8 `python -m pytest tests/unit/test_reach_out_reasons.py -q` | Fully-Automated | AC-10 |
| G9 `python -m pytest tests/unit/test_reach_out_drafting.py -q`: hostile text stays fenced, draft stays pending | Fully-Automated | AC-11 |
| G10 `python -m pytest tests/unit/test_enrichment_scoring.py tests/unit/test_measure_enrichment_cli.py -q`: hand-computed interval, n=29 refused, n=30 printed, cap stop | Fully-Automated | AC-12 |
| G11 `PYTHONPATH=. python -m pytest tests/integration/test_tenant_isolation_sweep.py tests/integration/test_gdpr_erasure_gaps.py tests/integration/test_dsar_export.py tests/integration/test_site_delete.py tests/integration/test_cleanup_test_visitors.py -q`: flags on; two real sessions with the enrichment uncommitted when erasure starts, in both orders; erasure still completes when one table is missing; the proxy sweep (new case in `test_cleanup_test_visitors.py`) removes both tables | Fully-Automated | AC-13, AC-14 |
| G12 `PYTHONPATH=. python -m pytest tests/integration/test_visitor_detail_evidence.py -q` and, in `apps/web`, `npm test`, `npx tsc --noEmit`, `npm run lint`, `npm run build` | Fully-Automated | AC-3, AC-9 |
| G13 `PYTHONPATH=. python -m pytest tests/integration/test_migration_chain.py tests/integration/test_public_tables_have_rls.py -q`: up, down, up; single head | Fully-Automated | AC-15 |
| G14 Browser check of the visitor page in mock mode: conflict, legacy, full and empty states, desktop and phone width; screenshots kept outside the repo | Agent-Probe | AC-17 |
| G15 Operator checks one consented record per provider, comparing key names and types only; Hunter test key where supported | Hybrid | AC-16 |

Playwright coverage of the signed-in page is limited by the known sign-in harness gap. G12 render tests and G14 cover this work; the gap already has backlog notes. If G15 is not run before archival, write `process/features/visitors-identity/backlog/enrichment-provider-field-verification_NOTE_<date>.md` and keep the related flags off.

Validators:

- `node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs process/features/visitors-identity/active/enrichment-with-proof_25-12-26/enrichment-with-proof_PLAN_25-12-26.md`
- `node .claude/skills/vc-audit-vc/scripts/validate-agent-parity.mjs --strict` only if agent files change; none should.

## Test Infra Improvement Notes

- The integration suite builds tables from models, not migrations, so a missing migration column is invisible there. G13 is mandatory.
- Web tests run without a browser environment and only match `*.test.ts`. Render tests must use `createElement`, not JSX.

## Failure Modes

| Failure | Result |
|---|---|
| Evidence table missing or write fails | Savepoint rolls back; enrichment continues; error type logged |
| PDL and Apollo both down | Status stays retryable; domain facts may show with their source |
| Redis down or restarted | Caps still hold: they are counted in the database |
| Claims cannot be counted | Caps fail closed; no capped paid lookup or verification; sending continues |
| DNS or Hunter down | `unknown`; sending continues |
| Email address changed after a check | Old result ignored; shows unchecked |
| Boolean where a phone is expected | Dropped; key names logged |
| Encryption key missing | No evidence stored; enrichment itself continues |
| Erasure during enrichment | Whoever locks the visitor row first finishes; the erasure then removes the rows, or the enrichment writes nothing |
| Two workers enrich together | The visitor row lock makes them take turns; one row per source |
| Code deployed before the migration | Enrichment and erasure still work; evidence is skipped. Site deletion returns 500 and rolls back until migrated |

## Risks

| Risk | Mitigation |
|---|---|
| Provider terms may not allow showing this data to customers | Operator question below; provider-dependent flags stay off on Cloudflare |
| A wrong `invalid` blocks a real person | Conclusive results only; resolver check; recheck after 7 days; expires after 90; reason and date shown; flag rollback |
| Evidence implies more certainty than exists | Null confidence stays blank; no invented scores |
| Apollo spend rises during PDL outages | Daily cap that fails closed; cache hits free; 24-hour wait before the retry job picks someone again |
| One-time repeat spend after cache keys change | At most one repeat lookup per person re-enriched within 7 days of deploy |
| Upsert changes existing enrichment results | Baseline tests first; legacy value kept |
| Concurrent migration on another branch | Resolve head at execute time; G13 requires one head |

## Security

- **Spoofing and access:** the existing site-access check guards the only route; G11 tests strangers.
- **Tampering:** web and provider values are untrusted; rendered as text, fenced in prompts, links limited to http and https.
- **Repudiation:** source and date are stored per value.
- **Disclosure:** encrypted personal fields, no personal data in logs, no plaintext phone in Redis, row-level security on both tables.
- **Denial and spend:** daily caps, batch limits, timeouts; no paid call inside a page request.
- **Privilege:** no send, dial or text path is added. Human approval is unchanged.

## Dependencies

- Phase 1 needs a single migration head and local Postgres and Redis.
- Existing libraries cover everything; add no new package.
- Provider keys are needed only for G15 and live measurement.

## Rollback

1. Turn off the relevant flag. Fields disappear and sending returns to today's rule without a deploy of code.
2. The waterfall fix and evidence recording have no flag; revert the Phase 1 commit. The new tables can stay unused.
3. Downgrade the migration only after the code is reverted. It deletes collected evidence permanently, but no profile data.
4. Commit each phase separately so any one can be reverted. Commit 1A apart from 1B for the same reason.

## Acceptance Criteria

- [ ] AC-1 to AC-15, AC-18 and AC-19 pass, with flag-on and flag-off evidence where a flag exists.
- [ ] AC-17 reviewed, and the user has seen the page.
- [ ] AC-16 passed, or recorded as a backlog note with affected flags off.
- [ ] No regression against the step 1 baseline.
- [ ] No accuracy number appears anywhere without its sample size and source.

## Operator Questions

These do not block code. They block turning flags on.

1. Do Beam's contracts allow showing provider data to Beam's customers? From excerpts of the vendors' own terms:
   - Apollo's standard terms limit API use to internal business purposes and prohibit giving third parties API access. It offers a separate reseller or embedding agreement. This affects the Apollo step already running today, not only the new fields.
   - PDL: "Cached Data may not be provided or displayed to more than one End User". This plan scopes the person and company caches to one owner. Repo research read an older PDL agreement as allowing display to customers.
   - Hunter: not checked. Verification also sends visitor addresses to Hunter, so confirm the privacy notice names it.
2. Which provider plans is Beam on? This decides the caps and whether phone fields arrive at all.
3. Who can supply at least 30 consented records with known answers for measurement?
4. What daily numbers should the Hunter and Apollo outage caps use?

### Other places provider data crosses customers (not changed here; decide with counsel)

| Place | What is shared |
|---|---|
| `beam_identity_graph` | Email, name and location found for one customer, from any provider including PDL and Apollo, reused for all customers. `source_provider` records the origin |
| `company_graph` and the Redis IP-to-company entries (`identity_resolver.py`) | Company domain by IP, including paid PDL and IPinfo answers |
| `/api/v1/paid/company-from-domain` | Sells PDL company data to outside callers, one call at a time. Flag `inflow_x402_enabled` was off when last recorded |
| Public demo (`routers/demo.py`) | Shows PDL person data to anonymous visitors |
| TinyFish and OSINT caches | Public-web findings keyed by name and company, or by address, shared by all customers. The search term can come from PDL or Apollo |

## Resume and Execution Handoff

1. **Plan path:** `process/features/visitors-identity/active/enrichment-with-proof_25-12-26/enrichment-with-proof_PLAN_25-12-26.md`
2. **Last completed step:** 58. See Deviations.
3. **Validate-contract status:** written 25-12-26, below.
4. **Context loaded:** `process/context/all-context.md`, `process/context/tests/all-tests.md`, orchestration protocol, visitors-identity feature files, outbound-prospecting provider research.
5. **Next step:** independent re-check of the review fixes, step 59 evidence pack, then the operator checks.

## Deviations

| Where | What differs | Why |
|---|---|---|
| Step 9 | A domain-derived company does not replace a populated column that has no evidence. The old value is stored as `unrecorded` and stays shown | Rank alone would let a guess overwrite a value that probably came from a provider |
| Step 12 | `record` runs before `_apply`, not after | It also clears a previous person's values, which `_apply` would otherwise leave in place |
| Step 12 | An answer about an address the visitor no longer has is refused, like an erased visitor | The rules covered a stale row, not a stale answer still in flight |
| Step 12 | A corroborated job change deletes the company facts | They describe the employer the person left |
| Step 20 | Both vendors' documentation hosts are blocked from the build environment. Fields come from PDL's SDK types and the table above | Flags stay off until one live answer is checked |
| Step 23 | Apollo phone numbers are never read | They need a paid reveal, and the same list can hold a switchboard number |
| Step 23 | The demo gets no extended field or phone, not even encrypted | It has no visitor to store them for |
| Step 25 | The daily cap lives in `services/daily_cap.py` | The Apollo outage cap and Phase 3 need the same thing |
| Step 28 | Hunter's pages could not be opened. Fields come from the excerpts in the table above | The provider flag stays off until one live answer is checked |
| Step 30 | `unknown` does replace an `invalid` with reason `no_mx_record` once the domain accepts mail again | Otherwise a domain with a brief outage of its records stays blocked for 90 days unless Hunter is on |
| Step 30 | A sweep stops after three provider failures in a row. The rest wait for the next sweep | An outage would hold the job for up to an hour and mark the whole batch unknown for 7 days |
| Step 30 | Unconfirmed person-graph guesses are not checked unless `candidate_outreach_enabled` is on. Any suppression scope skips the person | The send loop holds them back too, so a check would only spend credits and share an address |
| Step 32 | A new cold-outbound audience also leaves out blocked addresses (`cold_outreach.eligible_contact_ids`) | The count shown to the owner would otherwise include people who cannot be emailed |
| Flags | `email_verification_enabled` is off in both Cloudflare profiles, not `all` | Instruction at EXECUTE |
| Step 36 | Bot-suspect, agent-operated and company-excluded people get no reasons either | Same people the drafter or sender must not chase |
| Step 36 | `job_change` also needs the event's new employer to match the profile | The event has no address, so it outlives the person it was about (AC-19) |
| Step 38 | Drafts get no page, date, visit count or AI source, only a neutral note plus employer and company facts sources agree on | Leaving them out is stronger than asking the model not to mention them |
| Step 51 | `--min-sample` can be raised above 30, not lowered | Lowering it would defeat the rule |
| Step 52 | Live lookups skip Redis entirely and are not retried | The configured Redis may be production's, and a retry could be billed outside the cap |
| Step 52 | A live run cannot measure the headline, company facts or phone | The enricher adds them only for a real visitor, which would also write the cost ledger |
| Step 36 | `job_change` also needs evidence for the current address that is as old as the event | Matching the employer alone let a new person at the same company inherit the change |
| Step 41 | A visitor without an address gets a null email status, not `unchecked` | There is nothing to check |
| Step 45 | Team viewers no longer see the research and confirm buttons | Those spend credits or quota, and the API already refuses viewers |
| Step 45 | "Verified visitor" now reads "Identified visitor" | It could sit next to an address that is not verified |
| Step 45 | The action buttons wrap on a phone | The second one ran off the screen |
| Step 46 | `vitest.config.ts` compiles JSX the way Next does | No component could be rendered in a test before |
| Review | `manual` evidence about a previous person is deleted, not kept | It described the old person. The owner sees an empty field instead of somebody else's |
| Review | Daily caps moved from Redis to `api_usage_logs` (category `daily_cap`) | Redis on Cloudflare starts empty at every restart, which reset the caps. TinyFish and per-site job-change caps are still in Redis |
| Review | Erasure and site delete also clear TinyFish, Twitter and OSINT cache entries, and a lookup that ends after them clears its own | They held personal data for up to 30 days. Clearing also makes other customers of a shared entry look it up again |
| Review | `email_domain` never counts as a disagreeing source | A guess from an address is not a second opinion |
| Extra | Three demo log lines now record the error type, not its text | PDL's request URL contains the address |

| Second review | Guessing whether two identities are one person is gone, with "clear when unsure". Previous values move to `previous_identities` (added to the unreleased migration `e2b7c94d1f63`). This replaces the `manual` row above | The guess failed both ways: titles and middle names made strangers one person, and a fixed typo destroyed typed values |
| Second review | A false alarm (Bob and Robert, a married name) moves the values to history until a member keeps them | Decided: a click is cheaper than a wrong profile or lost data |
| Second review | An email check stays when only the name changes | It is about the address |
| Second review | Pending drafts of a previous identity become rejected with reason `identity_changed`, and pending again when it returns. Approved, sent and failed ones are left alone | A human has already decided about those |
| Second review | Company facts from before a job change are kept as history without a keep button | They are about the former employer |
| Second review | An identity changed before this release, on a profile without evidence, is not noticed and nothing is cleared | Nothing stored says whose the values are |
| Second review | Provider cache keys include the name. A renamed identity costs one more lookup | The next person behind a shared inbox got the previous person's answer |
| Second review | Daily caps count in Redis and are rebuilt from `api_usage_logs` when the counter is missing. This replaces the advisory lock | Every claim waited for a second connection while holding one; five at once froze the pool |
| Second review | An enrichment holds no connection while it waits for a provider or a claim | Same |
| Second review | If Redis loses its counter during a claim, one call may be counted twice | Never one too many spent |
| Last check | An identity change locks the visitor, those merged into them and the visitor they join together, in `visitor_id` order (`lock_people`) | Two visitors who swapped addresses ended up pointing at each other |
| Last check | A draft is discarded when the visitor changed while it was written | It greets the wrong person, and nobody has seen it yet |
| Last check | A scan in progress is not kept in history | It came back as running and refused every new scan |

## Validate Contract

Status: PASS
Date: 25-12-26
date: 2026-12-25
generated-by: outer-pvl

**PASS means the code may be written.** It does not approve turning on any flag that uses provider data. No test has been run: this worktree has no Python or web packages installed.

Parallel strategy: sequential
Rationale: Phases 1, 2 and 5 share files and carry schema, personal-data and email-sending risk. Phases 3, 4 and 6 are independent and may run at the same time in separate worktrees with their own databases.

How this was checked: one validator read the code paths directly. The usual separate reviewers per area were not started, so independent review happens at EXECUTE. Two SQLAlchemy behaviours were confirmed by running version 2.0.35: the default JSONB type writes JSON `null`, and `key_share=True` produces `FOR NO KEY UPDATE`.

### Test gates

Exact commands are in Verification Evidence.

| criterion id | behavior | strategy | proving test | gap-resolution |
|---|---|---|---|---|
| AC-1, AC-2 | Values, ranks and conflicts are computed correctly | Fully-Automated | G1 | B |
| AC-1, AC-2, AC-3, AC-18, AC-19 | Evidence really is stored, serialized, scoped to one person and one owner | Fully-Automated | G2 | B |
| AC-4, AC-18 | One provider failing does not stop the rest; outage spend is capped | Fully-Automated | G3 | B |
| AC-8, AC-9 | Fields map safely; the paid company lookup is capped | Fully-Automated | G4 | B |
| AC-7 | A phone that is stored reaches no other outlet | Fully-Automated | G5 | B |
| AC-5 | Only conclusive answers give invalid | Fully-Automated | G6 | B |
| AC-6 | Only a current invalid blocks a send, cold sends included | Fully-Automated | G7 | B |
| AC-10 | Reasons are fixed-order and withheld for people Beam may not contact | Fully-Automated | G8 | B |
| AC-11 | Reasons are fenced in prompts; drafts stay pending | Fully-Automated | G9 | B |
| AC-12 | No rate below the minimum sample; spend stops at the cap | Fully-Automated | G10 | B |
| AC-13, AC-14 | Erasure wins against a concurrent enrichment; strangers get 404 | Fully-Automated | G11 | B |
| AC-3, AC-9 | The API and page cope with full, legacy, empty and older payloads | Fully-Automated | G12 | B |
| AC-15 | Migration up, down, up; row-level security; one head | Fully-Automated | G13 | B |
| AC-17 | Page is readable in all four states | Agent-Probe | G14 | B |
| AC-16 | Live payloads match the mapped fields | Hybrid | G15 | D |

Gap-resolution: A proven now; B this plan adds the test; C deferred to a named phase; D backlog note, flags stay off.

Failing stubs (write these first):

- G1: `def test_equivalent_values_do_not_conflict(): raise NotImplementedError("TDD stub: should prove equivalent values agree, different values conflict")`
- G2: `def test_previous_person_evidence_is_dropped(): raise NotImplementedError("TDD stub: should prove new email removes the old person's provider rows")`
- G3: `def test_apollo_runs_when_pdl_has_no_credits(): raise NotImplementedError("TDD stub: should prove PDL 402 falls through to Apollo within the cap")`
- G4: `def test_boolean_phone_and_facts_are_dropped(): raise NotImplementedError("TDD stub: should prove a boolean where text is expected is ignored")`
- G5: `def test_stored_phone_reaches_no_outlet(): raise NotImplementedError("TDD stub: should prove phone readable in evidence, absent from every outlet")`
- G6: `def test_dns_outage_is_unknown(): raise NotImplementedError("TDD stub: should prove a resolver failure never gives invalid")`
- G7: `def test_failed_status_read_still_sends(): raise NotImplementedError("TDD stub: should prove a failed status read does not stop the batch")`
- G8: `def test_no_reasons_for_suppressed_person(): raise NotImplementedError("TDD stub: should prove a suppressed person gets an empty list")`
- G9: `def test_hostile_page_title_stays_fenced(): raise NotImplementedError("TDD stub: should prove hostile text cannot leave the fence")`
- G10: `def test_n29_prints_no_rate(): raise NotImplementedError("TDD stub: should prove 29 rows print not enough data")`
- G11: `def test_erasure_waits_for_uncommitted_enrichment(): raise NotImplementedError("TDD stub: should prove no row survives in either order")`
- G12: `def test_detail_marks_legacy_value_not_recorded(): raise NotImplementedError("TDD stub: should prove a legacy value has no invented source")`
- G13: `def test_evidence_tables_have_rls(): raise NotImplementedError("TDD stub: should prove both tables have row-level security")`

Legacy line form:

- API and services: Fully-automated: G1 to G11, G13
- Web: Fully-automated: G12; agent-probe: G14
- Live providers: hybrid: G15, needs provider keys, one consented record and an operator

### Dimension findings

- Infra fit: PASS. One migration head today (`b3d9e6a2f174`). Cloudflare needs the migration applied before 1B is deployed.
- Test coverage: PASS. Fixed: gates that could pass on an empty table or a fake database now assert stored rows first.
- Breaking changes: PASS. API changes are additive and optional. Cache keys change once, with a small one-time spend.
- Security surface: PASS. Fixed: erasure race, wrong-person evidence, cached records shared between customers, and phones in captured request logs.
- Phase 1: PASS. Highest-risk edit: `_upsert_profile` together with the visitor row lock.
- Phase 2: PASS. Highest-risk edit: keeping readable phones out of the returned dict, which the public demo also uses.
- Phase 3: PASS. Highest-risk edit: the skip inside the send loop, shared by campaign and cold sends.
- Phase 4: PASS. Highest-risk edit: the new prompt parameter.
- Phase 5: PASS. Highest-risk edit: filling the detail route without breaking the page when a read fails.
- Phase 6: PASS. Offline by default.

### Defects fixed in the plan

1. JSON `null` would have rejected every encrypted row, and the savepoint would have hidden it.
2. A previous person's values could outrank the new person's.
3. An uncommitted enrichment could survive an erasure.
4. Locks would have been held during slow network calls.
5. Job changes would have been re-detected in a loop.
6. PDL-only installations would never have reached `failed`; 402 was not handled.
7. Apollo spend was unbounded during a PDL outage.
8. The retry job would have selected the same visitors forever.
9. PDL and Apollo caches were shared between customers.
10. Disposable and international addresses would have been marked `invalid`, as would every address behind a broken resolver.
11. An old Hunter date would have triggered a paid recheck every sweep.
12. A failed status read would have stopped the rest of the send batch.
13. Uploaded contacts, the cold-outbound audience, would never have been verified.
14. Erasure reports "deleted" even when a missing table has aborted its transaction.
15. The proxy sweep and request-log redaction were missing from scope.
16. The scheduler job-count test was missing from scope.

### Execute-agent instructions

1. Start with Phase 1A only, then 1B. Report before Phase 2.
2. Record the test baseline before the first edit.
3. Pin `DATABASE_URL` and Redis to disposable local instances in every command. The root `.env` may point at production.
4. Run the full unit suite after each phase; several tests count jobs, routes and modules.
5. Never set `reveal_phone_number`. Never make a live provider call in a test.
6. If the code disagrees with this plan, stop and report. Do not redesign.
7. High-risk evidence pack: required before the work is called ready.

### Open gaps

- Live provider fields (AC-16): known-gap, G15. Flags stay off until it runs.
- Provider licences: a user decision, listed in Operator Questions. The Apollo question also covers what runs today.
- Provider data already shared between customers elsewhere: listed, not changed.
- Signed-in browser tests: existing sign-in harness gap, covered by G12 and G14.

### What This Coverage Does NOT Prove

- G1 to G4: that any provider returns these fields on Beam's plan, or that a value is true.
- G5: outlets added later; copies in third-party error tracking.
- G6, G7: that Hunter's answers are right, or real delivery. Providers and mail servers are faked.
- G8, G9: that the reasons improve replies, or that the live model always obeys the fence.
- G10: any real accuracy figure. The fixture is synthetic.
- G11: rows already copied into the shared identity graph, or into database backups.
- G12, G14: the signed-in production page, or every browser.
- G13: how long the migration takes on production, or that it was applied on Cloudflare.
- G15: more than one record per provider.

Gate: PASS (no unresolved coding defects; plan updated)
Accepted by: not applicable to a PASS. The user has not yet accepted the licence or provider-field gaps; those are asked before any flag goes on.

## Autonomous Goal Block

```
SESSION GOAL: Enrichment With Proof - every enriched value shows its source, date and disagreements
Charter + umbrella plan: N/A - single plan
Plan: process/features/visitors-identity/active/enrichment-with-proof_25-12-26/enrichment-with-proof_PLAN_25-12-26.md
Autonomy: proceed through reversible steps in order; one execute agent per phase; independent test run after each phase; record blocked items in the feature backlog and continue
Order: 1A -> 1B -> 2 -> (3, 4, 6; parallel only in separate worktrees with separate databases) -> 5 -> 7
Hard stop conditions / safety constraints:
- Never run migrations or scripts against a remote database; pin DATABASE_URL to a disposable local one
- Never turn on a flag in production, deploy, or push without the user's instruction
- Never make a live or paid provider call; G15 and live measurement belong to the operator
- Never request a phone reveal; never write provider phones to identified_visitors.phone
- Never send email; drafts stay pending human approval
- Public repository: no real addresses, account ids, keys or customer names
- Stop if the code contradicts the plan
Next phase: EXECUTE Phase 1A
Validate contract: inline in plan
Execute start: G1, G2, G3, G11, G13 for Phase 1 | web: G12 | probe: G14 | high-risk pack: yes
```
