"""Runtime-configurable settings stored in the system_settings table, cached in memory."""

from __future__ import annotations

import copy
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

DEFAULTS: dict[str, dict[str, Any]] = {
    "risk_thresholds": {
        "value": {"low": 20, "moderate": 40, "suspicious": 60, "high": 80},
        "description": "Upper bound (inclusive) of each risk category. Initial product assumption.",
    },
    "retention_days": {
        "value": {"free": 7, "pro": 90, "business": 365},
        "description": "How long scan history is kept per plan before automatic deletion.",
    },
    "guest_limits": {
        "value": {"daily_scans": 3, "modules": ["url", "message"]},
        "description": "Anonymous visitors (results are not stored).",
    },
    "ml": {
        "value": {"weight_cap": 0.6, "min_probability": 0.5, "enabled": True},
        "description": "How much an ML classifier may contribute to the risk score.",
    },
    "feature_flags": {
        "value": {
            "guest_scans": True,
            "assistant": True,
            "website_scanner": True,
            "email_scanner": True,
            "ad_scanner": True,
            "rdap_lookup": True,
            "external_reputation": True,
            "llm_explanations": True,
        },
        "description": "Kill switches for modules.",
    },
    "official_domains_override": {
        "value": {},
        "description": "Admin additions to the official brand-domain registry: {brand_id: [domains]}.",
    },
}

_cache: dict[str, Any] = {k: copy.deepcopy(v["value"]) for k, v in DEFAULTS.items()}


def get_setting(key: str) -> Any:
    return copy.deepcopy(_cache.get(key, DEFAULTS.get(key, {}).get("value")))


def set_cached(key: str, value: Any) -> None:
    _cache[key] = copy.deepcopy(value)


def reset_cache() -> None:
    _cache.clear()
    _cache.update({k: copy.deepcopy(v["value"]) for k, v in DEFAULTS.items()})


async def load_settings(db: AsyncSession) -> None:
    from app.models import SystemSetting

    rows = (await db.execute(select(SystemSetting))).scalars().all()
    for row in rows:
        if key_is_known(row.key):
            merged = get_setting(row.key)
            if isinstance(merged, dict) and isinstance(row.value, dict):
                merged.update(row.value)
                set_cached(row.key, merged)
            else:
                set_cached(row.key, row.value)


def key_is_known(key: str) -> bool:
    return key in DEFAULTS


def flag(name: str) -> bool:
    return bool(get_setting("feature_flags").get(name, False))
