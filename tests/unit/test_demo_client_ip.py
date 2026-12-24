"""The demo endpoints identify the real caller, not a forged or internal address."""

from starlette.requests import Request

from apps.api.routers.demo import _client_ip


def _request(**headers: str) -> Request:
    raw = [(k.replace("_", "-").encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": ("10.0.0.7", 1234)})


def test_uses_the_address_cloudflare_reports():
    assert _client_ip(_request(cf_connecting_ip="203.0.113.9")) == "203.0.113.9"


def test_a_forged_forwarded_header_is_ignored():
    forged = _request(x_forwarded_for="1.2.3.4", cf_connecting_ip="203.0.113.9")
    assert _client_ip(forged) == "203.0.113.9"
    assert _client_ip(_request(x_forwarded_for="1.2.3.4")) == "10.0.0.7"
