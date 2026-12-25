"""AST gates over ``apps/api/jobs/scheduler.py``.

Covers **AC-V6 / E18** (the ``aggregation_sweep`` boot offset, Phase 3) and
**AC13 / E20** (``jitter`` + ``misfire_grace_time`` on every interval
``add_job``, Phase 4c).

Per E20 the authoritative arithmetic is **12 add_job calls total, 11 interval
(all asserted), 1 CronTrigger excluded**. Every count below is DERIVED by walking
the AST, never hardcoded to a line number — line numbers shift the moment a job
is inserted, which is exactly what Phase 3 did to Phase 4c's arithmetic.
"""

import ast
import pathlib

import pytest

pytestmark = pytest.mark.unit

SCHEDULER_PATH = (
    pathlib.Path(__file__).resolve().parents[2] / "apps" / "api" / "jobs" / "scheduler.py"
)


def _add_job_calls() -> list[ast.Call]:
    tree = ast.parse(SCHEDULER_PATH.read_text(encoding="utf-8"))
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "add_job"
    ]


def _kwargs(call: ast.Call) -> dict[str, ast.expr]:
    return {kw.arg: kw.value for kw in call.keywords if kw.arg}


def _job(job_id: str) -> ast.Call:
    for call in _add_job_calls():
        kw = _kwargs(call)
        node = kw.get("id")
        if isinstance(node, ast.Constant) and node.value == job_id:
            return call
    raise AssertionError(f"no add_job call registers id={job_id!r}")


def _is_interval(call: ast.Call) -> bool:
    return any(
        isinstance(arg, ast.Constant) and arg.value == "interval" for arg in call.args
    )


class TestAggregationSweepRegistration:
    def test_the_sweep_job_is_registered(self):
        _job("aggregation_sweep")  # raises if absent

    def test_it_is_an_interval_trigger_on_the_new_setting(self):
        call = _job("aggregation_sweep")
        assert _is_interval(call)
        minutes = _kwargs(call)["minutes"]
        assert isinstance(minutes, ast.Attribute)
        assert minutes.attr == "aggregation_sweep_interval_minutes"

    def test_it_targets_the_sweep_job_function(self):
        call = _job("aggregation_sweep")
        assert isinstance(call.args[0], ast.Name)
        assert call.args[0].id == "_aggregation_sweep_job"

    def test_ac_v6_it_carries_an_explicit_next_run_time_boot_offset(self):
        """A 60-min interval job on a service that redeploys hourly never fires
        without one — the documented resolution_sweep failure at scheduler.py."""
        call = _job("aggregation_sweep")
        assert "next_run_time" in _kwargs(call), (
            "aggregation_sweep must set next_run_time (E18); APScheduler's first "
            "interval fire is at +interval and the API process restarts on deploy"
        )

    def test_the_boot_offset_is_larger_than_the_existing_offsets(self):
        """E18: the sweep is the heaviest job — keep it off the boot burst."""
        offsets = []
        for call in _add_job_calls():
            nrt = _kwargs(call).get("next_run_time")
            if nrt is None:
                continue
            for node in ast.walk(nrt):
                if (
                    isinstance(node, ast.Call)
                    and getattr(node.func, "id", "") == "timedelta"
                ):
                    for kw in node.keywords:
                        if kw.arg == "seconds" and isinstance(kw.value, ast.Constant):
                            offsets.append((_kwargs(call)["id"].value, kw.value.value))

        by_id = dict(offsets)
        assert "aggregation_sweep" in by_id
        others = [v for k, v in by_id.items() if k != "aggregation_sweep"]
        assert others, "expected sibling jobs with boot offsets"
        assert by_id["aggregation_sweep"] > max(others)


class TestSchedulerInventory:
    def test_every_add_job_declares_an_explicit_id(self):
        for call in _add_job_calls():
            assert "id" in _kwargs(call)

    def test_cron_jobs_are_distinguishable_from_interval_jobs(self):
        """Phase 4c excludes the CronTrigger call from its jitter assertion."""
        calls = _add_job_calls()
        interval = [c for c in calls if _is_interval(c)]
        cron = [c for c in calls if not _is_interval(c)]
        assert len(interval) + len(cron) == len(calls)
        # Every job is either interval or CronTrigger — nothing else. The cron
        # set is the two digest emails (weekly outcomes + daily activity), the
        # daily inactivity sweep, and the weekly campaign-benchmark aggregation
        # (marketing-claims-gap Phase 3 — Sunday, deliberately clear of the
        # Monday digest); a new entry here means a new fixed-time job that
        # Phase 4c's jitter assertion must keep excluding.
        assert {_kwargs(c)["id"].value for c in cron} == {
            "outcome_digest",
            "daily_digest",
            "reengagement_sweep",
            "campaign_benchmark",
            "ad_insights_daily",
            "engage_benchmark_aggregate",
        }


class TestAC13IntervalJobHardening:
    """AC13 / E20 — Phase 4c.

    APScheduler's default ``misfire_grace_time`` is 1 second, so a late job is
    silently skipped; and interval triggers align to BOOT time, so every
    container in a deploy fires the same job simultaneously without ``jitter``.
    Both must therefore be EXPLICIT on every interval job.
    """

    def test_every_interval_job_sets_jitter(self):
        missing = [
            _kwargs(c)["id"].value
            for c in _add_job_calls()
            if _is_interval(c) and "jitter" not in _kwargs(c)
        ]
        assert not missing, f"interval jobs missing jitter: {missing}"

    def test_every_interval_job_sets_misfire_grace_time(self):
        missing = [
            _kwargs(c)["id"].value
            for c in _add_job_calls()
            if _is_interval(c) and "misfire_grace_time" not in _kwargs(c)
        ]
        assert not missing, f"interval jobs missing misfire_grace_time: {missing}"

    def test_the_values_are_positive_literals(self):
        for call in _add_job_calls():
            if not _is_interval(call):
                continue
            kw = _kwargs(call)
            job_id = kw["id"].value
            for name in ("jitter", "misfire_grace_time"):
                node = kw[name]
                assert isinstance(node, ast.Constant), (
                    f"{job_id}.{name} must be an explicit literal, not {ast.dump(node)}"
                )
                assert isinstance(node.value, int) and node.value > 0, (
                    f"{job_id}.{name} must be a positive int (got {node.value!r}); "
                    "0 would restore the silent-skip / thundering-herd behavior"
                )

    def test_the_cron_jobs_are_excluded_from_the_jitter_requirement(self):
        """jitter semantics differ for cron — E20 excludes every CronTrigger.

        A fixed send hour is the whole point of these jobs, and their per-site
        advisory lock (not jitter) is what keeps replicas from double-sending.
        """
        cron = [c for c in _add_job_calls() if not _is_interval(c)]
        assert cron, "expected at least one CronTrigger job"
        assert [c for c in cron if "jitter" in _kwargs(c)] == []

    def test_the_asserted_set_is_derived_not_hardcoded(self):
        """E20 arithmetic: 34 total / 28 interval / 6 cron — all AST-derived.

        Was 33/27/6; +1 interval job for email_verify_sweep (registered only under
        email_verification_enabled; it checks addresses and never sends).

        Was 32/27/5; +1 CRON job for engage_benchmark_aggregate (weekly pooled
        reply-strategy counts; registered only under engage_benchmark_enabled).

        Was 31/26/5; +1 interval job for reidentify_sweep (ip-best-selection
        Phase 1: capped automatic lookups for unresolved visitors; flag-gated OFF
        on auto_reidentify_enabled at the registration site AND in the runner;
        75s boot offset, below aggregation_sweep's 90s) -> 32/27/5.

        Re-derived 27-11-26 after merging conversion-apis (#11) + closed-won
        lookalikes (#12) onto main: both jobs present exactly once.

        Was 29/25/4; +1 interval job for poll_closed_won (closed-won-lookalikes —
        CRM closed-won read-back; flag-gated OFF on closed_won_lookalikes_enabled
        at the registration site AND in the wrapper; literal jitter 120 +
        misfire_grace_time, no next_run_time).

        Was 30/26/4; +1 CRON job for ad_insights_daily (ad-insights-seo-aeo —
        daily 04:30 UTC read-only ad-report ingest + content suggestions;
        flag-gated OFF on ad_insights_enabled at the registration site AND in
        the wrapper; cron, so excluded from the jitter assertion) -> 31/26/5.
        Was 28/24/4; +1 interval job for ad_conversions_sweep (conversion-apis —
        server-side ad conversions outbox; flag-gated OFF on
        ad_conversions_enabled at the registration site AND in the wrapper;
        literal jitter 30 + misfire_grace_time, no next_run_time).

        Re-derived 17-08-26 against the live scheduler in the same change that
        added the jobs (engage-learning-agent Phase 1), per this gate's own
        standing instruction: when a job is added, recompute the arithmetic here.
        Never relax the assertion — a relaxed count is how an unregistered or
        double-registered sweep ships unnoticed.

        Was 26/22/3; +2 interval jobs for engage outcome capture
        (engage-learning-agent Phase 1): engage_outcome_sweep (reply-back
        correlation) and engage_metrics_poll (public-metrics snapshots). Both are
        flag-gated OFF on engage_outcome_capture_enabled INSIDE the sweep body
        rather than at the registration site, so the registered count is stable
        whether the flag is on or off; both carry literal jitter (45 / 75) and
        misfire_grace_time, and deliberately NO next_run_time — aggregation_sweep's
        90s boot offset must remain strictly the largest.

        Was 25/21/3; +1 interval job for coop_expiry_sweep (identity-coop Phase 2a
        — FIFO credit-lot expiry sweep; flag-gated OFF on identity_coop_enabled,
        advisory-locked, and additionally gated at the registration site so a
        flag-OFF process registers no job at all).

        Was 23/21/2; +1 CRON job for reengagement_sweep (inactivity lifecycle —
        remind an idle owner at 7d, auto-pause tracking at 14d, one-time install
        nudge; flag-gated OFF on reengagement_enabled, advisory-locked). Cron,
        not interval, because the thresholds are day-granular and a predictable
        send hour is the point — so it is excluded from the jitter assertion.
        Before that 22/20/2; +1 interval job for ip_org_apnic_refresh (WS-E — APNIC
        per-AS user-population dataset feeding classify_ip_org_kind's numeric
        eyeball pre-check; weekly, flag-gated OFF on ip_org_apnic_refresh_enabled,
        fail-open).
        Was 20/18/2; +2 interval jobs for the IP-org evidence graph (Phase 3):
        ip_org_rir_refresh (RIR delegated-extended allocations — registered_holder
        evidence, weekly, flag-gated OFF, shares ONE advisory lock with
        ip_org_refresh because both DROP/RENAME the same table) and
        ip_org_rpki_refresh (validated RPKI ROAs — its own table, its own lock,
        daily, flag-gated OFF).
        Before that 19/17/2; +1 interval job for ip_org_refresh (rebuilds the
        self-hosted IP→org table from public CAIDA snapshots; flag-gated OFF on
        ip_org_lookup_enabled, fail-open, advisory-locked).
        Before that 18/16/2; +1 interval job for graph_erasure_sweep (cross-tenant
        identity-graph erasure queue drain — the only destructive actor in that
        feature, and the one job here that ships flag-ON by default, because it
        gates the REMOVAL of data Beam promised to delete).
        Before that 17/15/2; +1 interval job for ws2_classifier_sweep (WS2 agent-operated
        session classifier — batch-only, flag-gated OFF, visibility-only).
        Was 24/21/3; +1 CRON job for campaign_benchmark (marketing-claims-gap
        Phase 3 — the weekly cross-tenant benchmark aggregation runs at a fixed
        Sunday hour so the Monday digest always reads fresh rows, so it is
        excluded from the jitter assertion).
        Note: job-change detection adds NO add_job call — its two sweeps are
        Celery beat entries (celery_app.py), not APScheduler jobs.
        Before that 16/14/2; +1 interval job for promotion_sweep (identity-honesty
        Phase 5 — promotes tokenized-link clicks to a verified identity off the
        ingest hot path). Before that 15/13/2; +1 interval job for
        agent_ip_range_refresh (re-fetches the
        published per-agent IP ranges; stale ranges make real agents read as
        forged). Before that 14/12/2 → +1 interval job for
        outlier_traffic_damping_sweep (outlier/internal-traffic damping,
        27-07-26). Before that 13/12/1 → +1 cron job for daily_digest. Before
        that 12/11/1 → +1 interval job for cadence_bot_flag_sweep. Updated per
        this gate's own instruction to re-derive the arithmetic when a job is
        added — never to relax the assertion.
        """
        calls = _add_job_calls()
        interval = [c for c in calls if _is_interval(c)]
        assert len(calls) == 34, f"expected 34 add_job calls, found {len(calls)}"
        assert len(interval) == 28, (
            f"expected 28 interval calls, found {len(interval)}; if a job was "
            "added or removed, update E20's arithmetic — do not relax this gate"
        )


class TestAdInsightsDailyGating:
    """ad-insights-seo-aeo G1b: the cron job exists only inside the flag branch."""

    def test_registered_only_inside_the_ad_insights_enabled_branch(self):
        tree = ast.parse(SCHEDULER_PATH.read_text(encoding="utf-8"))
        target = _job("ad_insights_daily")
        gated = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Attribute)
            and node.test.attr == "ad_insights_enabled"
            and any(
                isinstance(n, ast.Call) and n.lineno == target.lineno
                for stmt in node.body
                for n in ast.walk(stmt)
            )
        ]
        assert gated, "ad_insights_daily add_job must sit inside `if settings.ad_insights_enabled:`"

    def test_it_is_a_cron_job_with_a_grace_window(self):
        call = _job("ad_insights_daily")
        assert not _is_interval(call)
        kw = _kwargs(call)
        assert isinstance(kw["misfire_grace_time"], ast.Constant)
        assert kw["misfire_grace_time"].value == 3600
        assert "jitter" not in kw
