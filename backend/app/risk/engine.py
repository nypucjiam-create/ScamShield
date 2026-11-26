"""Deterministic risk engine: noisy-OR aggregation of weighted, explainable indicators."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.core.settings_store import get_setting
from app.risk import limitations as lim
from app.risk import recommendations as recs
from app.risk.catalog import get_indicator

ENGINE_VERSION = "1.0.0"
CATEGORIES = ("low", "moderate", "suspicious", "high", "critical")
VERIFIED_SOURCES = {"dns", "tls", "rdap", "external", "registry", "http", "dkim"}


@dataclass
class Finding:
    code: str
    strength: float = 1.0
    evidence: dict[str, Any] = field(default_factory=dict)
    source: str = "rule"  # rule | ml | dns | tls | rdap | external | registry | header | http | dkim | ocr


@dataclass
class Analysis:
    findings: list[Finding] = field(default_factory=list)
    planned: int = 0
    completed: int = 0
    data_sources: list[dict[str, Any]] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)
    model_version: str | None = None

    def add(self, code: str, strength: float = 1.0, source: str = "rule", **evidence: Any) -> None:
        self.findings.append(Finding(code, max(0.0, min(1.0, strength)), evidence, source))

    def check(self, name: str, status: str, kind: str = "rule", detail: str | None = None) -> None:
        """Record a planned check. status: ok | skipped | unavailable | error | not_applicable."""
        if status != "not_applicable":
            self.planned += 1
            if status == "ok":
                self.completed += 1
        entry: dict[str, Any] = {"name": name, "status": status, "kind": kind}
        if detail:
            entry["detail"] = detail[:200]
        self.data_sources.append(entry)

    def limit(self, key: str) -> None:
        if key not in self.limitations:
            self.limitations.append(key)

    def merge(self, other: Analysis, *, include_checks: bool = True) -> None:
        self.findings.extend(other.findings)
        if include_checks:
            self.planned += other.planned
            self.completed += other.completed
            self.data_sources.extend(other.data_sources)
        for key in other.limitations:
            self.limit(key)


def categorize(score: int) -> str:
    t = get_setting("risk_thresholds")
    if score <= t["low"]:
        return "low"
    if score <= t["moderate"]:
        return "moderate"
    if score <= t["suspicious"]:
        return "suspicious"
    if score <= t["high"]:
        return "high"
    return "critical"


def coverage_label(planned: int, completed: int) -> tuple[str, float]:
    ratio = completed / planned if planned else 0.0
    if ratio >= 0.85:
        return "high", ratio
    if ratio >= 0.5:
        return "medium", ratio
    return "low", ratio


def _dedupe(findings: list[Finding]) -> list[Finding]:
    best: dict[str, Finding] = {}
    for f in findings:
        cur = best.get(f.code)
        if cur is None or f.strength > cur.strength:
            best[f.code] = f
    return list(best.values())


_HEADLINES = {
    "low": {
        "en": "Low risk: no significant warning signs were found in the checks performed.",
        "ru": "Низкий риск: в выполненных проверках существенных признаков угрозы не найдено.",
        "kk": "Төмен тәуекел: орындалған тексерулерде елеулі қауіп белгілері табылмады.",
    },
    "moderate": {
        "en": "Moderate risk: some warning signs were found. Verify before acting.",
        "ru": "Умеренный риск: найдены отдельные признаки угрозы. Проверьте, прежде чем действовать.",
        "kk": "Орташа тәуекел: кейбір қауіп белгілері табылды. Әрекет етпес бұрын тексеріңіз.",
    },
    "suspicious": {
        "en": "Suspicious: several warning signs typical of fraud were found.",
        "ru": "Подозрительно: найдено несколько признаков, типичных для мошенничества.",
        "kk": "Күдікті: алаяқтыққа тән бірнеше белгі табылды.",
    },
    "high": {
        "en": "High risk: strong signs of fraud or phishing were found.",
        "ru": "Высокий риск: найдены сильные признаки мошенничества или фишинга.",
        "kk": "Жоғары тәуекел: алаяқтықтың немесе фишингтің күшті белгілері табылды.",
    },
    "critical": {
        "en": "Critical risk: this matches well-known fraud patterns. Do not proceed.",
        "ru": "Критический риск: это совпадает с известными схемами мошенничества. Не продолжайте.",
        "kk": "Сыни тәуекел: бұл белгілі алаяқтық схемаларына сәйкес. Жалғастырмаңыз.",
    },
}
_MAIN = {"en": "Main signals", "ru": "Основные признаки", "kk": "Негізгі белгілер"}
_COVER = {
    "en": "Evidence coverage: {label} ({done} of {total} checks completed) - this is not a probability.",
    "ru": "Полнота проверки: {label} (выполнено {done} из {total}) - это не вероятность.",
    "kk": "Тексеру толықтығы: {label} ({total} ішінен {done} орындалды) - бұл ықтималдық емес.",
}
_COVER_LABEL = {
    "high": {"en": "high", "ru": "высокая", "kk": "жоғары"},
    "medium": {"en": "medium", "ru": "средняя", "kk": "орташа"},
    "low": {"en": "low", "ru": "низкая", "kk": "төмен"},
}


def template_explanation(
    category: str, indicators: list[dict[str, Any]], cov: str, planned: int, completed: int, locale: str
) -> str:
    loc = locale if locale in ("en", "ru", "kk") else "en"
    parts = [_HEADLINES[category][loc]]
    top = [i["title"] for i in indicators if i["kind"] == "risk" and i["contribution"] >= 1][:4]
    if top:
        parts.append(f"{_MAIN[loc]}: " + "; ".join(top) + ".")
    parts.append(_COVER[loc].format(label=_COVER_LABEL[cov][loc], done=completed, total=planned))
    return " ".join(parts)


def assess(analysis: Analysis, scan_type: str, locale: str = "ru") -> dict[str, Any]:
    loc = locale if locale in ("en", "ru", "kk") else "en"
    ml_cfg = get_setting("ml")
    ml_cap = float(ml_cfg.get("weight_cap", 0.6))
    keep_risk = 1.0
    keep_mit = 1.0
    rows: list[dict[str, Any]] = []
    for f in _dedupe(analysis.findings):
        try:
            ind = get_indicator(f.code)
        except KeyError:
            continue
        if not ind.get("enabled", True):
            continue
        w = float(ind["default_weight"])
        if f.source == "ml":
            if not ml_cfg.get("enabled", True):
                continue
            w = min(w, ml_cap)
        c = w * f.strength
        if ind["kind"] == "mitigation":
            keep_mit *= 1 - c
        else:
            keep_risk *= 1 - c
        rows.append(
            {
                "code": f.code,
                "category": ind["category"],
                "kind": ind["kind"],
                "severity": ind["severity"],
                "title": ind["title_i18n"].get(loc) or ind["title_i18n"]["en"],
                "description": ind["description_i18n"].get(loc) or ind["description_i18n"]["en"],
                "strength": round(f.strength, 3),
                "weight": round(w, 3),
                "raw": c,
                "source": f.source,
                "verified": f.source in VERIFIED_SOURCES,
                "evidence": f.evidence,
                "recommendation_keys": ind.get("recommendation_keys", []),
            }
        )
    raw_score = 100 * (1 - keep_risk)
    score = int(round(raw_score * keep_mit))
    score = max(0, min(100, score))
    # Contribution in points (approximate marginal share of the final score, for display ordering).
    risk_raw_total = sum(r["raw"] for r in rows if r["kind"] != "mitigation") or 1.0
    for r in rows:
        if r["kind"] == "mitigation":
            r["contribution"] = -round(raw_score * r["raw"], 1)
        else:
            r["contribution"] = round(raw_score * keep_mit * r["raw"] / risk_raw_total, 1)
        r.pop("raw")
    rows.sort(key=lambda r: (r["kind"] == "mitigation", -abs(r["contribution"])))

    category = categorize(score)
    cov, ratio = coverage_label(analysis.planned, analysis.completed)
    limitations = ["not_a_guarantee", *analysis.limitations]
    rec_keys: list[str] = []
    for r in rows:
        if r["kind"] == "risk" and r["contribution"] >= 1:
            rec_keys.extend(r["recommendation_keys"])
    if category in ("low", "moderate") and not rec_keys:
        rec_keys.append("general_low")
    if category in ("high", "critical"):
        rec_keys.append("report_fraud")
    for r in rows:
        r.pop("recommendation_keys")
    return {
        "scan_type": scan_type,
        "risk_score": score,
        "risk_category": category,
        "indicators": rows,
        "evidence_coverage": cov,
        "evidence_coverage_ratio": round(ratio, 2),
        "checks": {"planned": analysis.planned, "completed": analysis.completed},
        "data_sources": analysis.data_sources,
        "limitations": lim.render(limitations, loc),
        "limitation_keys": limitations,
        "recommendations": recs.render(rec_keys, loc),
        "recommendation_keys": list(dict.fromkeys(rec_keys)),
        "explanation": template_explanation(category, rows, cov, analysis.planned, analysis.completed, loc),
        "explanation_source": "template",
        "artifacts": analysis.artifacts,
        "model_version": analysis.model_version,
        "engine_version": ENGINE_VERSION,
        "assessed_at": datetime.now(UTC).isoformat(),
    }


def noisy_or(contributions: list[float]) -> float:
    return 100 * (1 - math.prod(1 - c for c in contributions))
