import pytest

from apps.api.services.enrichment_evidence import _clean, has_conflict
from apps.api.services.identity_rule import same_identity
from apps.api.services.provider_mapping import number, storable, text

JANE = ("jane@acme.example", "Jane Doe")


@pytest.mark.parametrize(
    ("before", "after", "same"),
    [
        (JANE, ("JANE@acme.example ", "jane  DOE"), True),
        (JANE, ("jane@acme.example", None), True),  # says nothing about the name
        (("jane@acme.example", None), JANE, True),
        ((None, None), JANE, True),
        ((None, "Jane Doe"), JANE, True),
        (("a@x.example", "Nguyễn Anh"), ("a@x.example", "Nguye\u0302\u0303n Anh"), True),
        (("a@x.example", "STRASSE"), ("a@x.example", "Straße"), True),
        # No guessing, in either direction.
        (JANE, ("jane@acme.example", "Janet Doe"), False),
        (JANE, ("jane@acme.example", "Dr Jane Doe"), False),
        (JANE, ("jane.doe@acme.example", "Jane Doe"), False),
        (JANE, (None, "Jane Doe"), False),
        (("a@x.example", "José"), ("a@x.example", "Jose"), False),
        (("a@x.example", "王伟"), ("a@x.example", "王芳"), False),
        (("a@x.example", "Trần Tú"), ("a@x.example", "Trần Tư"), False),
    ],
)
def test_same_identity(before, after, same):
    assert same_identity(before, after) is same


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
