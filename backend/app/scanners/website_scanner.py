"""Website scanner: the URL check with the page opened, plus hosts that the page depends on. No crawling or probing."""

from __future__ import annotations

from app.core.config import get_settings
from app.risk.engine import Analysis
from app.scanners import intel, registry
from app.scanners.page_inspector import SECURITY_HEADERS, analyze_page, parse_page
from app.scanners.url_scanner import analyze_url

__all__ = ["SECURITY_HEADERS", "analyze_page", "analyze_website", "parse_page"]


async def analyze_website(raw: str, *, network: bool = True, locale: str = "en") -> Analysis:
    a, _ = await analyze_url(raw, network=network, fetch=True)
    page = a.artifacts.get("page")
    if not (page and network and get_settings().scan_network_enabled):
        return a
    targets = [f["target"] for f in page["form_targets"] if f["target"]]
    hosts = list(dict.fromkeys([*targets, *page["external_domains"]]))
    hosts = [h for h in hosts if not registry.official_brand_for(h)][:6]
    if hosts:
        listed = await intel.filtered_hosts(hosts)
        a.check("page_dependencies", "ok" if listed is not None else "unavailable", "external")
        for host, service in (listed or {}).items():
            a.add("web_loads_listed_host", 1.0, source="external", host=host, service=service)
    return a
