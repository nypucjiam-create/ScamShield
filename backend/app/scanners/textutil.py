"""Shared helpers: URL extraction from free text and linked-URL evaluation."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from app.core.errors import AppError
from app.core.redaction import redact
from app.risk.engine import Analysis, assess
from app.scanners import registry

MAX_LINKS = 5
_URL_RE = re.compile(
    r"(?i)(?<![@\w.])("
    r"(?:https?://|www\.)[^\s<>\"'«»()\[\]{}]+"
    r"|(?:[a-z0-9\u0400-\u04ff](?:[a-z0-9\u0400-\u04ff-]{0,62})\.)+[a-z]{2,24}(?:/[^\s<>\"'«»()\[\]{}]*)?"
    r")"
)
_TRAIL = ".,;:!?…)»\"'"


def extract_urls(text: str) -> list[str]:
    seen: list[str] = []
    for m in _URL_RE.finditer(text):
        u = m.group(1).rstrip(_TRAIL)
        if not u.lower().startswith(("http://", "https://", "www.")):
            host = u.split("/", 1)[0]
            _, _, suffix = registry.split_host(registry.to_ascii(host))
            if not suffix:
                continue
        if u not in seen:
            seen.append(u)
    return seen


async def evaluate_links(
    urls: list[str], a: Analysis, *, network: bool, locale: str = "en"
) -> list[dict[str, Any]]:
    """Run linked URLs through the URL scanner (bounded). Adds msg_contains_link / msg_link_risky."""
    from app.scanners.url_scanner import (
        analyze_url,
        looks_personal,
        parse_url,
    )  # local import to avoid a cycle

    if not urls:
        a.check("linked_urls", "not_applicable", "rule")
        return []
    if len(urls) > MAX_LINKS:
        a.limit("links_limited")
    a.add("msg_contains_link", 1.0, count=len(urls))

    async def one(u: str) -> dict[str, Any] | None:
        try:
            personal = looks_personal(parse_url(u))
            if personal and network:
                a.limit("link_not_opened_personal")
            sub, parsed = await analyze_url(u, network=network, fetch=not personal)
        except AppError:
            return None
        res = assess(sub, "url", locale)
        return {
            "url": redact(parsed.normalized)[:200],
            "risk_score": res["risk_score"],
            "risk_category": res["risk_category"],
            "indicators": [i["code"] for i in res["indicators"] if i["kind"] == "risk"][:6],
            "official_brand": sub.artifacts.get("official_brand"),
            "opened": "http" in sub.artifacts,
            "final_url": redact(str(sub.artifacts.get("http", {}).get("final_url") or ""))[:200] or None,
            "title": redact(str(sub.artifacts.get("page", {}).get("title") or ""))[:120] or None,
        }

    results = [r for r in await asyncio.gather(*(one(u) for u in urls[:MAX_LINKS])) if r]
    a.check("linked_urls", "ok", "rule")
    if results:
        worst = max(results, key=lambda r: r["risk_score"])
        if worst["risk_score"] > 40:
            a.add(
                "msg_link_risky",
                worst["risk_score"] / 100,
                url=worst["url"],
                url_score=worst["risk_score"],
                url_indicators=worst["indicators"],
            )
    a.artifacts["links"] = results
    return results
