"""What each check may conclude about an address. DNS and Hunter are faked."""

import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import dns.exception
import dns.name
import dns.resolver
import httpx
import pytest
from structlog.testing import capture_logs

import apps.api.main  # noqa: F401  registers ORM mappers
from apps.api.config import settings
from apps.api.services import daily_cap
from apps.api.services import email_verifier as ev
from apps.api.services import email_verify_providers as providers

EMAIL = "ada@acme.example"
KEY = "secret-hunter-key"


class FakeRedis:
    def __init__(self):
        self.used = 0

    async def incr(self, key):
        self.used += 1
        return self.used

    async def expire(self, key, ttl):
        return True


@pytest.fixture
def world(monkeypatch):
    w = SimpleNamespace(
        redis=FakeRedis(), dns={"MX": ["mx.acme.example."]}, answers=[], requests=[], lookups=[]
    )
    for name, value in {
        "email_verification_enabled": True,
        "email_verify_provider_enabled": True,
        "email_verify_daily_cap": 50,
        "hunter_api_key": KEY,
        "mock_external_apis": False,
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(daily_cap, "get_redis", lambda: w.redis)

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(providers.asyncio, "sleep", no_wait)

    def resolve(domain, kind, **kw):
        w.lookups.append(kind)
        answer = w.dns.get(kind, dns.resolver.NoAnswer)
        if isinstance(answer, list):
            return [
                SimpleNamespace(exchange=dns.name.from_text(host)) if kind == "MX" else host
                for host in answer
            ]
        raise answer

    monkeypatch.setattr(dns.resolver, "resolve", resolve)

    def handler(request):
        w.requests.append(request)
        answer = w.answers.pop(0) if w.answers else httpx.Response(200, json=hunter("valid"))
        if isinstance(answer, Exception):
            raise answer
        return answer

    real = httpx.AsyncClient
    monkeypatch.setattr(
        providers.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler), **kw),
    )
    return w


def hunter(status, **verification):
    return {"data": {"status": status, "result": "undeliverable", "verification": verification}}


# ─────────────────────────── the address and its mail server ───────────────────────────


@pytest.mark.parametrize("email", ["ada", "@acme.example", "ada@", "ada b@acme.example", ""])
async def test_obviously_broken_is_invalid_and_free(world, email):
    check = await ev.verify_address(email)
    assert (check.status, check.reason) == ("invalid", "invalid_format")
    assert not world.requests and not world.lookups


@pytest.mark.parametrize("email", ["züri@acme.example", "ada@bücher.example", "a@[192.0.2.1]"])
async def test_unusual_address_is_unknown(world, email):
    check = await ev.verify_address(email)
    assert (check.status, check.reason) == ("unknown", "unusual_format")


async def test_disposable_domain_is_a_warning_not_invalid(world):
    check = await ev.verify_address("ada@yopmail.com")
    assert (check.status, check.reason) == ("unknown", "disposable_domain")
    assert not world.requests


@pytest.mark.parametrize(
    "records",
    [
        {"MX": ["mx.acme.example."]},
        {"MX": [".", "mx.acme.example."]},
        {"A": ["192.0.2.1"]},
        {"AAAA": ["2001:db8::1"]},
        {"A": dns.exception.Timeout(), "AAAA": ["2001:db8::1"]},
    ],
)
async def test_a_domain_that_takes_mail_is_not_enough_for_valid(world, monkeypatch, records):
    monkeypatch.setattr(settings, "email_verify_provider_enabled", False)
    world.dns = records
    check = await ev.verify_address(EMAIL)
    assert (check.status, check.reason) == ("unknown", "basic_checks_only")
    assert check.provider == "basic"
    assert check.mail_server == "found"


@pytest.mark.parametrize("records", [{}, {"MX": ["."]}, {"MX": dns.resolver.NXDOMAIN()}])
async def test_a_domain_that_cannot_take_mail_is_invalid(world, records):
    world.dns = records
    check = await ev.verify_address(EMAIL)
    assert (check.status, check.reason) == ("invalid", "no_mx_record")
    assert not world.requests


@pytest.mark.parametrize(
    "records",
    [
        {"MX": dns.exception.Timeout()},
        {"MX": dns.resolver.NoNameservers()},
        {"MX": OSError()},
        {"A": dns.exception.Timeout()},
        {"AAAA": dns.resolver.NoNameservers()},
    ],
)
async def test_dns_outage_is_unknown(world, monkeypatch, records):
    monkeypatch.setattr(settings, "email_verify_provider_enabled", False)
    world.dns = records
    check = await ev.verify_address(EMAIL)
    assert (check.status, check.reason) == ("unknown", "dns_unavailable")


async def test_a_broken_resolver_cannot_condemn_anyone(world, monkeypatch):
    monkeypatch.setattr(settings, "email_verify_provider_enabled", False)
    world.dns = {"MX": dns.resolver.NXDOMAIN()}
    assert await ev.resolver_works() is False
    check = await ev.verify_address(EMAIL, dns_trusted=False)
    assert (check.status, check.reason) == ("unknown", "dns_unavailable")


# ─────────────────────────── Hunter ───────────────────────────


@pytest.mark.parametrize(
    ("answer", "status", "reason"),
    [
        ("valid", "valid", None),
        ("invalid", "invalid", "provider_invalid"),
        ("accept_all", "catch_all", None),
        ("webmail", "unknown", "webmail_unconfirmed"),
        ("disposable", "unknown", "disposable_domain"),
        ("unknown", "unknown", "provider_unknown"),
        ("something_new", "unknown", "provider_unknown"),
        (None, "unknown", "provider_unknown"),
        (True, "unknown", "provider_unknown"),
    ],
)
async def test_hunter_status_mapping(world, answer, status, reason):
    world.answers = [httpx.Response(200, json=hunter(answer))]
    check = await ev.verify_address(EMAIL)
    assert (check.status, check.reason, check.provider) == (status, reason, "hunter")


async def test_the_deprecated_result_field_is_ignored(world):
    world.answers = [httpx.Response(200, json={"data": {"result": "undeliverable"}})]
    assert (await ev.verify_address(EMAIL)).status == "unknown"


@pytest.mark.parametrize(
    ("answers", "reason", "sent"),
    [
        ([httpx.Response(202)], "provider_pending", 1),
        ([httpx.Response(401)], "provider_unavailable", 1),
        ([httpx.Response(429)], "provider_unavailable", 1),
        ([httpx.Response(200, text="<html>")], "provider_unavailable", 1),
        ([httpx.Response(200, json=["x"])], "provider_unavailable", 1),
        ([httpx.Response(500), httpx.Response(500)], "provider_unavailable", 2),
        ([httpx.ReadTimeout("t"), httpx.ReadTimeout("t")], "provider_unavailable", 2),
    ],
)
async def test_provider_trouble_is_unknown(world, answers, reason, sent):
    world.answers = answers
    check = await ev.verify_address(EMAIL)
    assert (check.status, check.reason) == ("unknown", reason)
    assert len(world.requests) == sent
    assert world.redis.used == sent, "every request sent counts, 202 and retries included"


async def test_a_passing_glitch_is_retried(world):
    world.answers = [httpx.Response(503), httpx.Response(200, json=hunter("valid"))]
    assert (await ev.verify_address(EMAIL)).status == "valid"


@pytest.mark.parametrize("cap", [0, 1])
async def test_cap_spent_falls_back_to_basic(world, monkeypatch, cap):
    monkeypatch.setattr(settings, "email_verify_daily_cap", cap)
    checks = [await ev.verify_address(EMAIL) for _ in range(cap + 1)]
    assert (checks[-1].status, checks[-1].reason) == ("unknown", "basic_checks_only")
    assert len(world.requests) == cap


async def test_the_default_cap_spends_nothing():
    assert type(settings).model_fields["email_verify_daily_cap"].default == 0
    assert type(settings).model_fields["email_verification_enabled"].default is False
    assert type(settings).model_fields["email_verify_provider_enabled"].default is False


@pytest.mark.parametrize(
    ("name", "value"), [("email_verify_provider_enabled", False), ("hunter_api_key", "")]
)
async def test_without_provider_or_key_nothing_is_asked(world, monkeypatch, name, value):
    monkeypatch.setattr(settings, name, value)
    check = await ev.verify_address(EMAIL)
    assert (check.status, check.reason) == ("unknown", "basic_checks_only")
    assert not world.requests and world.redis.used == 0


async def test_redis_down_spends_nothing(world, monkeypatch):
    monkeypatch.setattr(daily_cap, "get_redis", lambda: (_ for _ in ()).throw(ConnectionError()))
    assert (await ev.verify_address(EMAIL)).reason == "basic_checks_only"
    assert not world.requests


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-01-05", datetime(2026, 1, 5, tzinfo=timezone.utc)),
        ("2026-01-05 10:30:00 UTC", datetime(2026, 1, 5, 10, 30, tzinfo=timezone.utc)),
        ("2026-01-05T10:30:00Z", datetime(2026, 1, 5, 10, 30, tzinfo=timezone.utc)),
        ("soon", None),
        (None, None),
        (5, None),
    ],
)
async def test_hunters_own_date_is_kept(world, raw, expected):
    world.answers = [httpx.Response(200, json=hunter("valid", date=raw))]
    before = datetime.now(timezone.utc)
    check = await ev.verify_address(EMAIL)
    if expected:
        assert check.checked_at == expected
    else:
        assert before <= check.checked_at <= datetime.now(timezone.utc)


async def test_a_future_date_is_not_believed(world):
    future = (datetime.now(timezone.utc) + timedelta(days=400)).date().isoformat()
    world.answers = [httpx.Response(200, json=hunter("invalid", date=future))]
    assert (await ev.verify_address(EMAIL)).checked_at <= datetime.now(timezone.utc)


async def test_nothing_personal_is_logged(world, caplog):
    caplog.set_level(logging.INFO)
    world.answers = [
        httpx.Response(200, json={"data": {"odd": EMAIL}}),
        httpx.ReadTimeout(f"https://api.hunter.io?email={EMAIL}&api_key={KEY}"),
        httpx.ReadTimeout("again"),
        httpx.Response(401, text=f"{EMAIL} {KEY}"),
    ]
    with capture_logs() as logs:
        for _ in range(3):
            await ev.verify_address(EMAIL)
    assert logs
    written = str(logs) + caplog.text
    assert EMAIL not in written and "ada%40" not in written and KEY not in written


async def test_mock_mode_needs_no_key_network_or_cap(world, monkeypatch):
    monkeypatch.setattr(settings, "mock_external_apis", True)
    monkeypatch.setattr(settings, "hunter_api_key", "")
    monkeypatch.setattr(settings, "email_verify_daily_cap", 0)
    check = await ev.verify_address(EMAIL)
    assert (check.status, check.provider) == ("valid", "hunter")
    assert not world.requests and not world.lookups and world.redis.used == 0
    assert await ev.resolver_works() is True
