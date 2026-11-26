"""E-mail scanner: headers, sender consistency, authentication evidence, links and body.

Evidence labels:
* "header"  - reported by the receiving mail server (Authentication-Results) - not re-verified
* "dns"     - looked up live now (SPF / DMARC records)
* "dkim"    - DKIM signature cryptographically verified now (only when full raw headers are present)
Attachments are listed by name/type only and are never opened or executed.
"""

from __future__ import annotations

import asyncio
import email
import re
from email import policy
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr
from html.parser import HTMLParser
from typing import Any

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.redaction import redact
from app.risk.engine import Analysis
from app.scanners import registry, rules
from app.scanners.message_scanner import ml_text
from app.scanners.safenet import resolve_txt
from app.scanners.textutil import evaluate_links, extract_urls

MAX_EMAIL_BYTES = 2 * 1024 * 1024
DANGEROUS_EXT = {
    "exe",
    "scr",
    "js",
    "jse",
    "vbs",
    "vbe",
    "bat",
    "cmd",
    "ps1",
    "jar",
    "msi",
    "iso",
    "img",
    "lnk",
    "hta",
    "com",
    "pif",
    "cpl",
    "docm",
    "xlsm",
    "pptm",
    "html",
    "htm",
    "svg",
    "apk",
    "reg",
    "wsf",
}
ARCHIVE_EXT = {"zip", "rar", "7z", "gz", "tar"}
_AUTH_RE = re.compile(r"\b(spf|dkim|dmarc)=(\w+)", re.IGNORECASE)
_SPOOF_WORDS = (
    "bank",
    "банк",
    "security",
    "служба",
    "support",
    "поддержка",
    "egov",
    "налог",
    "kazpost",
    "казпочта",
)


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text = ""
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._text = ""

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append((self._href.strip(), " ".join(self._text.split())))
            self._href = None

    def handle_data(self, data: str) -> None:
        self.text_parts.append(data)
        if self._href is not None:
            self._text += data


def _domain(addr: str) -> str:
    return addr.rsplit("@", 1)[1].lower().strip(">") if "@" in addr else ""


def _reg(domain: str) -> str:
    return registry.registered_domain(registry.to_ascii(domain)) if domain else ""


def parse_email(raw: bytes) -> tuple[EmailMessage, bool]:
    if len(raw) > MAX_EMAIL_BYTES:
        raise AppError(
            413, "file_too_large", "E-mail is too large (max 2 MB)", extra={"max_bytes": MAX_EMAIL_BYTES}
        )
    if not raw.strip():
        raise AppError(
            422, "empty_input", "Paste the e-mail (ideally with full headers) or upload an .eml file"
        )
    msg = email.message_from_bytes(raw, policy=policy.default)
    has_headers = bool(msg.get("From") or msg.get("Received") or msg.get("Subject"))
    return msg, has_headers  # type: ignore[return-value]


def _bodies(msg: EmailMessage) -> tuple[str, str]:
    plain, html = "", ""
    try:
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_disposition() == "attachment":
                    continue
                ctype = part.get_content_type()
                if ctype == "text/plain" and not plain:
                    plain = part.get_content()
                elif ctype == "text/html" and not html:
                    html = part.get_content()
        else:
            ctype = msg.get_content_type()
            content = msg.get_content()
            if ctype == "text/html":
                html = content
            else:
                plain = content
    except (LookupError, KeyError, ValueError):
        plain = msg.get_payload(decode=False) if isinstance(msg.get_payload(), str) else ""
    return (plain or "")[:20000], (html or "")[:200000]


def _attachments(msg: EmailMessage) -> list[dict[str, Any]]:
    out = []
    for part in msg.iter_attachments() if msg.is_multipart() else []:
        name = part.get_filename() or ""
        exts = [e.lower() for e in name.split(".")[1:]]
        last = exts[-1] if exts else ""
        double = len(exts) >= 2 and exts[-2] in {"pdf", "doc", "docx", "jpg", "png", "xls", "xlsx", "txt"}
        out.append(
            {
                "filename": redact(name)[:120],
                "content_type": part.get_content_type(),
                "dangerous": last in DANGEROUS_EXT or (double and last in DANGEROUS_EXT | ARCHIVE_EXT),
                "archive": last in ARCHIVE_EXT,
            }
        )
    return out


def _check_senders(msg: EmailMessage, a: Analysis) -> str:
    display, from_addr = parseaddr(str(msg.get("From", "")))
    from_dom = _domain(from_addr)
    a.artifacts["from_domain"] = from_dom
    a.artifacts["subject"] = redact(str(msg.get("Subject", "")))[:200]
    from_official = registry.official_brand_for(registry.to_ascii(from_dom)) if from_dom else None
    if display:
        mentions = registry.brand_mentions(display)
        embedded = re.findall(r"[\w.+-]+@([\w-]+\.[\w.-]+)", display)
        foreign = [b for b in mentions if not from_official or b["id"] != from_official["id"]]
        if foreign:
            a.add(
                "email_display_name_spoof",
                1.0,
                source="header",
                display_brand=foreign[0]["name"],
                from_domain=from_dom,
            )
        elif embedded and _reg(embedded[0]) != _reg(from_dom):
            a.add(
                "email_display_name_spoof",
                0.8,
                source="header",
                display_address_domain=embedded[0],
                from_domain=from_dom,
            )
        elif any(w in display.lower() for w in _SPOOF_WORDS) and from_dom.endswith(
            (
                "gmail.com",
                "mail.ru",
                "yandex.ru",
                "yandex.kz",
                "outlook.com",
                "hotmail.com",
                "inbox.ru",
                "bk.ru",
            )
        ):
            a.add(
                "email_display_name_spoof",
                0.7,
                source="header",
                display_hint="organisation_name_on_free_mailbox",
                from_domain=from_dom,
            )
    reply = getaddresses([str(v) for v in msg.get_all("Reply-To", [])])
    for _, addr in reply:
        if addr and from_dom and _reg(_domain(addr)) != _reg(from_dom):
            a.add(
                "email_reply_to_mismatch",
                1.0,
                source="header",
                reply_to_domain=_domain(addr),
                from_domain=from_dom,
            )
            break
    rp = parseaddr(str(msg.get("Return-Path", "")))[1]
    if rp and from_dom and _reg(_domain(rp)) != _reg(from_dom):
        a.add("email_return_path_mismatch", 1.0, source="header", return_path_domain=_domain(rp))
    if from_official:
        a.artifacts["from_official_brand"] = from_official["name"]
    return from_dom


def _auth_results(msg: EmailMessage, a: Analysis) -> dict[str, str]:
    results: dict[str, str] = {}
    for hdr in msg.get_all("Authentication-Results", []) + msg.get_all("ARC-Authentication-Results", []):
        for mech, res in _AUTH_RE.findall(str(hdr)):
            results.setdefault(mech.lower(), res.lower())
    rspf = msg.get("Received-SPF")
    if rspf and "spf" not in results:
        results["spf"] = str(rspf).split()[0].lower()
    if not results:
        a.check("auth_results_header", "unavailable", "header")
        return results
    a.check("auth_results_header", "ok", "header")
    a.limit("email_reported_by_server")
    a.artifacts["authentication_results"] = results
    for mech in ("spf", "dkim", "dmarc"):
        r = results.get(mech)
        if (
            r in ("fail", "softfail", "permerror", "temperror")
            if mech == "spf"
            else r in ("fail", "permerror")
        ):
            a.add(f"email_{mech}_fail", 1.0 if r in ("fail", "permerror") else 0.6, source="header", result=r)
    if all(results.get(m) == "pass" for m in ("spf", "dkim", "dmarc")):
        a.add("email_auth_pass", 1.0, source="header")
    return results


async def _dns_checks(from_dom: str, a: Analysis) -> None:
    if not from_dom:
        a.check("dmarc_dns", "not_applicable", "dns")
        return
    org = _reg(from_dom) or from_dom
    try:
        dmarc, spf = await asyncio.wait_for(
            asyncio.gather(resolve_txt(f"_dmarc.{org}"), resolve_txt(org)), timeout=6
        )
    except Exception as exc:  # noqa: BLE001 - DNS failures become a limitation
        a.check("dmarc_dns", "error", "dns", detail=type(exc).__name__)
        a.limit("network_check_failed")
        return
    a.check("dmarc_dns", "ok", "dns")
    dmarc_rec = next((r for r in dmarc if r.lower().startswith("v=dmarc1")), None)
    spf_rec = next((r for r in spf if r.lower().startswith("v=spf1")), None)
    a.artifacts["dns"] = {
        "domain": org,
        "dmarc": dmarc_rec[:200] if dmarc_rec else None,
        "spf": spf_rec[:200] if spf_rec else None,
    }
    if not dmarc_rec:
        a.add("email_no_dmarc_record", 1.0, source="dns", domain=org)


def _dkim_verify(raw: bytes, a: Analysis) -> None:
    try:
        import dkim

        ok = dkim.verify(raw, timeout=5)
    except Exception as exc:  # noqa: BLE001
        a.check("dkim_verify", "error", "dkim", detail=type(exc).__name__)
        return
    a.check("dkim_verify", "ok", "dkim")
    a.artifacts["dkim_verified"] = bool(ok)
    if not ok:
        a.add(
            "email_dkim_fail",
            0.6,
            source="dkim",
            note="signature did not verify (content may have been altered by copy/paste)",
        )


def _link_mismatch(links: list[tuple[str, str]], a: Analysis) -> None:
    for href, text in links:
        if not href.lower().startswith(("http://", "https://")):
            continue
        shown = extract_urls(text)
        if not shown:
            continue
        try:
            import httpx

            href_host = (httpx.URL(href).host or "").lower()
            shown_url = shown[0] if "://" in shown[0] else "http://" + shown[0]
            shown_host = (httpx.URL(shown_url).host or "").lower()
        except Exception:  # noqa: BLE001, S112
            continue
        if href_host and shown_host and _reg(href_host) != _reg(registry.to_ascii(shown_host)):
            a.add("email_link_text_mismatch", 1.0, shown=shown_host[:80], actual=href_host[:80])
            return


async def analyze_email(raw: bytes, *, network: bool = True, locale: str = "en") -> Analysis:
    msg, has_headers = parse_email(raw)
    a = Analysis()
    net = network and get_settings().scan_network_enabled
    if not has_headers:
        a.limit("email_headers_partial")
        body_plain, body_html = raw.decode("utf-8", "replace")[:20000], ""
        from_dom = ""
        a.check("sender_headers", "unavailable", "header")
    else:
        a.check("sender_headers", "ok", "header")
        from_dom = _check_senders(msg, a)
        _auth_results(msg, a)
        if not msg.get("Received"):
            a.limit("email_headers_partial")
        body_plain, body_html = _bodies(msg)
        atts = _attachments(msg)
        a.artifacts["attachments"] = atts
        if atts:
            a.limit("attachments_not_opened")
            bad = [x for x in atts if x["dangerous"]]
            if bad:
                a.add("email_dangerous_attachment", 1.0, files=[x["filename"] for x in bad][:5])
            elif any(x["archive"] for x in atts):
                a.add(
                    "email_dangerous_attachment", 0.5, files=[x["filename"] for x in atts if x["archive"]][:5]
                )
        if net:
            await _dns_checks(from_dom, a)
            if msg.get("DKIM-Signature") and msg.get("Received"):
                await asyncio.to_thread(_dkim_verify, raw, a)
        else:
            a.check("dmarc_dns", "skipped", "dns")
            a.limit("network_checks_disabled")
    parser = _Links()
    if body_html:
        try:
            parser.feed(body_html)
        except Exception:  # noqa: BLE001, S110
            pass
    _link_mismatch(parser.links, a)
    text = (str(msg.get("Subject", "")) + "\n" if has_headers else "") + (
        body_plain or " ".join(" ".join(parser.text_parts).split())
    )
    text = text[:5000]
    hrefs = [h for h, _ in parser.links if h.lower().startswith(("http://", "https://"))]
    urls = list(dict.fromkeys(hrefs + extract_urls(text)))
    if text.strip():
        hits = rules.match_pack("message", text, a)
        a.check("rules_message", "ok", "rule", detail=f"{len(hits)} rule(s) matched")
        ml_text(text, a)
    await evaluate_links(urls, a, network=net, locale=locale)
    return a
