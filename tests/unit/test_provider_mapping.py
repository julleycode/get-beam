"""Provider answers become fields, or nothing: never a crash and never a guess."""

import pytest

from apps.api.services import provider_mapping as pm
from apps.api.services.log_redaction import redact

ODD_VALUES = [True, False, None, 0, -1, "", "  ", [], {}, [None], [True], {"name": "x"}, [[1]]]


def test_pdl_person():
    assert pm.pdl_person_extras(
        {
            "headline": " Builds things ",
            "job_company_employee_count": 120,
            "job_company_inferred_revenue": "$10M-$25M",
            "job_company_total_funding_raised": 5_000_000,
        }
    ) == {
        "linkedin_headline": "Builds things",
        "company_headcount": 120,
        "company_revenue_range": "$10M-$25M",
        "company_funding_total_usd": 5_000_000,
    }


def test_pdl_company():
    assert pm.pdl_company_facts(
        {
            "employee_count": 120,
            "inferred_revenue": "$10M-$25M",
            "total_funding_raised": 5_000_000,
            "latest_funding_stage": "series_a",
            "last_funding_date": "2024-05-01",
            "technologies_used": [{"name": "react"}, {"name": "react"}, {"name": True}, "vue"],
        }
    ) == {
        "company_headcount": 120,
        "company_revenue_range": "$10M-$25M",
        "company_funding_total_usd": 5_000_000,
        "company_funding_stage": "series_a",
        "company_last_funding_date": "2024-05-01",
        "company_technologies": ["react"],
    }


def test_apollo_person_labels_revenue_as_an_estimate():
    extras = pm.apollo_person_extras(
        {
            "headline": "Founder",
            "phone_numbers": [{"sanitized_number": "+12025550123"}],
            "organization": {
                "estimated_num_employees": 40,
                "annual_revenue": 12_000_000,
                "total_funding": 0,
                "latest_funding_stage": "Seed",
                "technology_names": ["React", "", 3],
                "phone": "+12025550199",
            },
        }
    )
    assert extras == {
        "linkedin_headline": "Founder",
        "company_headcount": 40,
        "company_revenue_range": "$12,000,000 (estimated)",
        "company_funding_total_usd": 0,
        "company_funding_stage": "Seed",
        "company_technologies": ["React"],
    }


@pytest.mark.parametrize("odd", ODD_VALUES)
def test_odd_values_never_crash_or_become_text(odd):
    keys = (
        "headline job_company_employee_count job_company_inferred_revenue mobile_phone "
        "job_company_total_funding_raised employee_count inferred_revenue phone_numbers "
        "total_funding_raised latest_funding_stage last_funding_date technologies_used "
        "estimated_num_employees annual_revenue total_funding technology_names"
    ).split()
    answer = dict.fromkeys(keys, odd)
    found = [
        pm.pdl_person_extras(answer),
        pm.pdl_company_facts(answer),
        pm.apollo_person_extras({**answer, "organization": answer}),
        pm.apollo_person_extras({"organization": odd}),
    ]
    for fields in found:
        # Zero is a real count. Everything else here says nothing.
        assert all(value == 0 and value is not False for value in fields.values())
    assert pm.pdl_phones(answer) == []


@pytest.mark.parametrize(
    "raw,phone",
    [
        ("+1 (202) 555-0123", "+12025550123"),
        ("202.555.0123", "2025550123"),
        ("+123456", None),
        ("1" * 16, None),
        ("call me", None),
        ("+12025550123 ext 4", None),
        (True, None),
        (12025550123, None),
    ],
)
def test_phone_format(raw, phone):
    assert pm.clean_phone(raw) == phone


def test_mobile_comes_first_and_repeats_are_dropped():
    assert pm.pdl_phones(
        {
            "mobile_phone": "+12025550123",
            "phone_numbers": ["+12025550100", True, "+1 202 555 0123"],
        }
    ) == ["+12025550123", "+12025550100"]
    assert pm.pdl_phones({"mobile_phone": True, "phone_numbers": True}) == []


def test_captured_bodies_hide_phone_numbers():
    body = {
        "phone": "+12025550123",
        "enrichment_evidence": {"phone": {"sources": [{"value": "+12025550123"}]}},
        "job_title": "CEO",
    }
    hidden = redact(body)
    assert "2025550123" not in str(hidden)
    assert hidden["job_title"] == "CEO"
