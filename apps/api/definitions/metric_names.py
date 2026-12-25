"""Every headline number: what it is called, what it counts, what computes it.

Two entries may share a label only when one function computes both, or when they
differ in grain alone. ``exception`` marks a number that shares its idea with
another one but counts something else; the text says what.
"""

_HUMAN = "human visitors"
_ALL = "every visitor row, imports and agent-derived rows included"
_LIFETIME = "all time"
_TRAILING = "trailing N days by last_seen"
_TODAY = "since UTC midnight"

_BY_SITE = "apps.api.routers.visitors_helpers:compute_visitor_stat_counts_by_site"
_KPIS = "apps.api.services.kpi:compute_kpis"
_TREND = "apps.api.services.timeseries:compute_timeseries"
_CONVERSIONS = "apps.api.services.metrics:conversion_summary_by_site"
_ASSISTANT = "apps.api.agents.workspace_tools:build_ask_tools"


def _metric(label, family, population, window, source, *, predicate="none", **extra):
    return {
        "label": label,
        "family": family,
        "population": population,
        "window": window,
        "predicate": predicate,
        "grain": "total",
        "source": source,
        **extra,
    }


METRICS = {
    # Overview, per-site stats and the assistant's snapshot
    "overview.visitors": _metric("Visitors", "overview", _HUMAN, _LIFETIME, _BY_SITE),
    "overview.identified": _metric(
        "Identified", "overview", _HUMAN, _LIFETIME, _BY_SITE, predicate="identified"
    ),
    "overview.candidates": _metric(
        "Candidates", "overview", _HUMAN, _LIFETIME, _BY_SITE, predicate="candidate",
        exception="GET /visitors/{site_id}/stats leaves this out and always reports 0",
    ),
    "overview.enriched": _metric(
        "Enriched", "overview", _HUMAN, _LIFETIME, _BY_SITE, predicate="enriched"
    ),
    "overview.enriched_unsegmented": _metric(
        "Ready to segment", "overview", _HUMAN, _LIFETIME, _BY_SITE,
        predicate="enriched and not segmented",
    ),
    "overview.eligible_for_resolution": _metric(
        "Ready to identify", "overview", _HUMAN, _LIFETIME, _BY_SITE,
        predicate="resolution-eligible",
    ),
    "overview.could_enrich_more": _metric(
        "Could enrich more", "overview", "enrichment profiles", _LIFETIME, _BY_SITE,
        predicate="completeness below 0.6",
    ),
    # KPI strip (one total) and trend chart (one value per day)
    "kpi.visitors": _metric("Visitors (all sources)", "kpi", _ALL, _TRAILING, _KPIS),
    "kpi.identified": _metric(
        "Identified (all sources)", "kpi", _ALL, _TRAILING, _KPIS, predicate="identified"
    ),
    "kpi.candidates": _metric(
        "Candidates (all sources)", "kpi", _ALL, _TRAILING, _KPIS, predicate="candidate"
    ),
    "kpi.enriched": _metric(
        "Enriched (all sources)", "kpi", _ALL, _TRAILING, _KPIS, predicate="enriched"
    ),
    "kpi.high_intent": _metric(
        "High-intent leads (all sources)", "kpi", _ALL, _TRAILING, _KPIS,
        predicate="identified and high intent",
    ),
    "trend.visitors": _metric(
        "Visitors (all sources)", "kpi", _ALL, _TRAILING, _TREND, grain="per_day"
    ),
    "trend.identified": _metric(
        "Identified (all sources)", "kpi", _ALL, _TRAILING, _TREND, predicate="identified",
        grain="per_day",
    ),
    "trend.candidates": _metric(
        "Candidates (all sources)", "kpi", _ALL, _TRAILING, _TREND, predicate="candidate",
        grain="per_day",
    ),
    "trend.high_intent": _metric(
        "High-intent leads (all sources)", "kpi", _ALL, _TRAILING, _TREND,
        predicate="identified and high intent", grain="per_day",
    ),
    # Identifications per day
    "meter.identified_today": _metric(
        "Identifications used today", "identified_today",
        "identified rows without unconfirmed browser claims", _TODAY,
        "apps.api.services.usage_limits:get_identify_usage",
    ),
    "overview.identified_today": _metric(
        "Identified today", "identified_today", "every identified row", _TODAY,
        "apps.api.services.usage_limits:identify_usage_by_site",
        exception="also counts unconfirmed browser claims, which the meter does not",
    ),
    "digest.identified": _metric(
        "Identified in the last 24 hours", "identified_today",
        "identified rows without agent-origin rows", "trailing 24 hours",
        "apps.api.services.daily_digest:_site_day_stats",
    ),
    # Conversions: one function, each caller picks the window
    "conversions": _metric(
        "Conversions", "conversions", "every conversion", "since the caller's cutoff",
        _CONVERSIONS,
    ),
    "conversions.attributed_revenue": _metric(
        "Attributed revenue", "conversions", "campaign-attributed conversions",
        "since the caller's cutoff", _CONVERSIONS,
    ),
    "drafts.pending": _metric(
        "Pending drafts", "drafts", "one user's drafts", _LIFETIME,
        "apps.api.services.metrics:pending_drafts_count", predicate="pending",
    ),
    "costs.owned_coverage": _metric(
        "Owned coverage (lookups)", "costs", "successful identity lookups, not visitors",
        "trailing N days", "apps.api.routers.costs:get_cost_summary",
    ),
    # The assistant's own tools
    "assistant.recent_visitors": _metric(
        "Recent visitors (assistant)", "assistant",
        "rows that are neither abuse-flagged nor agent-derived", _TRAILING, _ASSISTANT,
        tool="get_recent_visitors",
    ),
    "assistant.pending_drafts": _metric(
        "Pending drafts (assistant)", "assistant", "one user's drafts", _LIFETIME, _ASSISTANT,
        predicate="pending", tool="get_pending_drafts_count",
    ),
    # Same idea as an Overview number, different population
    "sites.detected_visitors": _metric(
        "Visitors detected (unfiltered)", "unfiltered", _ALL, _LIFETIME,
        "apps.api.routers.sites:detection_preview",
        exception="no human-only filter, unlike the Overview's Visitors",
    ),
    "segmentation.trigger": _metric(
        "Enriched visitors awaiting segmentation (unfiltered)", "unfiltered", _ALL, _LIFETIME,
        "apps.api.services.segmentation_trigger:check_and_trigger_segmentation",
        predicate="enriched and not segmented",
        exception="no human-only filter, unlike the Overview's Ready to segment",
    ),
}
