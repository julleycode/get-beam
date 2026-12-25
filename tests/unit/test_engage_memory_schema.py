"""Structural guarantees of engage Phase 2: no third-party text, one writer, one key."""

import ast
import pathlib

import pytest

import apps.api.main  # noqa: F401 — registers every ORM model
from apps.api.config import Settings
from apps.api.models.engage_benchmark import EngageBenchmark
from apps.api.models.engage_contact_memory import EngageContactMemory
from apps.api.models.erasure_request import ERASURE_TARGETS
from apps.api.models.social_account import Platform
from apps.api.services import engage_memory
from apps.api.services.engage_memory import ERASABLE_PLATFORM, contact_key

pytestmark = pytest.mark.unit

API = pathlib.Path(engage_memory.__file__).resolve().parents[1]


def test_engage_memory_schema_has_no_third_party_body_field():
    """An exact list: any new column has to be argued for here first."""
    assert set(EngageContactMemory.__table__.columns.keys()) == {
        "id",
        "site_id",
        "platform",
        "author_bidx",
        "handle_ciphertext",
        "email_bidx",
        "fact_kind",
        "fact_count",
        "last_observed_at",
        "created_at",
        "updated_at",
    }


def test_engage_tables_are_erasure_targets():
    """Membership only. Real deletion is proven in test_engage_memory_privacy.py."""
    assert {"engage_contact_memory", "engage_outcomes"} <= set(ERASURE_TARGETS)


def test_cross_tenant_payload_contains_no_pii_fields():
    assert set(EngageBenchmark.__table__.columns.keys()) == {
        "id",
        "category_normalized",
        "strategy",
        "period",
        "sends",
        "replies",
        "contacts",
        "positive_contacts",
        "contributing_site_count",
        "created_at",
        "updated_at",
    }
    assert not EngageBenchmark.__table__.foreign_keys


def _files_naming(name: str) -> set[str]:
    return {
        str(path.relative_to(API))
        for path in API.rglob("*.py")
        if "migrations" not in path.parts
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if (isinstance(node, ast.Name) and node.id == name)
        or (isinstance(node, ast.Attribute) and node.attr == name)
    }


def test_record_engage_outcome_is_the_only_memory_writer():
    assert _files_naming("EngageContactMemory") == {
        "services/engage_memory.py",
        "services/graph_erasure.py",  # reads keys and deletes
    }
    assert "pg_insert(EngageContactMemory)" not in (
        API / "services/graph_erasure.py"
    ).read_text(encoding="utf-8")


def test_only_the_shared_helper_derives_contact_keys():
    assert _files_naming("blind_index") == {"services/engage_memory.py"}


@pytest.mark.parametrize(
    "stored", ["JaneDoe", "@janedoe", " janedoe ", "@JANEDOE"]
)
def test_write_and_enqueue_derivations_agree(stored):
    """The write side sees Post.author_username, the enqueue side twitter_handle."""
    key = contact_key(Platform.twitter, "janedoe")
    assert key and len(key) == 64
    assert contact_key(ERASABLE_PLATFORM, stored) == key


def test_unerasable_contacts_get_no_key():
    assert contact_key(Platform.linkedin, "janedoe") is None
    assert contact_key(Platform.twitter, " @ ") is None
    assert contact_key(Platform.twitter, None) is None


def test_every_engage_flag_ships_off():
    for flag in (
        "engage_outcome_learning_enabled",
        "engage_memory_enabled",
        "engage_benchmark_enabled",
    ):
        assert Settings.model_fields[flag].default is False
