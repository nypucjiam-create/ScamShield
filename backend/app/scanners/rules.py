"""YAML rule packs (regex) -> findings. Rules are data, versioned in app/data/rules/*.yaml."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.redaction import redact
from app.ml.features import normalize_text
from app.risk.engine import Analysis

RULES_DIR = Path(__file__).resolve().parent.parent / "data" / "rules"

KK_LETTERS = set("әғқңөұүһі")
KK_STOPWORDS = {
    "және",
    "сіз",
    "сізге",
    "сіздің",
    "үшін",
    "бұл",
    "мен",
    "жоқ",
    "керек",
    "арқылы",
    "шот",
    "қалай",
    "немесе",
    "болып",
    "береді",
    "жіберіңіз",
    "айтыңыз",
    "картаңыз",
    "ақша",
    "бойынша",
}
RU_STOPWORDS = {"и", "в", "на", "не", "что", "вы", "ваш", "вам", "для", "это", "по", "с", "как", "или", "код"}
EN_STOPWORDS = {"the", "and", "you", "your", "to", "of", "is", "for", "this", "please", "with", "code"}


@dataclass(frozen=True)
class Rule:
    code: str
    strength: float
    patterns: tuple[re.Pattern[str], ...]


@lru_cache(maxsize=8)
def load_pack(name: str) -> tuple[Rule, ...]:
    data = yaml.safe_load((RULES_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
    out = []
    for code, spec in data["rules"].items():
        pats = tuple(re.compile(p, re.IGNORECASE) for p in spec["patterns"])
        out.append(Rule(code, float(spec.get("strength", 1.0)), pats))
    return tuple(out)


def prepare(text: str) -> tuple[str, str]:
    low = text.lower().replace("ё", "е")
    return low, normalize_text(text)


def match_pack(
    name: str, text: str, a: Analysis, *, exclude: set[str] | None = None, source: str = "rule"
) -> list[str]:
    """Apply a rule pack; add one finding per matching rule with a redacted snippet as evidence."""
    low, norm = prepare(text)
    hits: list[str] = []
    for rule in load_pack(name):
        if exclude and rule.code in exclude:
            continue
        for pat in rule.patterns:
            m = pat.search(low) or pat.search(norm)
            if m:
                snippet = redact(m.group(0))[:80]
                a.add(rule.code, rule.strength, source=source, match=snippet)
                hits.append(rule.code)
                break
    return hits


def detect_language(text: str) -> tuple[str, float]:
    """Very small heuristic detector for kk / ru / en. Returns (lang, confidence)."""
    letters = [c for c in text.lower() if c.isalpha()]
    if not letters:
        return "unknown", 0.0
    cyr = sum(1 for c in letters if "\u0400" <= c <= "\u04ff")
    lat = sum(1 for c in letters if "a" <= c <= "z")
    kk_chars = sum(1 for c in letters if c in KK_LETTERS)
    words = set(re.findall(r"[\w']+", text.lower()))
    if cyr >= lat:
        kk_score = kk_chars + 2 * len(words & KK_STOPWORDS)
        ru_score = len(words & RU_STOPWORDS)
        lang = "kk" if kk_score >= 3 and kk_score >= ru_score else "ru"
        share = cyr / len(letters)
    else:
        lang = "en"
        share = lat / len(letters)
    conf = round(min(1.0, share * (1.0 if len(letters) >= 20 else len(letters) / 20)), 2)
    return lang, conf
