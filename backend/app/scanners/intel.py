"""Optional external evidence: RDAP domain age, Google Safe Browsing, URLhaus. All fail soft."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.settings_store import flag
from app.scanners.safenet import BlockedTarget, safe_get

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
