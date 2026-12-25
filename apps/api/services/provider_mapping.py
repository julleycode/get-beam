"""Turn PDL and Apollo answers into Beam's enrichment fields. Pure functions.

Beam has not seen a live answer with these fields on its own plan, and the vendors'
documentation pages could not be opened when this was written (25-12-26). So every
value is type-checked, a missing or odd one is left out, and the flags that show
these fields stay off until one real answer has been checked.

"SDK" is PDL's TypeScript SDK 14.8.0 type declarations. "excerpt" is a search
excerpt of the vendor's page, not the page. "unverified" means neither has it.

| Beam field                | PDL person field (all SDK)       | Apollo person field                          |
|---------------------------|----------------------------------|----------------------------------------------|
| linkedin_headline         | headline                         | headline (unverified)                        |
| company_headcount         | job_company_employee_count       | organization.estimated_num_employees (excerpt) |
| company_revenue_range     | job_company_inferred_revenue     | organization.annual_revenue (unverified name) |
| company_funding_total_usd | job_company_total_funding_raised | organization.total_funding (unverified name) |
| company_funding_stage     | -                                | organization.latest_funding_stage (unverified) |
| company_technologies      | -                                | organization.technology_names (excerpt)      |
| phone                     | mobile_phone, phone_numbers      | never read                                   |

PDL company lookup (all SDK): employee_count, inferred_revenue, total_funding_raised,
latest_funding_stage, last_funding_date, technologies_used[].name.

PDL sends true instead of a phone number on some plans. Apollo returns a person's
number only for a paid reveal, which Beam never asks for, and lists a company's
switchboard in the same place, so its numbers are not read at all.
"""

import re
from typing import Any

# Where an answer kept encrypted phone numbers. Never holds a readable number: the
# same dict reaches the cache and the job-change check.
PHONES_KEY = "_phones_enc"

_PHONE_SEPARATORS = re.compile(r"[\s().\-]")
_PHONE = re.compile(r"\+?\d{7,15}")


# Postgres refuses these two in text and JSON; one of them loses the whole write.
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")
# Far above any headcount or funding total. Also rules out infinity and NaN.
_MAX_NUMBER = 10**15


def storable(value: Any) -> Any:
    """The same value, nested ones included, without characters Postgres refuses."""
    if isinstance(value, str):
        return _UNSTORABLE.sub("", value)
    if isinstance(value, list):
        return [storable(item) for item in value]
    if isinstance(value, dict):
        return {storable(key): storable(item) for key, item in value.items()}
    return value


def text(value: Any) -> str | None:
    return storable(value).strip() or None if isinstance(value, str) else None


def number(value: Any) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if 0 <= value <= _MAX_NUMBER else None


def _names(value: Any, key: str | None = None) -> list[str] | None:
    if not isinstance(value, list):
        return None
    if key:
        value = [item.get(key) for item in value if isinstance(item, dict)]
    return list(dict.fromkeys(name for item in value if (name := text(item)))) or None


def _present(fields: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in fields.items() if value is not None}


def record_or_empty(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def handle_from_url(value: Any) -> str | None:
    return (text(value) or "").rstrip("/").rsplit("/", 1)[-1] or None


def pdl_person_extras(person: dict) -> dict[str, Any]:
    return _present(
        {
            "linkedin_headline": text(person.get("headline")),
            "company_headcount": number(person.get("job_company_employee_count")),
            "company_revenue_range": text(person.get("job_company_inferred_revenue")),
            "company_funding_total_usd": number(person.get("job_company_total_funding_raised")),
        }
    )


def pdl_company_facts(company: dict) -> dict[str, Any]:
    return _present(
        {
            "company_headcount": number(company.get("employee_count")),
            "company_revenue_range": text(company.get("inferred_revenue")),
            "company_funding_total_usd": number(company.get("total_funding_raised")),
            "company_funding_stage": text(company.get("latest_funding_stage")),
            "company_last_funding_date": text(company.get("last_funding_date")),
            "company_technologies": _names(company.get("technologies_used"), "name"),
        }
    )


def apollo_person_extras(person: dict) -> dict[str, Any]:
    org = record_or_empty(person.get("organization"))
    return _present(
        {
            "linkedin_headline": text(person.get("headline")),
            "company_headcount": number(org.get("estimated_num_employees")),
            "company_revenue_range": _estimated_revenue(org.get("annual_revenue")),
            "company_funding_total_usd": number(org.get("total_funding")),
            "company_funding_stage": text(org.get("latest_funding_stage")),
            "company_technologies": _names(org.get("technology_names")),
        }
    )


def _estimated_revenue(value: Any) -> str | None:
    """Apollo gives one estimated figure. Say so, and do not make it a range."""
    amount = number(value)
    shown = f"${amount:,.0f}" if amount else text(value)
    return f"{shown} (estimated)" if shown else None


def pdl_phones(person: dict) -> list[str]:
    """Usable numbers, the mobile first."""
    listed = person.get("phone_numbers")
    candidates = [person.get("mobile_phone"), *(listed if isinstance(listed, list) else [])]
    return list(dict.fromkeys(phone for c in candidates if (phone := clean_phone(c))))


def clean_phone(value: Any) -> str | None:
    """Digits with an optional leading plus, 7 to 15 of them."""
    if not isinstance(value, str):
        return None
    phone = _PHONE_SEPARATORS.sub("", value)
    return phone if _PHONE.fullmatch(phone) else None
