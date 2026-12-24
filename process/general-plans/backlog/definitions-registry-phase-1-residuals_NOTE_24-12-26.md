---
name: report:definitions-registry-phase-1-residuals
description: "What Phase 1 of the definitions registry left open: retired-status edits waiting on a production count, stale comments, unrouted enriched checks, missing render test"
date: 24-12-26
metadata:
  node_type: memory
  type: report
  feature: general-plans
---

# Definitions registry, Phase 1 residuals

Source plan: `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-1-definitions-registry_PLAN_12-10-26.md`

## 1. Retired-status edits: waiting on the operator

The operator runs this once, read-only, against production:

```sql
SELECT identity_status, count(*) FROM visitors
WHERE identity_status NOT IN ('anonymous','candidate','identified','unresolvable','vpn_filtered','merged')
GROUP BY 1;
```

Zero rows: make the five D-6 edits and add scans D3(d) and D3(i). Any row: the founder decides first. Held edits:

- `apps/web/src/app/dashboard/visitors/page.tsx`: the `verified` badge condition, the `provider_candidate` badge branch, `idOk`, and the "Candidate" filter option (it sends `provider_candidate`, which matches no row written by current code).
- `apps/web/src/app/dashboard/visitors/[visitorId]/page.tsx`: the "Verified visitor" / "Candidate visitor" header line.

## 2. *Enriched* checks no phase routes to `enriched_filter()`

`routers/segments.py` (`trigger_segmentation`), `tasks/segmentation_tasks.py` (`_check_triggers`, `_run_segmentation_for_site`), `services/segmentation_trigger.py` (`check_and_trigger_segmentation`).

## 3. Comments that hand-copy a threshold

- `services/agent_company_resolution.py`: "intent>=40 eligibility gates" is false, the floor is 20.
- `models/site.py` (hot-visitor ping, 40), `services/social_intelligence.py` module docstring (60), `services/enricher.py` `_fetch_and_store_content` docstring (60): true today.

## 4. Missing render test

`apps/web/e2e/visitors.spec.ts` renders no identified or candidate row. Once the Clerk auth harness exists, seed one of each and check the badge, the enrichment control and the detail header.
