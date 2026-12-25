"""Scoring provider answers against known ones."""

import pytest

from apps.api.services.enrichment_scoring import (
    ProviderAnswers,
    Rate,
    names_contradict,
    score,
    wilson,
)

FIELDS = ("job_title", "company_name")


def test_interval_matches_a_hand_computed_one():
    # 24 of 30: middle 0.86402/1.12805, half width 0.15680/1.12805.
    low, high = wilson(24, 30)
    assert (round(low, 3), round(high, 3)) == (0.627, 0.905)
    assert wilson(0, 30)[0] == 0 and wilson(0, 30)[1] > 0.1
    assert wilson(30, 30)[1] == pytest.approx(1) and wilson(30, 30)[0] < 0.9


@pytest.mark.parametrize("min_sample", [0, 1, 30])
def test_n29_prints_no_rate(min_sample):
    assert Rate(29, 29).report(min_sample) == {
        "n": 29,
        "rate": None,
        "note": "not enough data (n=29)",
    }
    assert Rate(24, 30).report(min_sample)["rate"] == 0.8
    assert Rate(24, 30).report(31)["rate"] is None


@pytest.mark.parametrize(
    "known,returned,expected",
    [
        ("Jane Doe", "Jane Doe", False),
        ("Jane Doe", "DOE, Jane", False),
        ("Jane Doe", "J. Doe", False),
        ("Jane Doe", "Jane Q. Doe", False),
        ("Jane Doe", "Jane", False),
        ("Đặng Văn Án", "Dang Van An", False),
        ("Jane Doe", "John Doe", True),
        ("Jane Doe", "Jane Smith", True),
        ("Jane Doe", "Bob Stone", True),
        ("Robert Doe", "Bob Doe", True),  # nicknames count against the provider
        ("Jane Doe", None, None),
        ("", "Jane Doe", None),
        ("Jane Doe", "--", None),
    ],
)
def test_names(known, returned, expected):
    assert names_contradict(known, returned) is expected
    assert names_contradict(returned, known) is expected


def test_each_rate_has_its_own_denominator():
    truth = {
        "a": {"full_name": "Jane Doe", "job_title": "CEO", "company_name": "Acme"},
        "b": {"full_name": "Bob Stone", "job_title": "CTO", "company_name": "Globex"},
        "c": {"full_name": "Cy Low", "job_title": "CFO"},
        "d": {"job_title": "COO"},
    }
    one = ProviderAnswers(
        fields=FIELDS,
        rows={
            "a": {"full_name": "Jane Doe", "job_title": "ceo", "company_name": "Acme Inc."},
            # Another person: counted apart from coverage, where it is still an answer.
            "b": {"full_name": "Ann Field", "job_title": "Chef"},
            "c": {},
            # "d" was never asked, for example because the cap was reached.
        },
        unavailable=1,
    )
    two = ProviderAnswers(
        fields=("company_name",),
        rows={"a": {"company_name": "Initech"}, "b": {"company_name": "Globex"}, "c": {}, "d": {}},
    )
    result = score(truth, {"one": one, "two": two})
    got = result["providers"]["one"]
    assert (got["asked"], got["unavailable"]) == (3, 1)
    assert got["wrong_person"] == Rate(1, 2)
    assert got["fields"] == {
        "job_title": {"coverage": Rate(2, 3), "precision": Rate(1, 2)},
        "company_name": {"coverage": Rate(1, 2), "precision": Rate(1, 1)},
    }
    # A field the source cannot return is left out, not scored 0%.
    assert set(result["providers"]["two"]["fields"]) == {"company_name"}
    # Only one of them answered with a job title, so there is nothing to compare.
    assert result["conflicts"] == {"company_name": Rate(1, 1)}


def test_one_provider_has_no_conflict_rate():
    assert score({"a": {}}, {"one": ProviderAnswers(fields=FIELDS)})["conflicts"] == {}
