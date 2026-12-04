"""SafeNet: SSRF-safe, passive network access for scanners.

* only http/https on ports 80/443
* every resolved address must be globally routable (blocks private, loopback, link-local, CGNAT,
  multicast, reserved, ULA, IPv4-mapped/NAT64 forms and cloud metadata addresses)
* the connection is pinned to the validated IP (Host header + TLS SNI keep the name), which
  defeats DNS rebinding between validation and connect
* redirects are followed manually (max 5) and each hop is re-validated
* bounded time and body size, no cookies, no JavaScript, never submits forms
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
import ssl
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin, urlsplit

import certifi
import dns.asyncresolver
import dns.exception
import dns.resolver
import httpx

from app.core.config import get_settings

ALLOWED_PORTS = {80, 443}
_NUMERIC_HOST = re.compile(r"^(?:0x[0-9a-f]+|\d+)(?:\.(?:0x[0-9a-f]+|\d+)){0,3}$", re.I)
MAX_REDIRECTS = 5
MAX_BODY = 512 * 1024
USER_AGENT = "ScamShieldKZ-PassiveScanner/1.0 (+risk assessment; no crawling)"
_EXTRA_BLOCKED = [
    ipaddress.ip_network(n)
    for n in (
        "100.64.0.0/10",
        "192.0.0.0/24",
        "198.18.0.0/15",
        "64:ff9b::/96",
        "64:ff9b:1::/48",
        "2002::/16",
        "fc00::/7",
        "fe80::/10",
        "169.254.0.0/16",
        "0.0.0.0/8",
        "240.0.0.0/4",
    )
]


class BlockedTarget(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def ip_is_public(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip.strip("[]"))
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address):
        if addr.ipv4_mapped is not None:
            addr = addr.ipv4_mapped
        elif addr.sixtofour is not None:
            addr = addr.sixtofour
    if not addr.is_global or addr.is_multicast or addr.is_reserved or addr.is_loopback or addr.is_link_local:
        return False
    return not any(addr in net for net in _EXTRA_BLOCKED if net.version == addr.version)


def is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


async def resolve(host: str, timeout: float = 3.0) -> list[str]:
    """Resolve A + AAAA. Raises dns exceptions on NXDOMAIN; returns [] when no records."""
    if is_ip_literal(host):
        return [host.strip("[]")]
    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = timeout
    ips: list[str] = []
    nx = False
    for rtype in ("A", "AAAA"):
        try:
            ans = await resolver.resolve(host, rtype)
            ips.extend(r.to_text() for r in ans)
        except dns.resolver.NXDOMAIN:
            nx = True
        except (dns.resolver.NoAnswer, dns.resolver.NoNameservers):
            continue
    if nx and not ips:
        raise dns.resolver.NXDOMAIN()
    return ips


async def resolve_txt(name: str, timeout: float = 3.0) -> list[str]:
    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = timeout
    try:
        ans = await resolver.resolve(name, "TXT")
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers):
        return []
    return [b"".join(r.strings).decode("utf-8", "replace") for r in ans]


def validate_url(url: str) -> tuple[str, str, int]:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise BlockedTarget("scheme_not_allowed")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise BlockedTarget("no_host")
    if parts.username or parts.password:
        raise BlockedTarget("credentials_in_url")
    port = parts.port or (443 if scheme == "https" else 80)
    if port not in ALLOWED_PORTS:
        raise BlockedTarget("port_not_allowed")
    if host in ("localhost",) or host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa")):
        raise BlockedTarget("internal_hostname")
    if _NUMERIC_HOST.match(host) and not is_ip_literal(host):
        # decimal / hex / octal IPv4 encodings ("2130706433", "0x7f000001", "0177.0.0.1") are never legitimate
        raise BlockedTarget("non_canonical_ip")
    return scheme, host, port


async def resolve_public(host: str, timeout: float = 3.0) -> list[str]:
    try:
        ips = await resolve(host, timeout)
    except dns.exception.DNSException as exc:
        raise BlockedTarget("dns_failure") from exc
    if not ips:
        raise BlockedTarget("no_address")
    bad = [ip for ip in ips if not ip_is_public(ip)]
    if bad:
        raise BlockedTarget("non_public_address")
    return ips


@dataclass
class SafeResponse:
    url: str
    status: int
    headers: dict[str, str]
    body: bytes
    chain: list[dict[str, Any]] = field(default_factory=list)
    truncated: bool = False


async def safe_get(
    url: str, *, timeout: float | None = None, max_body: int = MAX_BODY, max_redirects: int = MAX_REDIRECTS
) -> SafeResponse:
    timeout = timeout or get_settings().scan_http_timeout_seconds
    chain: list[dict[str, Any]] = []
    current = url
    async with httpx.AsyncClient(
        follow_redirects=False, timeout=timeout, trust_env=False, http2=False
    ) as client:
        for _ in range(max_redirects + 1):
            scheme, host, port = validate_url(current)
            ips = await resolve_public(host)
            ip = ips[0]
            parts = urlsplit(current)
            ip_host = f"[{ip}]" if ":" in ip else ip
            path = parts.path or "/"
            if parts.query:
                path += "?" + parts.query
            pinned = f"{scheme}://{ip_host}:{port}{path}"
            headers = {
                "Host": host if port in (80, 443) else f"{host}:{port}",
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                "Accept-Language": "ru,kk;q=0.9,en;q=0.8",
            }
            ext = {"sni_hostname": host} if scheme == "https" else {}
            req = client.build_request("GET", pinned, headers=headers, extensions=ext)
            resp = await client.send(req, stream=True)
            try:
                chain.append({"url": current, "status": resp.status_code, "ip": ip})
                if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                    current = urljoin(current, resp.headers["location"])
                    continue
                body = bytearray()
                truncated = False
                async for chunk in resp.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > max_body:
                        truncated = True
                        del body[max_body:]
                        break
                return SafeResponse(
                    current,
                    resp.status_code,
                    {k.lower(): v for k, v in resp.headers.items()},
                    bytes(body),
                    chain,
                    truncated,
                )
            finally:
                await resp.aclose()
    raise BlockedTarget("too_many_redirects")


async def tls_certificate(host: str, ip: str, timeout: float = 4.0) -> dict[str, Any]:
    """Fetch and verify the TLS certificate (handshake only; nothing is requested)."""
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(
        certifi.where()
    )  # the system store alone can be incomplete (Windows, slim images)
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(ip, 443, ssl=ctx, server_hostname=host), timeout=timeout
        )
    except ssl.SSLCertVerificationError as exc:
        return {"valid": False, "error": (exc.verify_message or "verification_failed")[:120]}
    except (OSError, TimeoutError, ssl.SSLError) as exc:
        return {"valid": None, "error": type(exc).__name__}
    try:
        cert = writer.get_extra_info("peercert") or {}
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:  # noqa: S110
            pass
    not_before = cert.get("notBefore")
    not_after = cert.get("notAfter")
    issuer = dict(x[0] for x in cert.get("issuer", ()) if x)
    nb = datetime.fromtimestamp(ssl.cert_time_to_seconds(not_before), UTC) if not_before else None
    na = datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), UTC) if not_after else None
    now = datetime.now(UTC)
    return {
        "valid": True,
        "issuer": issuer.get("organizationName") or issuer.get("commonName"),
        "not_before": nb.isoformat() if nb else None,
        "not_after": na.isoformat() if na else None,
        "age_days": (now - nb).days if nb else None,
        "san_count": len(cert.get("subjectAltName", ())),
    }


__all__ = [
    "BlockedTarget",
    "SafeResponse",
    "ip_is_public",
    "resolve",
    "resolve_public",
    "resolve_txt",
    "safe_get",
    "tls_certificate",
    "validate_url",
    "socket",
]
