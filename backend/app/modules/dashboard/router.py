"""/api/v1/dashboard - personal or organization (X-Org-Id) summary from real aggregates."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Principal, require_user
from app.modules.billing.entitlements import get_entitlements, usage_today
from app.modules.dashboard.service import scope_filter, summary
from app.modules.scans.service import pick_locale
from app.risk.catalog import get_indicator

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
async def dashboard_summary(
    days: int = Query(30, ge=7, le=90),
    locale: str | None = Query(None),
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    data = await summary(db, scope_filter(principal), days=days)
    ent = await get_entitlements(db, principal)
    loc = pick_locale(principal, locale)
    for row in data["top_indicators"]:
        try:
            row["title"] = get_indicator(row["code"])["title_i18n"].get(loc) or row["code"]
        except KeyError:
            row["title"] = row["code"]
    data["scope"] = "organization" if principal.org_id else "personal"
    data["plan"] = {"code": ent.plan_code, "name": ent.plan_name}
    data["usage"] = {
        "scans_today": await usage_today(db, principal.subject_key),
        "daily_limit": ent.daily_scan_limit,
    }
    return data
