"""Feature extraction shared by training (ml/*.py) and online inference. Keep deterministic."""

from __future__ import annotations

import math
import re
from collections import Counter
from urllib.parse import urlsplit

URL_FEATURE_NAMES = [
    "len_url",
    "len_host",
    "len_path",
    "n_dots",
    "n_hyphens",
    "n_digits_host",
    "n_subdomains",
    "has_ip",
    "has_at",
    "is_https",
    "n_params",
    "n_pct",
    "entropy_host",
    "has_punycode",
    "n_keywords",
    "tld_suspicious",
    "digit_ratio",
    "path_depth",
    "has_port",
    "len_longest_label",
    "n_special",
]

_KEYWORDS = (
    "login",
    "signin",
    "verify",
    "secure",
    "account",
    "update",
    "confirm",
    "bonus",
    "prize",
    "gift",
    "pay",
    "wallet",
    "bank",
    "refund",
    "delivery",
    "parcel",
    "free",
    "unlock",
    "auth",
    "password",
)
_SUSPICIOUS_TLDS = {
    "top",
    "xyz",
    "icu",
    "click",
    "link",
    "live",
    "online",
    "site",
    "website",
    "shop",
    "store",
    "buzz",
    "rest",
    "cfd",
    "sbs",
    "cyou",
    "monster",
    "quest",
    "support",
    "help",
    "cc",
    "tk",
    "ml",
    "ga",
    "cf",
    "gq",
    "pw",
    "ws",
    "zip",
    "mov",
    "lol",
    "bond",
    "win",
    "bid",
    "vip",
}
_IP_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


def _entropy(s: str) -> float:
    if not s:
        return 0.0
    counts = Counter(s)
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def url_features(url: str) -> list[float]:
    u = url.strip()
    if "://" not in u:
        u = "http://" + u
    try:
        parts = urlsplit(u)
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        parts = urlsplit("http://invalid")
        host, port = "", None
    path = parts.path or ""
    labels = [x for x in host.split(".") if x]
    tld = labels[-1] if labels else ""
    low = u.lower()
    digits_host = sum(ch.isdigit() for ch in host)
    return [
        float(len(u)),
        float(len(host)),
        float(len(path)),
        float(host.count(".")),
        float(host.count("-")),
        float(digits_host),
        float(max(0, len(labels) - 2)),
        float(bool(_IP_RE.match(host)) or ":" in host),
        float("@" in parts.netloc),
        float(parts.scheme == "https"),
        float(len([p for p in parts.query.split("&") if p])),
        float(low.count("%")),
        _entropy(host),
        float("xn--" in host),
        float(sum(k in low for k in _KEYWORDS)),
        float(tld in _SUSPICIOUS_TLDS),
        digits_host / max(1, len(host)),
        float(path.count("/")),
        float(port is not None),
        float(max((len(x) for x in labels), default=0)),
        float(sum(low.count(c) for c in "~_=&!$*")),
    ]


_URL_TOKEN = re.compile(r"https?://\S+|www\.\S+", re.I)
_PHONE_TOKEN = re.compile(r"(?:\+?7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}")
_NUM_TOKEN = re.compile(r"\d+")
_SPACE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """Lowercase and replace volatile entities with placeholder tokens (urls, phones, numbers)."""
    t = text.lower()
    t = _URL_TOKEN.sub(" urltoken ", t)
    t = _PHONE_TOKEN.sub(" phonetoken ", t)
    t = _NUM_TOKEN.sub(" numtoken ", t)
    t = t.replace("ё", "е")
    return _SPACE.sub(" ", t).strip()
