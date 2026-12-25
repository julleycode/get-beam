"""Pure rules of enrichment evidence: comparison, conflicts, cleaning, ranks.

Nothing here proves a row is stored. See the integration test for that.
"""

import pytest

from apps.api.config import settings
from apps.api.models.enrichment_evidence import EVIDENCE_SOURCES
from apps.api.services import enrichment_evidence as ev


def test_sources_are_ranked_as_agreed():
    assert sorted(ev.SOURCE_RANK, key=ev.SOURCE_RANK.get) == [
        "manual",
        "pdl",
        "apollo",
        "tinyfish",
        "email_domain",
        "unrecorded",
    ]
    assert tuple(ev.SOURCE_RANK) == EVIDENCE_SOURCES


@pytest.mark.parametrize(
    "field,a,b",
    [
        ("company_name", "Acme, Inc.", "ACME"),
        ("linkedin_url", "https://www.linkedin.com/in/x/?a=1", "linkedin.com/in/x"),
        ("personal_website", "http://Example.com/", "https://example.com"),
        ("job_title", "Head  of Growth", "head of growth"),
        ("industry", "Software", "software "),
        ("company_size", "250", "201-500"),
        ("company_size", "11-50", "11 - 50"),
        ("company_size", "12000", "10001+"),
        ("twitter_handle", "@Jane", "https://twitter.com/jane"),
        ("phone", "+1 415 555 0100", "+14155550100"),
        ("company_headcount", 40, 40.0),
        ("company_technologies", ["React"], ["Vue"]),
        ("company_last_funding_date", "2024-01-01", "2023-01-01"),
    ],
)
def test_equal_enough_is_not_a_conflict(field, a, b):
    assert ev.has_conflict(field, [a, b]) is False
    assert ev.has_conflict(field, [b, a]) is False


@pytest.mark.parametrize(
    "field,a,b",
    [
        ("company_name", "Acme", "Globex"),
        ("job_title", "Engineer", "Manager"),
        ("company_size", "40", "51-200"),
        ("company_size", "11-50", "51-200"),
        ("linkedin_url", "linkedin.com/in/x", "linkedin.com/in/y"),
        ("linkedin_url", "https://[broken", "linkedin.com/in/y"),
    ],
)
def test_different_values_conflict(field, a, b):
    assert ev.has_conflict(field, [a, a, b]) is True


def test_one_value_is_never_a_conflict():
    assert ev.has_conflict("job_title", ["Engineer"]) is False
    assert ev.has_conflict("job_title", []) is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("job_title", True),
        ("job_title", False),
        ("job_title", "   "),
        ("job_title", {"name": "x"}),
        ("company_headcount", True),
        ("company_headcount", "40"),
        ("company_headcount", -1),
        ("company_technologies", "React"),
        ("company_technologies", [1, None]),
        ("linkedin_url", "https://linkedin.com/in/" + "x" * 600),
    ],
)
def test_unexpected_types_are_dropped(field, value):
    assert ev._clean(field, value) is None


def test_values_fit_their_profile_column():
    assert len(ev._clean("linkedin_headline", "x" * 900)) == 500
    assert ev._clean("company_size", 40) == "40"
    assert ev._clean("company_technologies", ["React", 1, " "]) == ["React"]


def test_dropped_values_are_logged_by_field_name_only(monkeypatch):
    seen = []
    monkeypatch.setattr(ev.logger, "warning", lambda event, **kw: seen.append((event, kw)))
    assert ev._clean_all({"job_title": {"secret": "Jane"}, "industry": "x"}, "pdl") == {
        "industry": "x"
    }
    assert seen == [
        ("enrichment_value_dropped", {"source": "pdl", "fields": ["job_title"]})
    ]


def test_personal_fields_are_the_encrypted_ones():
    assert ev.ENCRYPTED_FIELDS <= set(ev.EVIDENCE_FIELDS)
    assert "phone" in ev.ENCRYPTED_FIELDS and "phone" not in ev.PROFILE_FIELDS


def test_hidden_fields_follow_their_flags(monkeypatch):
    for flag in ("enrichment_extended_fields_enabled", "provider_phone_enabled"):
        monkeypatch.setattr(settings, flag, False)
    base = {"phone", "linkedin_headline", *ev.COMPANY_FACT_FIELDS}
    assert not ev.visible_fields() & base
    monkeypatch.setattr(settings, "enrichment_extended_fields_enabled", True)
    assert ev.visible_fields() & base == base - {"phone"}
    monkeypatch.setattr(settings, "provider_phone_enabled", True)
    assert ev.visible_fields() == set(ev.EVIDENCE_FIELDS)
