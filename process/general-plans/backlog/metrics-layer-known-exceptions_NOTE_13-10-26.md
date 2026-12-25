---
name: report:metrics-layer-known-exceptions
description: "Numbers that still disagree after Phase 2 of the metrics layer: frozen as they are, each needs a decision before a value moves"
date: 24-12-26
metadata:
  node_type: memory
  type: report
  feature: general-plans
---

# Metrics layer, known exceptions

Phase 2 changed no value. These disagreements existed before it and still do. X-1, X-2 and X-4 are pinned by `tests/integration/test_metrics_value_snapshot.py`; a fix is a visible value change, so the founder decides, and the snapshot is then edited on purpose.

| # | What disagrees | Where | Smallest fix |
|---|---|---|---|
| X-1 | `GET /visitors/{site_id}/stats` always reports 0 candidates; the Overview reports the real count | `routers/visitors.py:get_visitor_stats` never passes `candidates` | Pass `counts["candidates"]` |
| X-2 | The KPI strip can count up to 24 hours more history than the trend chart draws | `services/kpi.py` cuts at now minus N days, `services/timeseries.py` draws whole calendar dates | Start both at the same midnight |
| X-3 | Two counts skip the human-only filter the Overview applies | `routers/sites.py:detection_preview` (total visitors), `services/segmentation_trigger.py:check_and_trigger_segmentation` (enriched, not segmented) | Add `human_only_visitor_filter()`; the second changes when segmentation starts |
| X-4 | "Identified today" counts unconfirmed browser claims on the Overview, in the daily digest and in the reminder email; the budget meter and `/stats` leave them out | Since `ddf5f66` only the meter excludes `browser_capture` rows | In `routers/dashboard.py:get_overview` pass `budget_population()`; decide the two emails separately |

X-4 shows only while `BROWSER_CAPTURE_REVIEW_ENABLED` is on or such rows remain. Settle it before that flag is turned on.

## Inline *enriched* checks no phase routes

`routers/segments.py:trigger_segmentation`, `tasks/segmentation_tasks.py:_check_triggers` and `:_run_segmentation_for_site`, `services/segmentation_trigger.py:check_and_trigger_segmentation`. `tests/unit/test_metrics_single_definition.py` holds them at exactly four.
