"""External evidence: domain age (RDAP, KazNIC WHOIS), filtering DNS, Google Safe Browsing, URLhaus. All fail soft."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, datetime
from typing import Any

import dns.asyncresolver
import dns.exception
import dns.resolver
import httpx

from app.core.config import get_settings
from app.core.settings_store import flag
from app.scanners.safenet import BlockedTarget, ip_is_public, resolve_public, safe_get

# (name, filtering resolver, the same operator without a filter or None)
_FILTERS = (("cloudflare_security", "1.1.1.2", "1.1.1.1"), ("quad9", "9.9.9.9", "9.9.9.10"))
_KAZNIC = "whois.nic.kz"

_rdap_cache: dict[str, tuple[float, dict[str, Any]]] = {}


async def rdap_domain(domain: str) -> dict[str, Any]:
    """Return {"status": ok|unavailable, "registered": iso, "age_days": int}."""
    s = get_settings()
    if not (s.enable_rdap and flag("rdap_lookup")):
        return {"status": "skipped"}
    now = datetime.now(UTC).timestamp()
    hit = _rdap_cache.get(domain)
    if hit and now - hit[0] < 86400:
        return hit[1]
    if domain.endswith((".kz", ".xn--80ao21a")):
        out = await _whois_kz(domain)
        _rdap_cache[domain] = (now, out)
        return out
    try:
        resp = await safe_get(f"https://rdap.org/domain/{domain}", timeout=4.0, max_body=256 * 1024)
    except (BlockedTarget, httpx.HTTPError, OSError, Exception):
        return {"status": "unavailable"}
    if resp.status != 200:
        out = {"status": "unavailable", "http_status": resp.status}
    else:
        try:
            data = json.loads(resp.body.decode("utf-8", "replace"))
            reg = next(
                (e["eventDate"] for e in data.get("events", []) if e.get("eventAction") == "registration"),
                None,
            )
            if reg:
                dt = datetime.fromisoformat(reg.replace("Z", "+00:00"))
                out = {
                    "status": "ok",
                    "registered": dt.isoformat(),
                    "age_days": (datetime.now(UTC) - dt).days,
                }
            else:
                out = {"status": "unavailable", "reason": "no_registration_event"}
        except (ValueError, KeyError, TypeError):
            out = {"status": "unavailable", "reason": "parse_error"}
    _rdap_cache[domain] = (now, out)
    return out


async def _whois_kz(domain: str) -> dict[str, Any]:
    """The .kz registry has no RDAP. KazNIC answers on its public WHOIS port."""
    if not re.fullmatch(r"[a-z0-9.-]{3,253}", domain):
        return {"status": "unavailable"}
    try:
        ip = (await resolve_public(_KAZNIC))[0]
        reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, 43), timeout=4)
        try:
            writer.write(domain.encode("ascii") + b"\r\n")
            await writer.drain()
            raw = await asyncio.wait_for(reader.read(-1), timeout=4)
        finally:
            writer.close()
    except (BlockedTarget, OSError, TimeoutError):
        return {"status": "unavailable"}
    text = raw[:20_000].decode("utf-8", "replace")
    m = re.search(r"Domain created\.*:\s*(\d{4}-\d{2}-\d{2})", text, re.I)
    if not m:
        return {"status": "unavailable", "reason": "no_registration_event"}
    dt = datetime.fromisoformat(m.group(1)).replace(tzinfo=UTC)
    return {"status": "ok", "registered": dt.isoformat(), "age_days": (datetime.now(UTC) - dt).days}


async def _ask(nameserver: str, host: str) -> str:
    """ "blocked" | "ok" | "nx" | "error" for one resolver."""
    r = dns.asyncresolver.Resolver(configure=False)
    r.nameservers = [nameserver]
    r.lifetime = 3.0
    try:
        ans = await r.resolve(host, "A")
    except dns.resolver.NXDOMAIN:
        return "nx"
    except dns.resolver.NoAnswer:
        return "ok"
    except (dns.exception.DNSException, OSError):
        return "error"
    ips = [x.to_text() for x in ans]
    return "ok" if any(ip_is_public(ip) for ip in ips) else "blocked"


async def dns_filters(host: str) -> list[dict[str, Any]]:
    """Ask resolvers that refuse known phishing and malware hosts. Only the host name leaves the server.

    A refusal counts only when the operator's open resolver still answers: a dead domain is not a listed one.
    """
    if not (get_settings().enable_dns_filters and flag("external_reputation")):
        return []

    async def one(name: str, filtered: str, plain: str) -> dict[str, Any]:
        got = await _ask(filtered, host)
        if got == "error":
            return {"name": name, "status": "unavailable"}
        listed = got in ("blocked", "nx") and await _ask(plain, host) == "ok"
        return {"name": name, "status": "ok", "listed": listed}

    return list(await asyncio.gather(*(one(*f) for f in _FILTERS)))


async def filtered_hosts(hosts: list[str]) -> dict[str, str] | None:
    """{host: service that refuses it}; None when no filter could be asked."""
    answers = await asyncio.gather(*(dns_filters(h) for h in hosts))
    if not any(r["status"] == "ok" for res in answers for r in res):
        return None
    return {h: r["name"] for h, res in zip(hosts, answers, strict=True) for r in res if r.get("listed")}


async def reputation(url: str) -> list[dict[str, Any]]:
    """Query configured reputation services. Returns per-source results."""
    s = get_settings()
    results: list[dict[str, Any]] = []
    if not flag("external_reputation"):
        return results
    async with httpx.AsyncClient(timeout=4.0, trust_env=False) as client:
        if s.google_safe_browsing_api_key:
            body = {
                "client": {"clientId": "scamshield-kz", "clientVersion": "1.0"},
                "threatInfo": {
                    "threatTypes": ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE"],
                    "platformTypes": ["ANY_PLATFORM"],
                    "threatEntryTypes": ["URL"],
                    "threatEntries": [{"url": url}],
                },
            }
            try:
                r = await client.post(
                    "https://safebrowsing.googleapis.com/v4/threatMatches:find",
                    params={"key": s.google_safe_browsing_api_key},
                    json=body,
                )
                matches = r.json().get("matches", []) if r.status_code == 200 else None
                results.append(
                    {
                        "name": "google_safe_browsing",
                        "status": "ok" if matches is not None else "unavailable",
                        "listed": bool(matches),
                        "threats": [m.get("threatType") for m in (matches or [])],
                    }
                )
            except (httpx.HTTPError, ValueError):
                results.append({"name": "google_safe_browsing", "status": "unavailable"})
        if s.urlhaus_auth_key:
            try:
                r = await client.post(
                    "https://urlhaus-api.abuse.ch/v1/url/",
                    data={"url": url},
                    headers={"Auth-Key": s.urlhaus_auth_key},
                )
                data = r.json() if r.status_code == 200 else {}
                listed = data.get("query_status") == "ok"
                results.append(
                    {
                        "name": "urlhaus",
                        "status": "ok" if data else "unavailable",
                        "listed": listed,
                        "threats": [data.get("threat")] if listed else [],
                    }
                )
            except (httpx.HTTPError, ValueError):
                results.append({"name": "urlhaus", "status": "unavailable"})
    return results
