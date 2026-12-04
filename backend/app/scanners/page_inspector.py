"""What the opened page really contains: forms, requested data, scripts, redirects, files and text.

Works on bytes that SafeNet already fetched. Nothing is executed, submitted or written to disk.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

from app.risk.engine import Analysis
from app.scanners import registry, rules

SECURITY_HEADERS = (
    "strict-transport-security",
    "content-security-policy",
    "x-frame-options",
    "x-content-type-options",
    "referrer-policy",
)
LOOKALIKE_CODES = ("url_lookalike_brand", "url_homoglyph_brand", "url_brand_in_subdomain")
SECRETS = {"password", "card", "otp", "iin", "seed"}

# Letters on both sides are not allowed, so "pan" does not match "company" and "card" not "discard".
_FIELDS: dict[str, re.Pattern[str]] = {
    "card": re.compile(
        r"cc-?(number|exp|csc|name)|card[-_ ]?(num|no|holder|cvv)|cardnumber|номер карты|карта нөмірі"
        r"|(?<![a-zа-я])(cvv2?|cvc2?|csc|pan|card|карт[аы])(?![a-zа-я])",
        re.I,
    ),
    "otp": re.compile(
        r"one-time-code|(?<![a-z])(otp|sms|2fa|tan)(?![a-z])|(sms|смс|verification|confirm)[-_ ]?(code|код)"
        r"|код (из|подтвержд)|растау коды",
        re.I,
    ),
    "iin": re.compile(r"(?<![a-zа-я])(iin|иин|жсн)(?![a-zа-я])|passport|паспорт|удостоверени", re.I),
    "seed": re.compile(
        r"(seed|recovery|secret|mnemonic)[-_ ]?phrase|mnemonic|private[-_ ]?key|сид[- ]?фраз", re.I
    ),
    "phone": re.compile(r"(?<![a-z])(tel|phone|msisdn|mobile)(?![a-z])|телефон", re.I),
}
_EXFIL = re.compile(r"api\.telegram\.org/bot|discord(?:app)?\.com/api/webhooks", re.I)
_OBFUSCATED = re.compile(
    r"eval\s*\(\s*(?:function\s*\(\s*p\s*,\s*a\s*,\s*c|atob|unescape|decodeURIComponent|String\.fromCharCode)"
    r"|document\.write\s*\(\s*(?:unescape|atob|decodeURIComponent)"
    r"|(?:\\x[0-9a-f]{2}){60}",
    re.I,
)
_HEX_NAME = re.compile(r"_0x[0-9a-f]{4,8}\b")
_ANTI_INSPECT = re.compile(
    r"oncontextmenu\s*=\s*[\"']?return false|disable-?devtool|keyCode\s*={2,3}\s*123"
    r"|(?:setInterval|while)[^;]{0,60}debugger",
    re.I,
)
_JS_REDIRECT = re.compile(
    r"(?:(?:window|document|top|self|parent)\.)?location(?:\.href)?\s*=\s*[\"'](https?://[^\"'\s]{4,500})[\"']"
    r"|location\.(?:replace|assign)\s*\(\s*[\"'](https?://[^\"'\s]{4,500})[\"']",
    re.I,
)
_META_REFRESH = re.compile(r"^\s*(\d+)\s*[;,]\s*url\s*=\s*[\"']?([^\"'>\s]+)", re.I)
_PARKED = re.compile(
    r"domain (?:is )?for sale|buy this domain|this domain (?:is parked|may be for sale)|parked (?:free|domain)"
    r"|sedoparking|parkingcrew|домен (?:продается|продаётся|припаркован)|купить этот домен",
    re.I,
)
EXECUTABLE_EXT = (
    ".apk",
    ".xapk",
    ".apks",
    ".exe",
    ".msi",
    ".scr",
    ".bat",
    ".cmd",
    ".ps1",
    ".vbs",
    ".jar",
    ".dmg",
    ".pkg",
    ".iso",
    ".img",
    ".lnk",
    ".hta",
)
_EXECUTABLE_TYPES = (
    "application/vnd.android.package-archive",
    "application/x-msdownload",
    "application/x-msi",
    "application/x-dosexec",
    "application/vnd.microsoft.portable-executable",
    "application/java-archive",
    "application/x-apple-diskimage",
    "application/x-ms-shortcut",
    "application/hta",
)
_MAGIC = ((b"MZ", "Windows program"), (b"\x7fELF", "Linux program"))
# Rules for messages that stay meaningful on a web page.
_TEXT_CODES = {
    "msg_otp_request",
    "msg_card_data_request",
    "msg_safe_account",
    "msg_prize",
    "msg_advance_payment",
    "msg_delivery_fee",
    "msg_investment_lure",
    "msg_job_lure",
    "msg_remote_access_app",
}
_NOT_TEXT = {"script", "style", "noscript", "template", "svg"}
# Tag managers and ad networks put a hidden frame on half of the web.
_COMMON_FRAMES = {"googletagmanager.com", "doubleclick.net", "google.com", "facebook.com", "yandex.ru"}


def host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def join(base: str, ref: str) -> str:
    try:
        return urljoin(base, ref)
    except ValueError:
        return ""


def same_site(a: str, b: str) -> bool:
    return bool(a) and registry.registered_domain(a) == registry.registered_domain(b)


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.lang = ""
        self.base = ""
        self.forms: list[dict[str, Any]] = []
        self.loose: set[str] = set()  # fields outside of any form: kits often submit them with a script
        self.password_inputs = 0
        self.card_inputs = 0
        self.scripts = 0
        self.iframes = 0
        self.hidden_iframes: list[str] = []
        self.resources: list[str] = []
        self.links: list[str] = []
        self.meta_refresh = ""
        self.code: list[str] = []
        self.text: list[str] = []
        self._code_len = 0
        self._text_len = 0
        self._form: dict[str, Any] | None = None
        self._skip = ""  # the not-text element that is open now
        self._in_title = False
        self._label = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = {k.lower(): (v or "") for k, v in attrs}
        if tag in _NOT_TEXT and not self._skip:
            self._skip = tag
        if tag == "html":
            self.lang = d.get("lang", "")[:12]
        elif tag == "title":
            self._in_title = not self.title and not self._skip
        elif tag == "base":
            self.base = self.base or d.get("href", "")[:500]
        elif tag == "meta" and d.get("http-equiv", "").lower() == "refresh":
            self.meta_refresh = self.meta_refresh or d.get("content", "")[:600]
        elif tag == "form":
            self._form = {
                "action": d.get("action", "")[:500],
                "method": d.get("method", "get").lower()[:6],
                "fields": set(),
            }
            self.forms.append(self._form)
        elif tag in ("input", "textarea", "select"):
            self._input(d)
        elif tag == "script":
            self.scripts += 1
            if d.get("src"):
                self._resource(d["src"])
        elif tag == "iframe":
            self._iframe(d)
        elif tag == "img" and d.get("src"):
            self._resource(d["src"])
        elif tag == "link" and d.get("href") and re.search(r"icon|stylesheet", d.get("rel", ""), re.I):
            self._resource(d["href"])
        elif tag == "a" and d.get("href") and len(self.links) < 500:
            self.links.append(d["href"][:500])
        for k in ("oncontextmenu", "onload", "onsubmit", "onclick"):
            if d.get(k):
                self._add_code(f"{k}={d[k]}")

    def _resource(self, ref: str) -> None:
        if len(self.resources) < 600 and not ref.startswith("data:"):
            self.resources.append(ref[:500])

    def _iframe(self, d: dict[str, str]) -> None:
        self.iframes += 1
        style = d.get("style", "").replace(" ", "").lower()
        tiny = d.get("width", "").strip("px ") in ("0", "1") or d.get("height", "").strip("px ") in ("0", "1")
        if d.get("src") and (
            tiny or "display:none" in style or "visibility:hidden" in style or "left:-" in style
        ):
            self.hidden_iframes.append(d["src"][:500])

    def _input(self, d: dict[str, str]) -> None:
        itype = d.get("type", "text").lower()
        if itype in ("hidden", "submit", "button", "checkbox", "radio", "search", "image", "reset"):
            return
        found = self._form["fields"] if self._form is not None else self.loose
        blob = " ".join(
            [d.get(k, "")[:200] for k in ("name", "id", "autocomplete", "placeholder", "aria-label")]
            + [self._label]
        )
        if itype == "password":
            self.password_inputs += 1
            found.add("password")
        for kind, pat in _FIELDS.items():
            if pat.search(blob):
                found.add(kind)
                if kind == "card":
                    self.card_inputs += 1
        self._label = ""

    def handle_endtag(self, tag: str) -> None:
        if tag == self._skip:
            self._skip = ""
        if tag == "title":
            self._in_title = False
        elif tag == "form":
            self._form = None

    def _add_code(self, code: str) -> None:
        if self._code_len < 400_000:
            self.code.append(code)
            self._code_len += len(code)

    def handle_data(self, data: str) -> None:
        if self._in_title:
            if len(self.title) < 300:
                self.title += data
        elif self._skip == "script":
            self._add_code(data)
        elif not self._skip:
            t = " ".join(data.split())
            if t:
                self._label = t[-60:]
                if self._text_len < 60_000:
                    self.text.append(t)
                    self._text_len += len(t)


def parse_page(html: str) -> PageParser:
    p = PageParser()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001, S110
        pass
    p.title = " ".join(p.title.split())[:200]
    return p


def decode(body: bytes, ctype: str) -> str:
    charset = ""
    if "charset=" in ctype:
        charset = ctype.split("charset=", 1)[1].split(";")[0].strip(" \"'")
    if not charset:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4096], re.I)
        charset = m.group(1).decode("ascii", "replace") if m else "utf-8"
    try:
        return body.decode(charset, "replace")
    except LookupError:
        return body.decode("utf-8", "replace")


def is_html(body: bytes, ctype: str) -> bool:
    return "html" in ctype or body.lstrip()[:15].lower().startswith((b"<!doctype", b"<html"))


def client_redirect(page: PageParser, url: str) -> str | None:
    """Where the page itself would send a browser at once (meta refresh, or a script on a near-empty page)."""
    target = ""
    m = _META_REFRESH.match(page.meta_refresh)
    if m and int(m.group(1)) <= 10:
        target = join(url, m.group(2))
    elif sum(len(t) for t in page.text) < 400 and not page.forms:
        js = _JS_REDIRECT.search("\n".join(page.code))
        if js:
            target = js.group(1) or js.group(2)
    return target if target.startswith(("http://", "https://")) else None


def file_kind(url: str, headers: dict[str, str], body: bytes) -> str | None:
    """Name of the program the link would download, or None."""
    ctype = headers.get("content-type", "").split(";")[0].strip().lower()
    if is_html(body, ctype):
        return None
    m = re.search(r"filename\*?=(?:utf-8'')?[\"']?([^\"';]+)", headers.get("content-disposition", ""), re.I)
    name = (m.group(1) if m else urlsplit(url).path.rsplit("/", 1)[-1]).strip()[:120]
    if ctype in _EXECUTABLE_TYPES:
        return name or ctype
    for magic, label in _MAGIC:
        if body.startswith(magic) and not ctype.startswith("text/"):
            return name or label
    return name if name.lower().endswith(EXECUTABLE_EXT) else None


def record_http(
    a: Analysis, url: str, status: int, headers: dict[str, str], chain: list[dict[str, Any]]
) -> None:
    a.artifacts["http"] = {
        "final_url": url[:300],
        "status": status,
        "redirects": max(0, len(chain) - 1),
        "chain": [{"url": c["url"][:200], "status": c["status"]} for c in chain],
        "ip": chain[-1].get("ip") if chain else None,
        "server": headers.get("server", "")[:60] or None,
    }


def analyze_page(
    a: Analysis,
    url: str,
    status: int,
    headers: dict[str, str],
    body: bytes,
    chain: list[dict[str, Any]],
    official: dict[str, Any] | None,
    lookalike: bool,
    *,
    truncated: bool = False,
) -> PageParser | None:
    """`official` is the brand of the address the person submitted; the final address is judged on its own."""
    final_host = host_of(url)
    start_host = host_of(chain[0]["url"]) if chain else final_host
    record_http(a, url, status, headers, chain)
    if start_host and final_host and not same_site(start_host, final_host):
        a.add(
            "web_redirect_offdomain",
            1.0,
            source="http",
            start=registry.registered_domain(start_host),
            final=registry.registered_domain(final_host),
        )
    missing = [h for h in SECURITY_HEADERS if h not in headers]
    a.artifacts["missing_security_headers"] = missing
    if len(missing) >= 3:
        a.add("web_missing_security_headers", 1.0, source="http", missing=missing)
    if status in (404, 410) or status >= 500:
        a.add("web_dead_page", 1.0, source="http", status=status)

    trusted = registry.official_brand_for(final_host)
    ctype = headers.get("content-type", "").lower()
    program = file_kind(url, headers, body)
    if program:
        a.add("web_program_download", 0.5 if trusted else 1.0, source="http", file=program)
    if program or not is_html(body, ctype):
        a.artifacts["content_type"] = ctype[:80]
        return None

    page = parse_page(decode(body, ctype))
    base = (join(url, page.base) if page.base else "") or url
    text = " ".join(page.text)
    code = "\n".join(page.code)
    asked: set[str] = set(page.loose)
    forms: list[dict[str, Any]] = []
    offsite: list[str] = []
    for f in page.forms:
        asked |= f["fields"]
        target = host_of(join(base, f["action"])) if f["action"] else final_host
        away = bool(target) and not same_site(target, final_host)
        if away and f["fields"] & SECRETS:
            offsite.append(target)
        if f["fields"] and len(forms) < 5:
            forms.append(
                {"fields": sorted(f["fields"]), "target": target if away else None, "method": f["method"]}
            )
    res_hosts = {host_of(join(base, r)) for r in page.resources}
    external = sorted(
        {registry.registered_domain(h) for h in res_hosts if h and not same_site(h, final_host)}
    )
    a.artifacts["page"] = {
        "title": page.title,
        "lang": page.lang,
        "words": len(text.split()),
        "forms": len(page.forms),
        "password_inputs": page.password_inputs,
        "card_inputs": page.card_inputs,
        "scripts": page.scripts,
        "iframes": page.iframes,
        "links": len(page.links),
        "asks": sorted(asked - {"phone"}),
        "form_targets": forms,
        "external_domains": external[:8],
        "truncated": truncated,
    }
    a.check("page_content", "ok", "http")
    if page.scripts and len(text) < 200 and not page.forms:
        a.limit("page_js_rendered")

    redirect = client_redirect(page, base)
    if redirect and host_of(redirect) and not same_site(host_of(redirect), final_host):
        a.add(
            "web_client_redirect",
            0.4 if trusted else 1.0,
            source="http",
            start=registry.registered_domain(final_host),
            final=registry.registered_domain(host_of(redirect)),
        )
    if trusted:
        return page  # the brand's own site may ask for its own data; content rules would only add noise
    _content_rules(a, page, base, url, final_host, text, code, asked, offsite, external, lookalike)
    return page


def _posing_as(
    a: Analysis, page: PageParser, base: str, text: str, secrets: set[str]
) -> dict[str, Any] | None:
    """The brand that the page presents itself as, with the evidence recorded."""
    mentions = registry.brand_mentions(page.title) if page.title else []
    posing: dict[str, Any] | None = mentions[0] if mentions else None
    if posing:
        a.add("web_brand_title_mismatch", 1.0, source="http", brand=posing["name"], title=page.title[:120])
    if not secrets:
        return posing
    low = text.lower()
    for b in registry.brands():
        n = max((low.count(t) for t in b["tokens"] if len(t) >= 4), default=0)
        if n >= 3 and b["category"] != "global" and posing in (None, b):
            posing = b
            a.add("web_brand_in_text", min(1.0, n / 6), source="http", brand=b["name"], mentions=n)
            break
    for r in page.resources:
        host = host_of(join(base, r))
        b = registry.official_brand_for(host) if host else None
        if b and b["category"] != "global":
            a.add("web_brand_assets", 1.0, source="http", brand=b["name"], host=host)
            posing = posing or b
            break
    return posing


def _content_rules(
    a: Analysis,
    page: PageParser,
    base: str,
    url: str,
    final_host: str,
    text: str,
    code: str,
    asked: set[str],
    offsite: list[str],
    external: list[str],
    lookalike: bool,
) -> None:
    secrets = asked & SECRETS
    posing = _posing_as(a, page, base, text, secrets)
    disguised = lookalike or posing is not None
    brand = posing["name"] if posing else None

    if page.password_inputs:
        if url.startswith("http://"):
            a.add("web_password_form_http", 1.0, source="http")
        if disguised:
            a.add("web_password_form_lookalike", 1.0, source="http", brand=brand)
    if "card" in asked:
        a.add("web_card_form", 1.0 if disguised else 0.5, source="http")
    if "otp" in asked:
        a.add("web_otp_form", 1.0 if disguised or "card" in asked else 0.4, source="http")
    if "iin" in asked:
        a.add("web_id_form", 1.0 if disguised or "card" in asked else 0.4, source="http")
    if "seed" in asked:
        a.add("web_seed_form", 1.0, source="http")
    if "card" in asked and secrets & {"password", "otp", "iin"}:
        a.add("web_data_combo", 1.0, source="http", asks=sorted(secrets))
    if offsite:
        a.add("web_form_offdomain", 1.0, source="http", host=offsite[0])
    m = _EXFIL.search(code)
    if m:
        a.add("web_exfil_bot", 1.0, source="http", service=m.group(0)[:40])
    if _OBFUSCATED.search(code) or len(_HEX_NAME.findall(code)) >= 20:
        a.add("web_obfuscated_code", 1.0 if secrets else 0.4, source="http")
    if _ANTI_INSPECT.search(code):
        a.add("web_anti_inspection", 1.0 if secrets else 0.4, source="http")
    frames = [
        h for h in (host_of(join(base, s)) for s in page.hidden_iframes) if h and not same_site(h, final_host)
    ]
    frames = [h for h in frames if registry.registered_domain(h) not in _COMMON_FRAMES]
    if frames:
        a.add("web_hidden_frame", 1.0, source="http", host=frames[0])
    if _PARKED.search(text[:5000] + " " + " ".join(external)):
        a.add("web_parked", 1.0, source="http")
    files = [
        p
        for p in (urlsplit(join(base, u)).path for u in page.links)
        if p.lower().endswith(EXECUTABLE_EXT[:6])
    ]
    if files:
        a.add(
            "web_program_link",
            1.0 if disguised else 0.5,
            source="http",
            file=files[0].rsplit("/", 1)[-1][:80],
        )
    probe = Analysis()
    rules.match_pack("message", text[:8000], probe, source="http")
    hits = [f for f in probe.findings if f.code in _TEXT_CODES]
    # One phrase is everyday language on a shop page. Two different lures, or a lure beside a form, are not.
    if hits and (len({f.code for f in hits}) >= 2 or secrets or disguised):
        for f in hits:
            a.add(f.code, f.strength * 0.5, source="http", **f.evidence)
