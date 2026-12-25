---
name: report:assistant-recent-visitors-population
description: "The assistant's get_recent_visitors tool counts a different population from every dashboard number"
date: 24-12-26
metadata:
  node_type: memory
  type: report
  feature: general-plans
---

# Assistant: which visitors are "recent"?

`get_recent_visitors` in `apps/api/agents/workspace_tools.py` leaves out abuse-flagged and agent-derived rows. The dashboard's human-only rule leaves out agent-derived rows and unvisited imports, and keeps abuse-flagged ones. So the assistant's total can differ from the Visitors page in both directions.

Phase 2 of the metrics layer left it alone (changing it moves a number the assistant quotes) and registered it under its own name, `assistant.recent_visitors`.

To close: decide whether the tool should use `human_only_visitor_filter()`, alone or together with the abuse filter.
