"""Render a stored ScanResult in any UI locale (titles, limitations, recommendations, explanation)."""

from __future__ import annotations

from typing import Any

from app.models import Scan, ScanResult
from app.risk import limitations as lim
from app.risk import recommendations as recs
from app.risk.catalog import get_indicator
from app.risk.engine import template_explanation


def localize_indicators(rows: list[dict[str, Any]], locale: str) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        r = dict(r)
        try:
            ind = get_indicator(r["code"])
            r["title"] = ind["title_i18n"].get(locale) or ind["title_i18n"]["en"]
            r["description"] = ind["description_i18n"].get(locale) or ind["description_i18n"]["en"]
        except KeyError:
            pass
        out.append(r)
    return out


def result_payload(scan: Scan, res: ScanResult, locale: str) -> dict[str, Any]:
    loc = locale if locale in ("en", "ru", "kk") else "en"
    meta = res.artifacts.get("_meta", {})
    indicators = localize_indicators(res.indicators, loc)
    planned = int(meta.get("planned", 0))
    completed = int(meta.get("completed", 0))
    explanation = res.explanation
    if res.explanation_source == "template" or loc != scan.locale:
        explanation = template_explanation(
            res.risk_category, indicators, res.evidence_coverage, planned, completed, loc
        )
    return {
        "scan_type": scan.scan_type,
        "risk_score": res.risk_score,
        "risk_category": res.risk_category,
        "indicators": indicators,
        "evidence_coverage": res.evidence_coverage,
        "evidence_coverage_ratio": meta.get("coverage_ratio", 0),
        "checks": {"planned": planned, "completed": completed},
        "data_sources": res.data_sources,
        "limitations": lim.render(res.limitations, loc),
        "limitation_keys": res.limitations,
        "recommendations": recs.render(res.recommendations, loc),
        "recommendation_keys": res.recommendations,
        "explanation": explanation,
        "explanation_source": res.explanation_source if loc == scan.locale else "template",
        "artifacts": {k: v for k, v in res.artifacts.items() if k != "_meta"},
        "model_version": meta.get("model_version"),
        "engine_version": res.engine_version,
        "assessed_at": res.created_at.isoformat() if res.created_at else None,
    }
