"""Reasons to reach out now: which ones, in what order, with what evidence, for whom."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import apps.api.main  # noqa: F401  registers ORM mappers
from apps.api.config import settings
from apps.api.services import reach_out_reasons as ror
from apps.api.services.agent_intent_signals import COMMERCIAL_PAGE_PREFIXES

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)


def _naive(days: float) -> datetime:
    return (NOW - timedelta(days=days)).replace(tzinfo=None)


def visitor(**kw):
    return SimpleNamespace(
        **{
            "identity_status": "identified",
            "pages_visited": [],
            "ai_source": None,
            "total_sessions": 1,
            "first_seen": _naive(5),
            "last_seen": _naive(1),
            "do_not_resolve": False,
            "is_abuse_flagged": False,
            "is_bot_suspect": False,
            "is_agent_operated": False,
            "is_agent_derived": False,
            **kw,
        }
    )


def identity(**kw):
    return SimpleNamespace(
        **{
            "resolution_provider": "form_capture",
            "source_agent_visit_id": None,
            "is_abuse_flagged": False,
            "do_not_email": False,
            "is_bot_suspect": False,
            "is_agent_operated": False,
            **kw,
        }
    )


def change(days=3, prior="Acme", new="Globex"):
    return SimpleNamespace(
        prior_company=prior,
        new_company=new,
        detected_at=NOW - timedelta(days=days),
        corroboration_signal="work_email_domain",
    )


def fact(*sources, conflict=False):
    return {
        "status": "recorded",
        "conflict": conflict,
        "sources": [
            {"source": s, "value": v, "fetched_at": NOW - timedelta(days=2), "displayed": i == 0}
            for i, (s, v) in enumerate(sources)
        ],
    }


FACTS = {"company_headcount": fact(("pdl", 120))}
EVERYTHING = dict(
    pages_visited=["https://s.example/pricing?email=jane@acme.example#x"],
    ai_source="chatgpt",
    total_sessions=3,
)


def build(v=None, i=None, **kw):
    v = v or visitor(**EVERYTHING)
    kw.setdefault("now", NOW)
    return ror.build_reasons(v, i or identity(), **kw)


def codes(reasons):
    return [r["code"] for r in reasons]


# ─────────────────────────── which reasons ───────────────────────────


def test_all_reasons_in_fixed_order_each_with_evidence():
    reasons = build(job_change=change(), company_now="Globex", facts=FACTS)
    assert codes(reasons) == [
        "job_change",
        "commercial_pages",
        "ai_referral",
        "repeat_visits",
        "company_fact",
    ]
    for reason in reasons:
        assert reason["label"] and reason["evidence"]
        for item in reason["evidence"]:
            assert set(item) == {"kind", "value", "source", "observed_at"}
            assert item["value"] not in (None, "") and item["source"]
            assert item["observed_at"] is None or item["observed_at"].tzinfo
    assert reasons == build(job_change=change(), company_now="Globex", facts=FACTS)


def test_page_evidence_has_no_query_and_no_invented_time():
    (reason,) = [r for r in build() if r["code"] == "commercial_pages"]
    page, last = reason["evidence"]
    assert page == {
        "kind": "page",
        "value": "https://s.example/pricing",
        "source": "site_visits",
        "observed_at": None,
    }
    assert last["kind"] == "last_visit"
    assert last["observed_at"] == NOW - timedelta(days=1)
    assert reason["label"] == "Viewed pricing; last visit on 2026-12-24"


def test_every_commercial_prefix_has_a_plain_name():
    assert set(ror.PAGE_NAMES) == set(COMMERCIAL_PAGE_PREFIXES)


@pytest.mark.parametrize(
    "pages", [[], None, ["https://s.example/blog/pricing-tips"], ["https://s.example/"], [7]]
)
def test_other_pages_are_not_commercial(pages):
    assert build(visitor(pages_visited=pages)) == []


@pytest.mark.parametrize("days,expected", [(13.9, True), (14.1, False)])
def test_visit_reasons_need_a_visit_within_14_days(days, expected):
    assert bool(build(visitor(**{**EVERYTHING, "last_seen": _naive(days)}))) is expected


@pytest.mark.parametrize("sessions,expected", [(2, []), (3, ["repeat_visits"])])
def test_repeat_visits_threshold(sessions, expected):
    assert codes(build(visitor(total_sessions=sessions))) == expected


@pytest.mark.parametrize("days,expected", [(29, ["job_change"]), (31, [])])
def test_job_change_window(days, expected):
    got = build(visitor(), job_change=change(days), company_now="Globex Inc.")
    assert codes(got) == expected


@pytest.mark.parametrize("company_now", [None, "Initech"])
def test_job_change_of_somebody_else_or_overruled_is_dropped(company_now):
    """When a visitor turns out to be another person the profile is cleared, but the
    old event stays."""
    assert build(visitor(), job_change=change(), company_now=company_now) == []


def test_a_company_fact_is_never_the_only_reason():
    assert build(visitor(), facts=FACTS) == []
    assert codes(build(visitor(total_sessions=3), facts=FACTS)) == [
        "repeat_visits",
        "company_fact",
    ]


def test_only_headcount_and_funding_are_facts_and_disagreement_is_shown():
    facts = {
        "company_headcount": fact(("pdl", 40), ("apollo", 900), conflict=True),
        "company_technologies": fact(("apollo", ["React"])),
        "phone": fact(("pdl", "+12025550147")),
    }
    got = build(visitor(total_sessions=3), facts=facts)[-1]["evidence"]
    assert [(e["kind"], e["value"], e["source"]) for e in got] == [
        ("company_headcount", 40, "pdl"),
        ("company_headcount", 900, "apollo"),
    ]


# ─────────────────────────── for whom ───────────────────────────


def test_no_reasons_for_suppressed_person():
    assert build()
    assert build(suppressed=True) == []


@pytest.mark.parametrize(
    "flag",
    [
        "do_not_resolve",
        "is_abuse_flagged",
        "is_bot_suspect",
        "is_agent_operated",
        "is_agent_derived",
    ],
)
def test_no_reasons_for_opted_out_bot_agent_or_abuse(flag):
    assert build(visitor(**EVERYTHING, **{flag: True})) == []
    # The visitor this one was merged into counts as well.
    assert build(merged_into=visitor(**{flag: True})) == []


@pytest.mark.parametrize(
    "kw",
    [
        {"do_not_email": True},
        {"is_abuse_flagged": True},
        {"is_bot_suspect": True},
        {"is_agent_operated": True},
        {"source_agent_visit_id": "a"},
        {"resolution_provider": "hunter"},
        {"resolution_provider": "browser_capture"},
        {"resolution_provider": None},
    ],
)
def test_no_reasons_for_people_beam_may_not_contact(kw):
    assert build(i=identity(**kw)) == []


def test_no_reasons_without_an_identity():
    assert ror.build_reasons(visitor(**EVERYTHING), None, now=NOW) == []


@pytest.mark.parametrize("allowed", [False, True])
def test_unconfirmed_candidate_follows_the_outreach_setting(monkeypatch, allowed):
    monkeypatch.setattr(settings, "candidate_outreach_enabled", allowed)
    guess = identity(resolution_provider="rb2b")
    assert bool(build(visitor(**EVERYTHING, identity_status="candidate"), guess)) is allowed
    assert build(visitor(**EVERYTHING), guess)  # confirmed by a person
    # A merged visitor has the status of the one it was merged into.
    merged = visitor(**EVERYTHING, identity_status="merged")
    assert build(merged, guess, merged_into=visitor())
    assert (
        bool(build(merged, guess, merged_into=visitor(identity_status="candidate"))) is allowed
    )


# ─────────────────────────── reading ───────────────────────────


class _Broken:
    def begin_nested(self):
        raise RuntimeError("no database")


async def test_flag_off_reads_nothing_and_a_failure_is_not_fatal(monkeypatch):
    v = SimpleNamespace(site_id="s", visitor_id="v")
    monkeypatch.setattr(settings, "reach_out_reasons_enabled", False)
    assert await ror.reasons_if_enabled(object(), v) is None
    monkeypatch.setattr(settings, "reach_out_reasons_enabled", True)
    assert await ror.reasons_if_enabled(_Broken(), v) is None
