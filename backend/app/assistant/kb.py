"""Curated knowledge base + deterministic TF-IDF retrieval (works with no LLM configured)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

KB_PATH = Path(__file__).resolve().parent.parent / "data" / "kb" / "articles.yaml"
LOCALES = ("en", "ru", "kk")
MIN_SCORE = 0.06


@lru_cache(maxsize=1)
def articles() -> list[dict[str, Any]]:
    data = yaml.safe_load(KB_PATH.read_text(encoding="utf-8")) or {}
    return list(data.get("articles", []))


def _doc(a: dict[str, Any], loc: str) -> str:
    part = a.get(loc) or a["en"]
    kws = " ".join(a.get("keywords", []))
    return " ".join([part["title"], part["title"], kws, kws, part["body"]]).lower()


@lru_cache(maxsize=3)
def _index(loc: str) -> tuple[TfidfVectorizer, Any]:
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    mat = vec.fit_transform([_doc(a, loc) for a in articles()])
    return vec, mat


def article(aid: str, locale: str) -> dict[str, str] | None:
    loc = locale if locale in LOCALES else "en"
    for a in articles():
        if a["id"] == aid:
            part = a.get(loc) or a["en"]
            return {"id": a["id"], "title": part["title"], "body": part["body"].strip()}
    return None


def search(query: str, locale: str, k: int = 3) -> list[dict[str, Any]]:
    """Top-k articles for the query in the locale; exact keyword hits (any language) get a boost."""
    loc = locale if locale in LOCALES else "en"
    q = (query or "").lower().strip()
    if not q:
        return []
    vec, mat = _index(loc)
    scores = cosine_similarity(vec.transform([q]), mat)[0]
    for i, a in enumerate(articles()):
        if any(kw.lower() in q for kw in a.get("keywords", [])):
            scores[i] += 0.25
    ranked = sorted(range(len(scores)), key=lambda i: -scores[i])[:k]
    out = []
    for i in ranked:
        if scores[i] < MIN_SCORE:
            continue
        a = article(articles()[i]["id"], loc)
        if a:
            out.append({**a, "score": round(float(scores[i]), 3)})
    return out
