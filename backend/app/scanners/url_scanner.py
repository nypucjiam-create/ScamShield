"""URL scanner: address, brand, DNS, TLS, domain age, reputation and ML checks, and the page behind the link.

With `fetch` the page is opened once through SafeNet (redirects included, scripts never run, forms never sent)
and the place where the link really ends is checked as well.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urlsplit

import dns.exception
import dns.resolver
import httpx

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.settings_store import get_setting
from app.ml import inference
from app.risk.engine import Analysis
from app.scanners import intel, registry
from app.scanners.page_inspector import LOOKALIKE_CODES, analyze_page, client_redirect, host_of, same_site
from app.scanners.safenet import (
    BlockedTarget,
    SafeResponse,
    ip_is_public,
    is_ip_literal,
    resolve,
    safe_get,
    tls_certificate,
)

MAX_URL_LEN = 2048
_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


@dataclass
class ParsedUrl:
    original: str
    normalized: str
    scheme: str
    host: str  # ascii / punycode
    host_unicode: str
    port: int | None
    path: str
    query: str
    subdomain: str
    domain: str
    suffix: str
    scheme_missing: bool

    @property
    def registered(self) -> str:
        return f"{self.domain}.{self.suffix}" if self.domain and self.suffix else self.host


def parse_url(raw: str) -> ParsedUrl:
    s = raw.strip().strip("<>\"'")
    if not s:
        raise AppError(422, "invalid_url", "Enter a link to check", extra={"field": "url"})
    if len(s) > MAX_URL_LEN:
        raise AppError(422, "url_too_long", "The link is too long", extra={"field": "url"})
    if any(ch in s for ch in "\r\n\t\x00"):
        s = re.sub(r"[\r\n\t\x00]", "", s)
    scheme_missing = not _SCHEME_RE.match(s) or s.lower().startswith(("localhost:", "www."))
    if scheme_missing and not s.lower().startswith(("javascript:", "data:", "vbscript:", "file:")):
        s = "http://" + s
    parts = urlsplit(s)
    scheme = parts.scheme.lower()
    try:
        host_raw = (parts.hostname or "").rstrip(".")
        port = parts.port
    except ValueError:
        raise AppError(422, "invalid_url", "This does not look like a valid link", extra={"field": "url"})
    host_ascii = registry.to_ascii(host_raw) if host_raw and not is_ip_literal(host_raw) else host_raw
    host_ascii = host_ascii.lower()
    if (
        scheme in ("http", "https")
        and not is_ip_literal(host_ascii)
        and host_ascii != "localhost"
        and "." not in host_ascii
    ):
        # empty or single-label host ("http://x"): not a checkable public link
        raise AppError(422, "invalid_url", "This does not look like a valid link", extra={"field": "url"})
    host_unicode = registry.to_unicode(host_ascii) if host_ascii else ""
    sub, dom, suf = (
        registry.split_host(host_ascii) if host_ascii and not is_ip_literal(host_ascii) else ("", "", "")
    )
    netloc = host_ascii + (f":{port}" if port else "")
    normalized = f"{scheme}://{netloc}{parts.path or ''}" + (f"?{parts.query}" if parts.query else "")
    if scheme in ("javascript", "data", "vbscript", "file"):
        normalized = s[:200]
    return ParsedUrl(
        raw.strip(),
        normalized,
        scheme,
        host_ascii,
        host_unicode,
        port,
        parts.path or "",
        parts.query or "",
        sub,
        dom,
        suf,
        scheme_missing,
    )


def _lexical(p: ParsedUrl, a: Analysis) -> None:
    lists = registry.lists()
    full_low = unquote(p.normalized).lower()
    if p.scheme in ("javascript", "data", "vbscript", "file"):
        a.add("url_dangerous_scheme", 1.0, scheme=p.scheme)
        return
    if p.scheme not in ("http", "https"):
        a.add("url_dangerous_scheme", 0.6, scheme=p.scheme)
    if is_ip_literal(p.host):
        a.add("url_ip_host", 1.0, host=p.host)
    if "xn--" in p.host:
        a.add("url_punycode", 1.0, ascii=p.host, unicode=p.host_unicode)
    if "@" in urlsplit(p.original if "://" in p.original else "http://" + p.original).netloc:
        a.add("url_at_symbol", 1.0)
    if p.suffix and p.suffix.split(".")[-1] in set(lists["suspicious_tlds"]):
        a.add("url_suspicious_tld", 1.0, tld=p.suffix)
    if p.registered in set(lists["shorteners"]):
        a.add("url_shortener", 1.0, service=p.registered)
    n_sub = len([x for x in p.subdomain.split(".") if x and x != "www"])
    if n_sub >= 3:
        a.add("url_many_subdomains", min(1.0, n_sub / 5), count=n_sub)
    kws = sorted({k for k in lists["url_keywords"] if k in full_low})
    if kws:
        a.add("url_phishing_keywords", min(1.0, 0.5 + 0.25 * (len(kws) - 1)), keywords=kws[:6])
    if p.scheme == "http":
        if p.scheme_missing:
            a.add("url_no_https", 0.5, assumed_scheme="http")
        else:
            a.add("url_no_https", 1.0)
    if p.port and p.port not in (80, 443):
        a.add("url_nonstandard_port", 1.0, port=p.port)
    pct = p.normalized.count("%")
    if pct >= 6 or re.search(r"%[0-9a-f]{2}.*%[0-9a-f]{2}.*%[0-9a-f]{2}", p.host, re.I):
        a.add("url_obfuscation", min(1.0, pct / 12 + 0.3), percent_encodings=pct)
    if len(p.normalized) > 150:
        a.add("url_long", 1.0, length=len(p.normalized))
    a.check("lexical_analysis", "ok", "rule")


def _brand(p: ParsedUrl, a: Analysis) -> dict[str, Any] | None:
    """Returns the official brand if the host is an exact official match."""
    if not p.host or is_ip_literal(p.host):
        a.check("brand_impersonation", "ok", "rule")
        return None
    official = registry.official_brand_for(p.host)
    a.check("brand_impersonation", "ok", "rule")
    if official:
        return official
    label_u = registry.to_unicode(p.domain) if p.domain else ""
    label_sk = registry.skeleton(label_u)
    label_plain = label_u.lower()
    has_non_ascii = any(ord(c) > 127 for c in label_u) or any(c.isdigit() for c in label_u)
    sub_low = registry.to_unicode(p.subdomain).lower()
    path_low = unquote(p.path + "?" + p.query).lower()
    parts = re.split(r"[-_.0-9]", label_plain)
    for b in registry.brands():
        for tok in b["tokens"]:
            tok_sk = registry.skeleton(tok)
            if not tok_sk:
                continue
            short = len(tok_sk) < 4
            in_label_plain = (tok in parts) if short else (tok in label_plain)
            in_label_sk = (tok_sk == label_sk) if short else (tok_sk in label_sk)
            if in_label_sk and not in_label_plain and has_non_ascii:
                a.add("url_homoglyph_brand", 1.0, brand=b["name"], label=label_u, official=b["official"][0])
                return None
            if in_label_plain:
                a.add(
                    "url_lookalike_brand",
                    0.9,
                    brand=b["name"],
                    label=label_u,
                    official=b["official"][0],
                    technique="combosquatting",
                )
                return None
            if not short and len(label_sk) >= 4:
                d = registry.levenshtein(label_sk, tok_sk)
                if 0 < d <= (1 if len(tok_sk) < 8 else 2):
                    a.add(
                        "url_lookalike_brand",
                        1.0,
                        brand=b["name"],
                        label=label_u,
                        official=b["official"][0],
                        technique="typosquatting",
                        distance=d,
                    )
                    return None
            sub_labels = [x for x in re.split(r"[.\-]", sub_low) if x]
            sub_hit = next(
                (
                    x
                    for x in sub_labels
                    if (registry.skeleton(x) == tok_sk) or (not short and tok_sk in registry.skeleton(x))
                ),
                None,
            )
            if sub_hit is not None:
                a.add(
                    "url_brand_in_subdomain",
                    1.0,
                    brand=b["name"],
                    subdomain=sub_low[:80],
                    registered_domain=p.registered,
                )
                if any(ord(c) > 127 for c in sub_hit) or (not short and tok not in sub_hit):
                    a.add(
                        "url_homoglyph_brand", 0.8, brand=b["name"], label=sub_hit, official=b["official"][0]
                    )
                return None
            if not short and tok in path_low:
                a.add("url_brand_in_path", 1.0, brand=b["name"])
                return None
    return None


async def _nothing() -> list[dict[str, Any]]:
    return []


async def _network(p: ParsedUrl, a: Analysis, official: dict[str, Any] | None) -> None:
    settings = get_settings()
    if not settings.scan_network_enabled:
        a.check("dns_resolution", "skipped", "dns")
        a.check("tls_certificate", "skipped", "tls")
        a.check("domain_age", "skipped", "rdap")
        a.limit("network_checks_disabled")
        if official:
            a.add("official_domain", 0.8, source="registry", brand=official["name"], tls="not_checked")
        return
    ips: list[str] = []
    try:
        ips = await resolve(p.host)
        a.check("dns_resolution", "ok", "dns")
    except dns.resolver.NXDOMAIN:
        a.check("dns_resolution", "ok", "dns", detail="NXDOMAIN")
        a.add("domain_not_resolving", 1.0, source="dns", host=p.host)
    except (dns.exception.DNSException, OSError):
        a.check("dns_resolution", "error", "dns")
        a.limit("network_check_failed")
    public_ips = [ip for ip in ips if ip_is_public(ip)]
    if ips and len(public_ips) != len(ips):
        a.artifacts["dns_note"] = "resolves_to_non_public_address"
    a.artifacts["resolved_ip_count"] = len(ips)

    tls_info: dict[str, Any] | None = None
    if (p.scheme == "https" or p.scheme_missing) and public_ips:
        tls_info = await tls_certificate(p.host, public_ips[0])
        if p.scheme_missing and tls_info.get("valid") is not True:
            tls_info = None  # nobody claimed https for this address
    if tls_info:
        if tls_info.get("valid") is True:
            a.check("tls_certificate", "ok", "tls")
            age = tls_info.get("age_days")
            if age is not None and age < 14 and not official:
                a.add("tls_recent_cert", 1.0, source="tls", age_days=age, issuer=tls_info.get("issuer"))
        elif tls_info.get("valid") is False:
            a.check("tls_certificate", "ok", "tls", detail="invalid")
            a.add("tls_invalid", 1.0, source="tls", error=tls_info.get("error"))
        else:
            a.check("tls_certificate", "error", "tls")
            a.limit("network_check_failed")
        a.artifacts["tls"] = tls_info
    else:
        a.check("tls_certificate", "not_applicable", "tls")

    if official:
        tls_ok = tls_info is not None and tls_info.get("valid") is True
        a.add(
            "official_domain",
            1.0 if tls_ok else 0.7,
            source="registry",
            brand=official["name"],
            tls="valid" if tls_ok else "not_verified",
        )
        a.check("domain_age", "not_applicable", "rdap")
    elif p.domain and p.suffix and ips:
        rd = await intel.rdap_domain(p.registered)
        if rd.get("status") == "ok":
            a.check("domain_age", "ok", "rdap")
            age = rd["age_days"]
            a.artifacts["domain_age_days"] = age
            a.artifacts["domain_registered"] = rd.get("registered")
            if age > 3 * 365:
                a.add("domain_established", 1.0, source="rdap", age_days=age)
            if age < 30:
                a.add("domain_recently_registered", 1.0, source="rdap", age_days=age)
            elif age < 180:
                a.add("domain_recently_registered", 0.4, source="rdap", age_days=age)
        elif rd.get("status") == "skipped":
            a.check("domain_age", "skipped", "rdap")
        else:
            a.check("domain_age", "unavailable", "rdap")
            a.limit("domain_age_unknown")

    filters, keyed = await asyncio.gather(
        intel.dns_filters(p.host) if ips and not is_ip_literal(p.host) else _nothing(),
        intel.reputation(p.normalized),
    )
    rep = filters + keyed
    if filters:
        a.limit("dns_filters_used")
    if not any(r["status"] == "ok" for r in rep):
        a.limit("no_external_reputation")
    if rep:
        a.artifacts["reputation"] = [
            {"name": r["name"], "status": r["status"], "listed": bool(r.get("listed"))} for r in rep
        ]
    for r in rep:
        a.check(r["name"], r["status"], "external")
        if r.get("listed"):
            a.add("reputation_listed", 1.0, source="external", service=r["name"], threats=r.get("threats"))


def _ml(p: ParsedUrl, a: Analysis) -> None:
    if not get_setting("ml").get("enabled", True):
        a.check("ml_url_model", "skipped", "ml")
        return
    res = inference.predict_url(p.normalized)
    if res is None:
        a.check("ml_url_model", "unavailable", "ml")
        a.limit("ml_unavailable")
        return
    prob, version = res
    a.check("ml_url_model", "ok", "ml")
    a.artifacts["ml_url_probability"] = round(prob, 3)
    a.model_version = a.model_version or f"url:{version}"
    threshold = max(float(get_setting("ml").get("min_probability", 0.5)), inference.decision_threshold("url"))
    if prob >= threshold:
        a.add(
            "ml_url_phishing",
            (prob - threshold) / (1 - threshold) if threshold < 1 else 1.0,
            source="ml",
            probability=round(prob, 3),
            model_version=version,
        )


def looks_personal(p: ParsedUrl) -> bool:
    """One-time links (password reset, unsubscribe, invitations) carry a long token. Opening one may use it up."""
    parts = [*p.path.split("/"), *re.split(r"[&=]", p.query)]
    return any(len(x) >= 24 and re.search(r"\d", x) and re.search(r"[a-z]", x, re.I) for x in parts)


async def _open(p: ParsedUrl) -> SafeResponse:
    """A link without a scheme is tried the way a browser does: https first."""
    if p.scheme_missing:
        try:
            return await safe_get("https://" + p.normalized.split("://", 1)[1])
        except (httpx.HTTPError, OSError):
            pass
    return await safe_get(p.normalized)


async def _inspect(p: ParsedUrl, a: Analysis, official: dict[str, Any] | None) -> str | None:
    """Open the page and analyse it. Returns the address where the link ends."""
    if not get_settings().scan_network_enabled:
        a.check("http_fetch", "skipped", "http")
        a.limit("network_checks_disabled")
        a.limit("page_content_not_fetched")
        return None
    lookalike = any(f.code in LOOKALIKE_CODES for f in a.findings)
    a.limit("website_passive_only")
    try:
        resp = await asyncio.wait_for(_open(p), timeout=15)
        page = analyze_page(
            a,
            resp.url,
            resp.status,
            resp.headers,
            resp.body,
            resp.chain,
            official,
            lookalike,
            truncated=resp.truncated,
        )
        a.check("http_fetch", "ok", "http", detail=f"HTTP {resp.status}")
        a.limit("page_cloaking_possible")
        onward = client_redirect(page, resp.url) if page else None
        if onward and not same_site(host_of(onward), host_of(resp.url)):
            chain = [*resp.chain]
            try:
                resp = await asyncio.wait_for(safe_get(onward), timeout=10)
            except (BlockedTarget, httpx.HTTPError, TimeoutError, OSError):
                return None
            analyze_page(
                a,
                resp.url,
                resp.status,
                resp.headers,
                resp.body,
                [*chain, *resp.chain],
                official,
                lookalike,
                truncated=resp.truncated,
            )
        return resp.url
    except BlockedTarget as exc:
        a.check("http_fetch", "error", "http", detail=f"blocked: {exc.reason}")
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError, OSError, ValueError) as exc:
        a.check("http_fetch", "error", "http", detail=type(exc).__name__)
    a.limit("website_unreachable")
    return None


async def _destination(p: ParsedUrl, a: Analysis, final: str, official: dict[str, Any] | None) -> None:
    """The link ends on another site: that site gets the same checks, and decides what trust is left."""
    end, dp = await analyze_url(final, network=True, fetch=False)
    end_official = registry.official_brand_for(dp.host)
    a.artifacts["destination"] = {
        "host": dp.host_unicode or dp.host,
        "official_brand": end_official["name"] if end_official else None,
        "domain_age_days": end.artifacts.get("domain_age_days"),
        "domain_registered": end.artifacts.get("domain_registered"),
        "tls": end.artifacts.get("tls"),
    }
    a.check("destination", "ok", "http", detail=dp.host)
    short = p.registered in set(registry.lists()["shorteners"])
    # A copy that forwards visitors to the real bank must not borrow the bank's good name; a short link may.
    trust = {"official_domain", "domain_established"}
    a.findings.extend(f for f in end.findings if f.code not in trust or (short and end_official))
    if not end_official:
        # An official address that forwards elsewhere no longer vouches for the place where it ends.
        a.findings = [f for f in a.findings if f.code not in trust]
        if official:
            a.add("web_redirect_offdomain", 1.0, source="http", start=p.registered, final=dp.registered)
    if short:
        for f in a.findings:
            if f.code == "url_shortener":
                f.strength = min(f.strength, 0.4)  # the real address is known now


async def analyze_url(raw: str, *, network: bool = True, fetch: bool = False) -> tuple[Analysis, ParsedUrl]:
    p = parse_url(raw)
    a = Analysis()
    a.artifacts["normalized_url"] = p.normalized
    a.artifacts["host"] = p.host_unicode or p.host
    a.artifacts["registered_domain"] = p.registered
    _lexical(p, a)
    if p.scheme in ("javascript", "data", "vbscript", "file"):
        return a, p
    official = _brand(p, a)
    if official:
        a.artifacts["official_brand"] = official["name"]
        a.limit("brand_registry_unverified")
    opens = fetch and network and p.scheme in ("http", "https")
    final: str | None = None
    if network and p.host:

        async def guarded() -> None:
            try:
                await asyncio.wait_for(_network(p, a, official), timeout=12)
            except (TimeoutError, BlockedTarget):
                a.check("network", "error", "dns")
                a.limit("network_check_failed")

        if opens:
            _, final = await asyncio.gather(guarded(), _inspect(p, a, official))
        else:
            await guarded()
        if p.scheme_missing and final and final.startswith("https://"):
            a.findings = [f for f in a.findings if f.code != "url_no_https"]  # it was only assumed
        if final and not same_site(host_of(final), p.host):
            try:
                await asyncio.wait_for(_destination(p, a, final, official), timeout=12)
            except (TimeoutError, AppError):
                a.check("destination", "error", "http")
    elif official:
        a.add("official_domain", 0.7, source="registry", brand=official["name"], tls="not_checked")
    if not official:
        _ml(p, a)
    if not opens:
        if fetch and p.scheme not in ("http", "https"):
            a.check("http_fetch", "not_applicable", "http")
        a.limit("page_content_not_fetched")
        if fetch and not network:
            a.check("http_fetch", "skipped", "http")
            a.limit("network_checks_disabled")
    return a, p
