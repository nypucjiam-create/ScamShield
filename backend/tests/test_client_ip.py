"""The caller must not be able to choose the address that guest quotas are counted by."""

from __future__ import annotations

import pytest
from starlette.requests import Request

from app.core import deps
from app.core.config import Settings


def _ip(monkeypatch, fwd: str | None, *, trust: bool = True, hops: int = 1) -> str | None:
    monkeypatch.setattr(
        deps, "get_settings", lambda: Settings(trust_forwarded_for=trust, trusted_proxy_hops=hops)
    )
    headers = [(b"x-forwarded-for", fwd.encode())] if fwd is not None else []
    return deps.client_ip(Request({"type": "http", "headers": headers, "client": ("10.0.0.9", 1)}))


@pytest.mark.parametrize(
    ("fwd", "hops", "expected"),
    [
        ("203.0.113.7", 1, "203.0.113.7"),
        ("1.2.3.4, 203.0.113.7", 1, "203.0.113.7"),  # the first entry is forged
        ("1.2.3.4, 203.0.113.7, 10.0.0.2", 2, "203.0.113.7"),
        ("1.2.3.4", 2, "10.0.0.9"),  # shorter than our own proxies would make it
        ("", 1, "10.0.0.9"),
        (None, 1, "10.0.0.9"),
    ],
)
def test_client_ip_ignores_what_the_caller_wrote(monkeypatch, fwd, hops, expected):
    assert _ip(monkeypatch, fwd, hops=hops) == expected


def test_header_is_ignored_without_a_proxy(monkeypatch):
    assert _ip(monkeypatch, "1.2.3.4", trust=False) == "10.0.0.9"
