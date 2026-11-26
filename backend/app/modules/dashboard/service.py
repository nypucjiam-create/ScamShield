"""Aggregates for dashboards. Everything is computed from real rows with SQL (no mock numbers)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from app.core.deps import Principal
from app.core.timeutil import kz_today, now_utc
from app.models import DetectedThreat, Scan, ScanResult

CATEGORIES = ("low", "moderate", "suspicious", "high", "critical")
TYPES = ("url", "message", "qr", "website", "email", "ad")


def scope_filter(principal: Principal) -> ColumnElement[bool]:
    base = Scan.expires_at > now_utc()
    if principal.org_id is not None:
        return and_(base, Scan.organization_id == principal.org_id)
    assert principal.user is not None
    return and_(base, Scan.user_id == principal.user.id, Scan.organization_id.is_(None))


async def summary(
    db: AsyncSession, where: ColumnElement[bool], *, days: int = 30, include_recent: bool = True
) -> dict[str, Any]:
    now = now_utc()
    since = now - timedelta(days=days)
    high = ScanResult.risk_category.in_(("high", "critical"))

    tot = (
        await db.execute(
            select(
                func.count(Scan.id),
                func.coalesce(func.sum(case((high, 1), else_=0)), 0),
                func.coalesce(func.avg(ScanResult.risk_score), 0),
                func.coalesce(func.sum(case((Scan.created_at >= now - timedelta(days=7), 1), else_=0)), 0),
            )
            .select_from(Scan)
            .join(ScanResult, ScanResult.scan_id == Scan.id)
            .where(where)
        )
    ).one()
    by_cat = dict(
        (
            await db.execute(
                select(ScanResult.risk_category, func.count())
                .select_from(Scan)
                .join(ScanResult, ScanResult.scan_id == Scan.id)
                .where(where)
                .group_by(ScanResult.risk_category)
            )
        ).all()
    )
    by_type = dict(
        (
            await db.execute(
                select(Scan.scan_type, func.count())
                .select_from(Scan)
                .join(ScanResult, ScanResult.scan_id == Scan.id)
                .where(where)
                .group_by(Scan.scan_type)
            )
        ).all()
    )
    day = func.date(func.timezone("Asia/Almaty", Scan.created_at)).label("day")
    series_rows = (
        await db.execute(
            select(day, func.count(), func.sum(case((high, 1), else_=0)))
            .select_from(Scan)
            .join(ScanResult, ScanResult.scan_id == Scan.id)
            .where(where, Scan.created_at >= since)
            .group_by(day)
            .order_by(day)
        )
    ).all()
    series_map = {r[0].isoformat(): (int(r[1]), int(r[2] or 0)) for r in series_rows}
    today = kz_today()
    series = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        c, h = series_map.get(d, (0, 0))
        series.append({"date": d, "scans": c, "high_risk": h})
    top = (
        await db.execute(
            select(DetectedThreat.indicator_code, DetectedThreat.category, func.count().label("n"))
            .join(ScanResult, ScanResult.id == DetectedThreat.scan_result_id)
            .join(Scan, Scan.id == ScanResult.scan_id)
            .where(where, Scan.created_at >= since)
            .group_by(DetectedThreat.indicator_code, DetectedThreat.category)
            .order_by(func.count().desc())
            .limit(8)
        )
    ).all()
    out: dict[str, Any] = {
        "period_days": days,
        "totals": {
            "scans": int(tot[0]),
            "high_risk": int(tot[1]),
            "avg_score": round(float(tot[2]), 1),
            "last_7_days": int(tot[3]),
        },
        "by_category": {c: int(by_cat.get(c, 0)) for c in CATEGORIES},
        "by_type": {t: int(by_type.get(t, 0)) for t in TYPES},
        "series": series,
        "top_indicators": [{"code": r[0], "category": r[1], "count": int(r[2])} for r in top],
    }
    if include_recent:
        recent = (
            await db.execute(
                select(
                    Scan.id,
                    Scan.scan_type,
                    Scan.created_at,
                    Scan.input_excerpt,
                    ScanResult.risk_score,
                    ScanResult.risk_category,
                )
                .join(ScanResult, ScanResult.scan_id == Scan.id)
                .where(where)
                .order_by(Scan.created_at.desc())
                .limit(5)
            )
        ).all()
        out["recent"] = [
            {
                "id": str(r[0]),
                "scan_type": r[1],
                "created_at": r[2],
                "input_excerpt": r[3][:120],
                "risk_score": r[4],
                "risk_category": r[5],
            }
            for r in recent
        ]
    return out
