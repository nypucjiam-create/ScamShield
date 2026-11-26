"""Website scanner: passive single-page fetch through SafeNet + URL checks. No crawling, probing or fuzzing."""

from __future__ import annotations

import asyncio
from html.parser import HTMLParser
from typing import Any

import httpx

from app.core.config import get_settings
from app.risk.engine import Analysis
from app.scanners import registry
from app.scanners.safenet import BlockedTarget, safe_get
from app.scanners.url_scanner import analyze_url

SECURITY_HEADERS = (
    "strict-transport-security",
    "content-security-policy",
    "x-frame-options",
    "x-content-type-options",
    "referrer-policy",
)
_CARD_HINTS = ("cc-number", "cardnumber", "card_number", "card-number", "cvv", "cvc", "cc-csc", "pan", "card")


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._in_title = False
        self.forms: list[dict[str, Any]] = []
        self._form: dict[str, Any] | None = None
        self.password_inputs = 0
        self.card_inputs = 0
        self.scripts = 0
        self.iframes = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "form":
            self._form = {
                "action": d.get("action", "")[:200],
                "method": d.get("method", "get").lower(),
                "password": False,
                "card": False,
            }
            self.forms.append(self._form)
        elif tag == "input":
            itype = d.get("type", "text").lower()
            blob = " ".join(
                [d.get("name", ""), d.get("id", ""), d.get("autocomplete", ""), d.get("placeholder", "")]
            ).lower()
            if itype == "password":
                self.password_inputs += 1
                if self._form is not None:
                    self._form["password"] = True
            if any(h in blob for h in _CARD_HINTS):
                self.card_inputs += 1
                if self._form is not None:
                    self._form["card"] = True
        elif tag == "script":
            self.scripts += 1
        elif tag == "iframe":
            self.iframes += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "form":
            self._form = None

    def handle_data(self, data: str) -> None:
        if self._in_title and len(self.title) < 300:
            self.title += data


def parse_page(html: str) -> _PageParser:
    p = _PageParser()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001, S110
        pass
    p.title = " ".join(p.title.split())[:200]
    return p


def analyze_page(
    a: Analysis,
    url: str,
    status: int,
    headers: dict[str, str],
    body: bytes,
    chain: list[dict[str, Any]],
    official: dict[str, Any] | None,
    lookalike: bool,
) -> None:
    host = registry.registered_domain((httpx.URL(url).host or "").lower())
    start_host = (
        registry.registered_domain((httpx.URL(chain[0]["url"]).host or "").lower()) if chain else host
    )
    a.artifacts["http"] = {
        "final_url": url[:300],
        "status": status,
        "redirects": max(0, len(chain) - 1),
        "chain": [{"url": c["url"][:200], "status": c["status"]} for c in chain],
    }
    if start_host and host and start_host != host:
        a.add("web_redirect_offdomain", 1.0, source="http", start=start_host, final=host)
    missing = [h for h in SECURITY_HEADERS if h not in headers]
    a.artifacts["missing_security_headers"] = missing
    if len(missing) >= 3:
        a.add("web_missing_security_headers", 1.0, source="http", missing=missing)
    ctype = headers.get("content-type", "")
    if "html" not in ctype and not body.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
        a.artifacts["content_type"] = ctype[:80]
        return
    charset = "utf-8"
    if "charset=" in ctype:
        charset = ctype.split("charset=", 1)[1].split(";")[0].strip() or "utf-8"
    try:
        html = body.decode(charset, "replace")
    except LookupError:
        html = body.decode("utf-8", "replace")
    page = parse_page(html)
    a.artifacts["page"] = {
        "title": page.title,
        "forms": len(page.forms),
        "password_inputs": page.password_inputs,
        "card_inputs": page.card_inputs,
        "scripts": page.scripts,
        "iframes": page.iframes,
    }
    final_official = registry.official_brand_for((httpx.URL(url).host or "").lower())
    mentions = registry.brand_mentions(page.title) if page.title else []
    foreign = [b for b in mentions if not final_official or b["id"] != final_official["id"]]
    if foreign and not final_official:
        a.add(
            "web_brand_title_mismatch", 1.0, source="http", brand=foreign[0]["name"], title=page.title[:120]
        )
    if page.password_inputs:
        if url.startswith("http://"):
            a.add("web_password_form_http", 1.0, source="http")
        if (lookalike or foreign) and not final_official:
            a.add(
                "web_password_form_lookalike",
                1.0,
                source="http",
                brand=(foreign[0]["name"] if foreign else None),
            )
    if page.card_inputs and not final_official:
        a.add("web_card_form", 1.0 if (lookalike or foreign) else 0.5, source="http")


async def analyze_website(raw: str, *, network: bool = True, locale: str = "en") -> Analysis:
    a, p = await analyze_url(raw, network=network)
    a.limit("website_passive_only")
    if "page_content_not_fetched" in a.limitations:
        a.limitations.remove("page_content_not_fetched")
    if p.scheme not in ("http", "https"):
        a.check("http_fetch", "not_applicable", "http")
        return a
    if not (network and get_settings().scan_network_enabled):
        a.check("http_fetch", "skipped", "http")
        a.limit("network_checks_disabled")
        a.limit("page_content_not_fetched")
        return a
    official = registry.official_brand_for(p.host)
    lookalike = any(
        f.code in ("url_lookalike_brand", "url_homoglyph_brand", "url_brand_in_subdomain") for f in a.findings
    )
    try:
        resp = await asyncio.wait_for(safe_get(p.normalized), timeout=15)
    except BlockedTarget as exc:
        a.check("http_fetch", "error", "http", detail=f"blocked: {exc.reason}")
        a.limit("website_unreachable")
        return a
    except (httpx.HTTPError, TimeoutError, OSError) as exc:
        a.check("http_fetch", "error", "http", detail=type(exc).__name__)
        a.limit("website_unreachable")
        return a
    a.check("http_fetch", "ok", "http", detail=f"HTTP {resp.status}")
    analyze_page(a, resp.url, resp.status, resp.headers, resp.body, resp.chain, official, lookalike)
    return a
