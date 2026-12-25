"""Score provider answers against known answers. Pure: no network, no database.

Four rates, each with its own denominator:

- coverage: answered / asked rows with a known answer
- precision: correct / answered rows with a known answer
- wrong person: rows whose returned name contradicts the known one / rows with both
- conflict: rows where providers disagree / rows with two or more answers

A rate on few rows is a guess, so below the minimum sample no rate is reported at
all, not even in JSON.
"""

import math
import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass, field as dataclass_field
from typing import Any

from apps.api.services.enrichment_evidence import EVIDENCE_FIELDS, has_conflict, values_agree

MIN_SAMPLE = 30
_Z = 1.959964  # 95%

# Technologies and funding dates have no fair equality, and phones are not measured.
SCORED_FIELDS = tuple(
    f
    for f in EVIDENCE_FIELDS
    if f not in ("company_technologies", "company_last_funding_date", "phone")
)

Row = dict[str, Any]


@dataclass(frozen=True)
class Rate:
    hits: int
    n: int

    def report(self, min_sample: int = MIN_SAMPLE) -> dict[str, Any]:
        # The floor can be raised, never lowered.
        if self.n < max(min_sample, MIN_SAMPLE):
            return {"n": self.n, "rate": None, "note": f"not enough data (n={self.n})"}
        low, high = wilson(self.hits, self.n)
        return {
            "n": self.n,
            "rate": round(self.hits / self.n, 4),
            "low": round(low, 4),
            "high": round(high, 4),
        }


@dataclass
class ProviderAnswers:
    """``rows`` maps each address asked to the answer, ``{}`` when nobody was found.

    ``fields`` are the fields this source can return at all: a field it cannot return
    is left out of the report instead of counting as 0%. Lookups that failed are in
    ``unavailable`` and in no rate.
    """

    fields: Collection[str]
    rows: dict[str, Row] = dataclass_field(default_factory=dict)
    unavailable: int = 0


def wilson(hits: int, n: int) -> tuple[float, float]:
    """95% interval that stays honest near 0% and 100%."""
    p, z2 = hits / n, _Z * _Z
    middle = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = _Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return max(0.0, middle - half), min(1.0, middle + half)


def _name_tokens(name: Any) -> set[str]:
    plain = unicodedata.normalize("NFKD", str(name or "").casefold().replace("đ", "d"))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    tokens = set(re.findall(r"\w+", plain))
    full = {t for t in tokens if len(t) > 1}
    # A middle initial says nothing once there are two whole names.
    return full if len(full) >= 2 else tokens


def names_contradict(known: Any, returned: Any) -> bool | None:
    """None when either name is missing.

    Same person: every part of the shorter name is in the longer one, where a single
    letter matches a part it starts. Nicknames therefore count as another person.
    """
    a, b = _name_tokens(known), _name_tokens(returned)
    if not a or not b:
        return None
    short, long = sorted((a, b), key=len)
    return not all(
        any(x == y or (min(len(x), len(y)) == 1 and x[0] == y[0]) for y in long) for x in short
    )


def score(truth: dict[str, Row], answers: dict[str, ProviderAnswers]) -> dict[str, Any]:
    """Both arguments are keyed by address; the result holds only ``Rate``s and
    counts, never a value from a row."""
    providers = {}
    for provider, given in answers.items():
        asked = [(truth[email], row) for email, row in given.rows.items() if email in truth]
        fields = {}
        for name in SCORED_FIELDS:
            known = [(t[name], a.get(name)) for t, a in asked if t.get(name) is not None]
            if name not in given.fields or not known:
                continue
            answered = [(t, a) for t, a in known if a is not None]
            correct = sum(values_agree(name, t, a) for t, a in answered)
            fields[name] = {
                "coverage": Rate(len(answered), len(known)),
                "precision": Rate(correct, len(answered)),
            }
        names = [names_contradict(t.get("full_name"), a.get("full_name")) for t, a in asked]
        compared = [n for n in names if n is not None]
        providers[provider] = {
            "asked": len(asked),
            "unavailable": given.unavailable,
            "wrong_person": Rate(sum(compared), len(compared)),
            "fields": fields,
        }

    conflicts = {}
    for name in SCORED_FIELDS if len(answers) > 1 else ():
        disagreements = []
        for email in truth:
            found = [g.rows.get(email, {}).get(name) for g in answers.values()]
            found = [value for value in found if value is not None]
            if len(found) > 1:
                disagreements.append(has_conflict(name, found))
        if disagreements:
            conflicts[name] = Rate(sum(disagreements), len(disagreements))
    return {"providers": providers, "conflicts": conflicts}
