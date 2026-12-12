# outbound-prospecting

<!-- Part of Beam -->

## Scope

Outbound prospecting — acquiring people Beam does not yet have: ICP search via licensed third-party APIs, email find + verify, a per-contact provenance record, a prospect store walled off from `beam_identity_graph`, jurisdiction gating, and outbound credits. Hands off to `campaigns-outreach` for drafting, approval, and sending.

## Key Source Files

- `apps/api/services/identity_providers/{apollo,hunter,pdl,base}.py` — provider clients (Apollo people search, Hunter domain search, PDL enrich, retry/error taxonomy)
- `apps/api/services/contact_importer.py` — phantom-visitor pattern (the closest existing data model for a prospect)
- `apps/api/services/identity_classification.py` — `is_emailable_identity` guardrail (refuses apollo/hunter provenance today)
- `apps/api/services/{campaign_sender,email_rate_limiter,suppression,usage_limits,billing,api_pricing}.py` — send loop, hourly cap, suppression, budgets, plan limits, cost estimates
- `apps/api/models/{visitor,campaign,segment,api_usage,api_key}.py`
- `apps/api/routers/{contacts,campaigns,segments,api_keys}.py`
- `apps/web/src/lib/{plans.ts,api.ts}`

## Related Context

- `process/context/all-context.md` — AI Layer section + Business Guardrails #1 (never auto-send) and #3 (PII/GDPR)
- `process/features/campaigns-outreach/_GUIDE.md` — downstream draft/approve/send surface
- `process/features/billing/_GUIDE.md` — plans, quotas, BYOK keys

## Current Status

RESEARCH complete 02-09-26 (4 legs, see `active/outbound-prospecting_02-09-26/outbound-prospecting_RESEARCH-INDEX_02-09-26.md`); awaiting founder decisions before SPEC; no code changed.

## Folder Contents

```
process/features/outbound-prospecting/
  active/       -- in-progress plans (each task in a {slug}_{date}/ folder)
  completed/    -- archived completed plans
  backlog/      -- deferred/future plans
```

All artifacts colocate inside each `{slug}_{date}/` task folder. Do NOT create `reports/` or `references/` sibling dirs.
