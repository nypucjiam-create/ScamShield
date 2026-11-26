"""SSRF / DNS-rebinding defences of SafeNet (no real network needed: resolution is monkeypatched)."""

from __future__ import annotations

import pytest

from app.scanners import safenet
from app.scanners.safenet import BlockedTarget, ip_is_public, safe_get, validate_url

BLOCKED_IPS = [
    "127.0.0.1",
    "10.0.0.5",
    "172.16.3.4",
    "192.168.1.1",
    "169.254.169.254",
    "100.64.1.1",
    "0.0.0.0",
    "224.0.0.1",
    "240.0.0.1",
    "198.18.0.1",
    "::1",
    "fe80::1",
    "fc00::1",
    "fd12::1",
    "::ffff:127.0.0.1",
    "::ffff:10.0.0.1",
    "64:ff9b::a00:1",
    "2002:7f00:1::",
    "192.0.0.8",
]


@pytest.mark.parametrize("ip", BLOCKED_IPS)
def test_non_public_ips_blocked(ip):
    assert ip_is_public(ip) is False


@pytest.mark.parametrize("ip", ["8.8.8.8", "1.1.1.1", "2a00:1450:4001:80b::200e", "185.22.66.1"])
def test_public_ips_allowed(ip):
    assert ip_is_public(ip) is True


@pytest.mark.parametrize(
    "url,reason",
    [
        ("ftp://example.com/", "scheme_not_allowed"),
        ("file:///etc/passwd", "scheme_not_allowed"),
        ("gopher://example.com/", "scheme_not_allowed"),
        ("http://example.com:22/", "port_not_allowed"),
        ("http://example.com:6379/", "port_not_allowed"),
        ("http://user:pass@example.com/", "credentials_in_url"),
        ("http://localhost/", "internal_hostname"),
        ("http://metadata.internal/", "internal_hostname"),
        ("http://printer.local/", "internal_hostname"),
    ],
)
def test_validate_url_rejects(url, reason):
    with pytest.raises(BlockedTarget) as e:
        validate_url(url)
    assert e.value.reason == reason


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "[::1]", "169.254.169.254", "0x7f000001", "2130706433", "017700000001"]
)
async def test_ip_literals_and_encodings_blocked(host, monkeypatch):
    async def fake_resolve(h, timeout=3.0):
        return await orig(h, timeout)

    orig = safenet.resolve
    monkeypatch.setattr(safenet, "resolve", fake_resolve)
    with pytest.raises(BlockedTarget):
        await safe_get(f"http://{host}/")


async def test_dns_name_resolving_to_private_is_blocked(monkeypatch):
    async def fake_resolve(host, timeout=3.0):
        return ["93.184.216.34", "10.0.0.7"]  # one bad record is enough to refuse

    monkeypatch.setattr(safenet, "resolve", fake_resolve)
    with pytest.raises(BlockedTarget) as e:
        await safe_get("http://rebind.example.com/")
    assert e.value.reason == "non_public_address"


async def test_redirect_to_internal_is_revalidated(monkeypatch):
    """First hop is public and redirects to an internal address: the second hop must be refused."""
    import httpx

    async def fake_resolve(host, timeout=3.0):
        return {"public.example.com": ["93.184.216.34"]}.get(host, ["127.0.0.1"])

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "93.184.216.34"  # connection pinned to the validated IP
        assert request.headers["host"] == "public.example.com"
        return httpx.Response(302, headers={"location": "http://internal.example.com/admin"})

    monkeypatch.setattr(safenet, "resolve", fake_resolve)
    real_client = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        kwargs.pop("http2", None)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(safenet.httpx, "AsyncClient", client_factory)
    with pytest.raises(BlockedTarget) as e:
        await safe_get("http://public.example.com/")
    assert e.value.reason == "non_public_address"


async def test_body_cap_and_pinning(monkeypatch):
    import httpx

    async def fake_resolve(host, timeout=3.0):
        return ["93.184.216.34"]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"a" * 2_000_000)

    monkeypatch.setattr(safenet, "resolve", fake_resolve)
    real_client = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        kwargs.pop("http2", None)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(safenet.httpx, "AsyncClient", client_factory)
    resp = await safe_get("http://public.example.com/", max_body=1000)
    assert resp.truncated and len(resp.body) == 1000
