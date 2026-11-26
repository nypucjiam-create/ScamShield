"""Brand registry, reference lists and homoglyph skeletons."""

from __future__ import annotations

import unicodedata
from functools import lru_cache
from typing import Any

import idna
import tldextract
import yaml

from app.core.config import DATA_DIR
from app.core.settings_store import get_setting

_extract = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)  # bundled PSL snapshot, no network

CONFUSABLES = {
    # Cyrillic
    "а": "a",
    "е": "e",
    "ё": "e",
    "о": "o",
    "р": "p",
    "с": "c",
    "у": "y",
    "х": "x",
    "к": "k",
    "м": "m",
    "т": "t",
    "н": "h",
    "в": "b",
    "і": "i",
    "ї": "i",
    "ј": "j",
    "ѕ": "s",
    "ԁ": "d",
    "ӏ": "l",
    "ԛ": "q",
    "ԝ": "w",
    "һ": "h",
    "ү": "y",
    "ұ": "y",
    "қ": "k",
    "ң": "h",
    "ө": "o",
    "ә": "a",
    "ғ": "f",
    # Greek
    "ο": "o",
    "α": "a",
    "ν": "v",
    "ι": "i",
    "κ": "k",
    "ρ": "p",
    "τ": "t",
    "υ": "u",
    "ε": "e",
    "χ": "x",
    # Latin look-alikes
    "ɡ": "g",
    "ı": "i",
    "ł": "l",
    "ß": "b",
    # digits
    "0": "o",
    "1": "l",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
    "8": "b",
}
_SEQ = (("rn", "m"), ("vv", "w"), ("cl", "d"), ("ii", "u"))


@lru_cache
def _yaml(name: str) -> dict[str, Any]:
    with open(DATA_DIR / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def brands() -> list[dict[str, Any]]:
    items = list(_yaml("brands.yaml")["brands"])
    override = get_setting("official_domains_override") or {}
    if override:
        items = [
            {**b, "official": list(dict.fromkeys([*b["official"], *override[b["id"]]]))}
            if override.get(b["id"])
            else b
            for b in items
        ]
    return items


def lists() -> dict[str, Any]:
    return _yaml("lists.yaml")


def split_host(host: str) -> tuple[str, str, str]:
    """Return (subdomain, domain_label, suffix) using the bundled public suffix list."""
    r = _extract(host)
    return r.subdomain, r.domain, r.suffix


def registered_domain(host: str) -> str:
    _, d, s = split_host(host)
    return f"{d}.{s}" if d and s else host


def to_unicode(host: str) -> str:
    try:
        return idna.decode(host)
    except idna.IDNAError:
        try:
            return host.encode("ascii").decode("idna")
        except Exception:
            return host


def to_ascii(host: str) -> str:
    try:
        return idna.encode(host, uts46=True).decode("ascii")
    except idna.IDNAError:
        return host.encode("idna").decode("ascii")


def skeleton(text: str) -> str:
    s = unicodedata.normalize("NFKC", text.lower())
    s = "".join(CONFUSABLES.get(ch, ch) for ch in s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    for a, b in _SEQ:
        s = s.replace(a, b)
    return "".join(ch for ch in s if ch.isalnum())


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def official_brand_for(host: str) -> dict[str, Any] | None:
    h = host.lower().rstrip(".")
    for b in brands():
        for dom in b["official"]:
            if h == dom or h.endswith("." + dom):
                return b
    return None


def brand_mentions(text: str) -> list[dict[str, Any]]:
    """Brands whose tokens appear in free text (titles, display names, message bodies)."""
    low = text.lower()
    sk = skeleton(text)
    found = []
    for b in brands():
        for tok in b["tokens"]:
            if (len(tok) >= 4 and (tok in low or skeleton(tok) in sk)) or (
                len(tok) < 4 and f" {tok} " in f" {low} "
            ):
                found.append(b)
                break
    return found
