"""Runtime indicator catalog: DB rows (admin-tuned) layered over the static defaults."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.risk.indicators import STATIC_CATALOG

_cache: dict[str, dict[str, Any]] = {}


async def load_catalog(db: AsyncSession) -> None:
    from app.models import ThreatIndicator

    rows = (await db.execute(select(ThreatIndicator))).scalars().all()
    _cache.clear()
    for r in rows:
        _cache[r.code] = {
            "code": r.code,
            "category": r.category,
            "kind": r.kind,
            "default_weight": float(r.default_weight),
            "severity": r.severity,
            "enabled": r.enabled,
            "title_i18n": r.title_i18n,
            "description_i18n": r.description_i18n,
            "recommendation_keys": r.recommendation_keys,
        }


def get_indicator(code: str) -> dict[str, Any]:
    if code in _cache:
        return _cache[code]
    if code in STATIC_CATALOG:
        return STATIC_CATALOG[code]
    raise KeyError(f"Unknown indicator code: {code}")


def known_codes() -> set[str]:
    return set(STATIC_CATALOG) | set(_cache)
