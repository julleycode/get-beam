"""Structural privacy gates for engage memory + benchmarks (Phase 2: AC-5/6/7/10)."""

import ast
import re
from pathlib import Path

import pytest
from sqlalchemy import String, Text

import apps.api.main  # noqa: F401 — registers every ORM model
from apps.api.models.engage_benchmark import EngageBenchmark
from apps.api.models.engage_contact_memory import FACT_KINDS, EngageContactMemory
from apps.api.models.engage_outcome import EngageOutcome
from apps.api.models.erasure_request import ERASURE_TARGETS
from apps.api.models.social_account import Platform
from apps.api.services import engage_memory, graph_erasure
from apps.api.services.pii_crypto import blind_index, email_hash, normalize_email

pytestmark = pytest.mark.unit

_API = Path(__file__).resolve().parents[2] / "apps" / "api"
_THIRD_PARTY_TEXT = {"body", "text", "content", "bio", "snippet", "message", "quote"}


@pytest.mark.parametrize("model", [EngageContactMemory, EngageOutcome])
def test_engage_memory_schema_has_no_third_party_body_field(model):
    for column in model.__table__.columns:
        if isinstance(column.type, String):  # Text subclasses String
            assert not _THIRD_PARTY_TEXT & set(column.name.split("_")), column.name
        if isinstance(column.type, Text):
            assert column.name.endswith("_ciphertext"), (
                f"{column.name} is free text — only ciphertext may be unbounded"
            )


def test_memory_has_no_plaintext_handle_and_a_closed_fact_vocabulary():
    columns = EngageContactMemory.__table__.columns.keys()
    assert "handle" not in columns and "author_username" not in columns
    checks = " ".join(
        str(c.sqltext)
        for c in EngageContactMemory.__table__.constraints
        if hasattr(c, "sqltext")
    )
    assert FACT_KINDS and all(kind in checks for kind in FACT_KINDS)


def test_erasure_targets_includes_engage_memory():
    """Necessary, NOT sufficient: tuple membership only. Actual deletion is proved
    by tests/integration/test_engage_memory_privacy.py."""
    assert {"engage_contact_memory", "engage_outcomes"} <= set(ERASURE_TARGETS)


def test_blind_index_helper_agrees_with_email_hash_on_normalized_input():
    raw = "  Jane.Doe@Example.COM "
    assert blind_index(normalize_email(raw)) == email_hash(raw)
    assert blind_index(raw) != email_hash(raw), "blind_index must not normalize"


def test_cross_tenant_payload_contains_no_pii_fields():
    """An exact allow-list: any new column must be reviewed here first."""
    assert set(EngageBenchmark.__table__.columns.keys()) == {
        "id",
        "category_normalized",
        "strategy",
        "period",
        "period_start",
        "period_end",
        "sends",
        "sample_contacts",
        "positive_contacts",
        "contributing_site_count",
        "created_at",
        "updated_at",
    }
    assert not EngageBenchmark.__table__.foreign_keys


def test_write_and_enqueue_derivations_agree():
    """Both sides must be the SAME function object, not two that agree today."""
    assert graph_erasure.derive_author_bidx is engage_memory.derive_author_bidx
    assert graph_erasure.ERASABLE_PLATFORM is engage_memory.ERASABLE_PLATFORM

    written = engage_memory.derive_author_bidx(Platform.twitter, "JDoe")
    assert written == blind_index("twitter:jdoe")
    for form in ("@jdoe", " jdoe ", "@JDOE"):
        assert (
            graph_erasure.derive_author_bidx(graph_erasure.ERASABLE_PLATFORM, form)
            == written
        )


@pytest.mark.parametrize(
    "platform,handle",
    [
        (Platform.linkedin, "jdoe"),
        (Platform.instagram, "jdoe"),
        (None, "jdoe"),
        (Platform.twitter, None),
        (Platform.twitter, " @ "),
    ],
)
def test_no_key_is_minted_for_a_contact_that_could_not_be_erased(platform, handle):
    assert engage_memory.derive_author_bidx(platform, handle) is None


def _writers(model_name: str) -> set[str]:
    """Modules that construct `model_name` or pass it to an insert()."""
    found = set()
    for path in _API.rglob("*.py"):
        if "migrations" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            takes_model = any(getattr(a, "id", "") == model_name for a in node.args)
            if name == model_name or ("insert" in name and takes_model):
                found.add(path.name)
    return found


def test_choke_point_is_the_only_writer():
    assert _writers("EngageContactMemory") == {"engage_memory.py"}


def test_every_outcome_producer_goes_through_the_choke_point():
    """A producer calling record_outcome directly would silently lose the contact."""
    callers = set()
    for path in _API.rglob("*.py"):
        if re.search(r"(?<!def )\brecord_outcome\(", path.read_text()):
            callers.add(path.name)
    assert callers == {"engage_memory.py"}
