import pytest

from apps.api.services.enrichment_evidence import _clean, has_conflict
from apps.api.services.person_change import same_person
from apps.api.services.provider_mapping import number, storable, text

JANE = ("jane@acme.example", "Jane Doe")


@pytest.mark.parametrize(
    ("old", "new", "same"),
    [
        (JANE, ("JANE@acme.example ", None), True),
        (JANE, ("jane@acme.example", "Bob Ray"), True),  # a corrected name
        (JANE, ("jd@new.example", "jane  DOE"), True),
        (JANE, ("jd@new.example", "Jane Q. Doe"), True),
        (("j@a.example", "José Núñez"), ("j@b.example", "Jose Nunez"), True),
        (JANE, ("jane.doe@new.example", None), True),
        (JANE, ("doejane2@new.example", None), True),
        (("jane.doe@a.example", None), ("jane.doe@b.example", None), True),
        (JANE, ("bob@acme.example", None), False),
        (JANE, ("jane@new.example", None), False),  # another Jane
        (JANE, ("jane.doe@new.example", "Bob Ray"), False),
        (JANE, ("jane.roe@new.example", "Jane Roe"), False),
        (("j@a.example", "Jane"), ("k@b.example", "Jane"), False),
        (("info@a.example", None), ("info@b.example", None), False),
        (("j@a.example", "Al Li"), ("alice@b.example", None), False),
        (("j@a.example", "Al Li"), ("natalia.lima@b.example", None), False),
        ((None, None), (None, None), False),
    ],
)
def test_same_person(old, new, same):
    assert same_person(*old, *new) is same
    assert same_person(*new, *old) is same


def test_text_postgres_would_refuse():
    assert text(" C\x00EO\ud800 ") == "CEO"
    assert text("\x00") is None
    assert storable({"a\x00": ["b\x00", {"c": "\udfff"}], "n": 1}) == {"a": ["b", {"c": ""}], "n": 1}
    assert storable("fine \U0001f600") == "fine \U0001f600"


@pytest.mark.parametrize("value", [float("inf"), float("nan"), 10**400, -1, True, "12"])
def test_numbers_that_are_none(value):
    assert number(value) is None
    assert _clean("company_headcount", value) is None


def test_ordinary_numbers_stay():
    assert (number(0), number(12.5)) == (0, 12.5)
    assert has_conflict("company_name", ["Acme", "Globex"])
