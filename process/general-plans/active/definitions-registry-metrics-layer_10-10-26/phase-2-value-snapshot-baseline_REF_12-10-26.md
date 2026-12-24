---
name: reference:definitions-registry-metrics-layer-phase-2-value-snapshot-baseline
description: "Phase 2 value snapshot: how each frozen integer is derived, row by row, and the commit it was green on"
date: 24-12-26
metadata:
  node_type: memory
  type: reference
  feature: general-plans
---

# Phase 2 value snapshot baseline

- Test: `tests/integration/test_metrics_value_snapshot.py` (4 tests)
- `PHASE2_BASE_SHA`: `211e3e9dfffb5f898d88d907d8ed9e478b4fc9bb` (unmodified tree the test was green on)
- Checkpoint commit: the commit that added the test file
- The matrix below, the table in plan step A3 and the first run agreed on every value. No expected value was changed to match a run.

## S1, row by row

Family A = Overview, `/stats`, assistant (human-only, all time). Family B = KPI strip and trend (all rows, 30 days by `last_seen`). "Used" = `resolved_at` since UTC midnight. "24h" = the digest's last 24 hours, agent-origin rows excluded.

| Row | A total | A status | Eligible | B visitors | B status | B high intent | Trend day | Used | 24h |
|---|---|---|---|---|---|---|---|---|---|
| r1 | 1 | | | 1 | | | -2 | | |
| r1us | 1 | | US site rule | 1 | | | -2 | | |
| r2 | 1 | | intent | 1 | | | -2 | | |
| r3 | 1 | identified | | 1 | identified | 1 | 0 | 1 | 1 |
| r4 | 1 | identified | | 1 | identified | | -29 | | |
| r4b | 1 | identified | | 1 | identified | | none (X-2) | | |
| r5 | 1 | identified | | out of window | | | | | |
| r6 | 1 | candidate | | 1 | candidate | | -3 | 1 | 1 |
| r7 | agent row | | | 1 | identified | | -3 | 1 | agent-origin |
| r8 | 1 | | intent | 1 | | | -3 | | |
| r8b | 1 | identified | | 1 | identified | | -3 | 1 | 1 |
| r9 | unvisited import | | | 1 | identified | | 0 | 1 | 1 |
| r9p | 1 | identified | | 1 | identified | | -3 | | |
| r9c | 1 | | | 1 | | | -3 | | |
| r10 | 1 | identified | | 1 | identified | | -3 | | |
| r10b | 1 | identified | | 1 | identified | | -3 | | |
| r11, r11b | no visitor row | | | | | | | | 1 + 1 |
| r15 | 1 | | opted out | 1 | | | -3 | | |
| r16a | 1 | | AI referral | 1 | | | -3 | | |
| r16b | 1 | | handoff link | 1 | | | -3 | | |
| r17u, r17v | 1 + 1 | | | 1 + 1 | | | -3 | | |
| r18i | 1 | | intent | 1 | | | 0 | | |
| r18f | 1 | | intent | 1 | | | -3 | | |
| r19a | 1 | identified | | 1 | identified | 1 | -3 | | |
| r19b | 1 | | intent | 1 | | | -3 | | |
| r20 | 1 | | intent | 1 | | | 0 | | |
| **Sum** | **24** | **9 + 1** | **9** | **25** | **10 + 1** | **2** | 4 / 3 / 16 / 1 = 24 | **5** | **6** |

Other S1 values:

- Enriched 2 (r10, r10b); enriched and unsegmented 1 (r10); could enrich more 2 (profiles below 0.6: r7, r10).
- Digest new visitors 2 (r18i, r20), pageviews 5 + 7 + 3 = 15. With damping r18i goes: 1 and 8. Digest enriched 1 (r10).
- Drafts: acted 2 (r3, r10), acted on high intent 1 (r3), sent 1 (r10), pending 2 for user 1 and 1 for user 2.
- Conversions: 7 days c1, c2 = 2 (7000 cents, 5000 attributed); 30 days adds c3 = 3 (10000, 5000); c4 is out of both.
- 14 identified rows, so S1 is past the first-win boost of 5. S2 has 2 and is inside it, which is why `s2-a` is eligible.

## Reminder

Identified 3 (two on the first site, one on the second; the row 31 days old is before the last login), new visitors 2.

## X-4, found while writing this test

Commit `ddf5f66` made the budget meter and `/stats` skip unconfirmed `browser_capture` rows. The Overview, the digest and the reminder were not changed and still count them. So for a site with such a row today, `identify_used_today` is lower on `/stats` than on the Overview. The plan predates this. It is frozen like X-1 to X-3 (own test, own site: 1 normal row, 1 row without a provider, 1 claimed row gives meter 2, Overview 3, digest 3). Such rows only exist with `BROWSER_CAPTURE_REVIEW_ENABLED` on, which is OFF by default.
