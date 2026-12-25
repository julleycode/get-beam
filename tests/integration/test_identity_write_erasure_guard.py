"""Identity-WRITE erasure guards — the non-resolver front doors (needs Postgres).

Precondition: `docker compose -f infra/docker-compose.yml up -d postgres redis`.

The resolver's own write-boundary guard (`_upsert_beam_identity`) does not cover
the two paths that create an `IdentifiedVisitor` straight from operator-supplied
data. Without these guards a completed platform-wide erasure is undone by
retyping one email into the dashboard, or by re-uploading one CSV row.

- T-W1  the dashboard Identify button refuses an erased address
- T-W2  it refuses on the overwrite branch too (existing IdentifiedVisitor row)
- T-W3  the refusal is not an existence oracle (same shape as a plain reject)
- T-W4  a non-erased address is still identified normally (guard is a no-op)
- T-W5  the guard fails CLOSED when the suppression lookup raises
- T-W6  the kill-switch really disables the guard
- T-W7  the CSV importer skips an erased row without aborting the upload
- T-W8  the importer's reject reason leaks nothing about erasure
- T-W9  a provider match on an erased person is dropped, name included
- T-W10 the resolver guard fails closed, and a clean match still saves
"""

import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apps.api.dependencies import get_current_user
from apps.api.main import app
from apps.api.models.site import Site
from apps.api.models.suppression import SuppressionEntry
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services.pii_crypto import email_hash

pytestmark = pytest.mark.integration

SITE = "site_write_guard"
ERASED = "gone.forever@example.com"
CLEAN = "still.here@example.com"


@pytest_asyncio.fixture
async def sessions(test_engine):
    return async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def seeded(sessions):
    """Site + two visitors + an `erased` tombstone on ERASED only.

    Split out from `client` so the importer tests, which call the service
    directly and never touch HTTP, still get the tombstone they are asserting
    against — without it they would pass vacuously.
    """
    user_id = uuid.uuid4()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    async with sessions() as s:
        s.add(
            Site(
                site_id=SITE,
                user_id=user_id,
                name="Guard Site",
                url="https://guard.example.com",
            )
        )
        for vid in ("v-fresh", "v-existing"):
            s.add(
                Visitor(
                    site_id=SITE,
                    visitor_id=vid,
                    fingerprint=f"fp_{vid}",
                    first_seen=now,
                    last_seen=now,
                    identity_status="anonymous",
                )
            )
        # v-existing already carries an identity — exercises the overwrite branch.
        s.add(
            IdentifiedVisitor(site_id=SITE, visitor_id="v-existing", email=CLEAN)
        )
        # The tombstone the erasure sweep writes.
        for scope in ("erased", "do_not_process"):
            s.add(SuppressionEntry(email_hash=email_hash(ERASED), scope=scope))
        await s.commit()
    return user_id


@pytest_asyncio.fixture
async def client(test_client, seeded):
    app.dependency_overrides[get_current_user] = lambda: User(
        id=seeded, email="op@getbeam.fyi"
    )
    yield test_client
    app.dependency_overrides.pop(get_current_user, None)


def _identify(client, visitor_id: str, email: str):
    return client.post(
        f"/api/v1/visitors/{SITE}/{visitor_id}/identify",
        json={"email": email, "full_name": "Someone"},
    )


# ───────────────────────── dashboard Identify button ─────────────────────────


@pytest.mark.asyncio
async def test_t_w1_identify_refuses_an_erased_address(client, sessions):
    resp = await _identify(client, "v-fresh", ERASED)

    assert resp.status_code == 422
    async with sessions() as s:
        row = (
            await s.execute(
                select(IdentifiedVisitor).where(
                    IdentifiedVisitor.site_id == SITE,
                    IdentifiedVisitor.visitor_id == "v-fresh",
                )
            )
        ).scalar_one_or_none()
    assert row is None, "an erased person was resurrected by the Identify button"


@pytest.mark.asyncio
async def test_t_w2_refuses_on_the_overwrite_branch_too(client, sessions):
    """The `if identified:` branch reassigns .email — same hazard, one guard."""
    resp = await _identify(client, "v-existing", ERASED)

    assert resp.status_code == 422
    async with sessions() as s:
        row = (
            await s.execute(
                select(IdentifiedVisitor).where(
                    IdentifiedVisitor.site_id == SITE,
                    IdentifiedVisitor.visitor_id == "v-existing",
                )
            )
        ).scalar_one()
    assert row.email == CLEAN, "the overwrite branch wrote an erased address"


@pytest.mark.asyncio
async def test_t_w3_refusal_is_not_an_existence_oracle(client):
    """422 + generic copy: the site owner must not learn WHY it was refused."""
    resp = await _identify(client, "v-fresh", ERASED)

    assert resp.status_code == 422
    assert resp.status_code not in (403, 404, 409)
    body = str(resp.json()).lower()
    for leak in ("eras", "suppress", "opted out", "do_not", "forgotten", "gdpr"):
        assert leak not in body, f"refusal leaked {leak!r}"


@pytest.mark.asyncio
async def test_t_w4_a_clean_address_is_still_identified(client, sessions):
    resp = await _identify(client, "v-fresh", CLEAN)

    assert resp.status_code == 200
    async with sessions() as s:
        row = (
            await s.execute(
                select(IdentifiedVisitor).where(
                    IdentifiedVisitor.visitor_id == "v-fresh"
                )
            )
        ).scalar_one()
    assert row.email == CLEAN


@pytest.mark.asyncio
async def test_t_w5_guard_fails_closed_when_the_lookup_raises(client, monkeypatch):
    """Cannot prove the person was NOT erased => refuse, never wave through."""
    import apps.api.services.suppression as sup

    async def _boom(*a, **kw):
        raise RuntimeError("suppression backend down")

    monkeypatch.setattr(sup, "is_email_suppressed_any", _boom)

    resp = await _identify(client, "v-fresh", CLEAN)  # a CLEAN address

    assert resp.status_code == 422, "guard failed OPEN on a lookup error"


@pytest.mark.asyncio
async def test_t_w6_kill_switch_disables_the_guard(client, monkeypatch):
    from apps.api.config import settings

    monkeypatch.setattr(settings, "identity_write_erasure_guard_enabled", False)

    resp = await _identify(client, "v-fresh", ERASED)

    assert resp.status_code == 200, "the kill-switch did not disable the guard"


# ───────────────────────────── CSV importer ─────────────────────────────


@pytest.mark.asyncio
async def test_t_w7_importer_skips_an_erased_row_without_aborting(seeded, sessions):
    from apps.api.services.contact_importer import import_contacts

    csv = (
        b"email,name\n"
        + ERASED.encode()
        + b",Gone\n"
        + b"fresh.one@example.com,Fresh\n"
    )
    async with sessions() as s:
        result = await import_contacts(s, site_id=SITE, raw=csv)

    assert result["imported"] == 1, "one suppressed row aborted the whole upload"
    async with sessions() as s:
        rows = (
            await s.execute(
                select(IdentifiedVisitor.email).where(
                    IdentifiedVisitor.site_id == SITE
                )
            )
        ).scalars().all()
    assert ERASED not in rows


@pytest.mark.asyncio
async def test_t_w8_importer_reject_reason_leaks_nothing(seeded, sessions):
    from apps.api.services.contact_importer import import_contacts

    csv = b"email,name\n" + ERASED.encode() + b",Gone\n"
    async with sessions() as s:
        result = await import_contacts(s, site_id=SITE, raw=csv)

    blob = str(result["rejected_rows"]).lower()
    for leak in ("eras", "suppress", "opted out", "do_not"):
        assert leak not in blob, f"reject reason leaked {leak!r}"


# ───────────────────────── provider waterfall ─────────────────────────


async def _provider_match(sessions, email: str) -> tuple[object, list]:
    from apps.api.services.identity_resolver import IdentityResolver

    async with sessions() as s:
        visitor = (
            await s.execute(select(Visitor).where(Visitor.visitor_id == "v-fresh"))
        ).scalar_one()
        out = await IdentityResolver(s, redis_client=None)._save_identified(
            visitor, {"email": email, "full_name": "Still Here"}, "rb2b"
        )
    async with sessions() as s:
        rows = (
            await s.execute(
                select(IdentifiedVisitor).where(IdentifiedVisitor.visitor_id == "v-fresh")
            )
        ).scalars().all()
    return out, list(rows)


@pytest.fixture
def _valid_email(monkeypatch):
    async def _ok(_email):
        return True, None

    monkeypatch.setattr("apps.api.services.email_validator.validate_email", _ok)
    monkeypatch.setattr(
        "apps.api.services.identity_resolver.name_email_consistent", lambda *_: True
    )


@pytest.mark.asyncio
async def test_t_w9_provider_match_on_an_erased_person_is_dropped(
    seeded, sessions, _valid_email
):
    out, rows = await _provider_match(sessions, ERASED.upper())
    assert out is None and rows == []


@pytest.mark.asyncio
async def test_t_w10_resolver_guard_fails_closed_and_passes_clean(
    seeded, sessions, _valid_email, monkeypatch
):
    async def _boom(*_a, **_k):
        raise RuntimeError("db down")

    with monkeypatch.context() as m:
        m.setattr("apps.api.services.suppression.is_email_suppressed_any", _boom)
        out, rows = await _provider_match(sessions, "new.person@example.com")
        assert out is None and rows == []
    out, rows = await _provider_match(sessions, "new.person@example.com")
    assert out is not None and rows[0].email == "new.person@example.com"
