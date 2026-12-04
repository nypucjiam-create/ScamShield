"""/api/v1/reports - PDF scan reports and organization summaries (tenant-scoped, plan-gated, audited)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import VAR_DIR
from app.core.db import get_db
from app.core.deps import Principal, require_user
from app.core.errors import AppError
from app.core.timeutil import now_utc
from app.models import Organization, Report, Scan, ScanResult
from app.modules.billing.entitlements import get_entitlements, require_feature
from app.modules.dashboard.service import scope_filter, summary
from app.modules.scans.service import get_scan
from app.reports.pdf import org_summary_pdf, scan_report_pdf
from app.risk.catalog import get_indicator
from app.risk.present import result_payload

router = APIRouter(prefix="/reports", tags=["reports"])

REPORTS_DIR = VAR_DIR / "reports"
ORG_REPORT_DAYS = 90


class OrgSummaryIn(BaseModel):
    days: int = Field(30, ge=7, le=365)
    locale: str | None = Field(default=None, pattern="^(kk|ru|en)$")


def _loc(principal: Principal, requested: str | None) -> str:
    if requested in ("kk", "ru", "en"):
        return requested  # type: ignore[return-value]
    return principal.user.locale if principal.user and principal.user.locale in ("kk", "ru", "en") else "ru"


def _out(r: Report, scan: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "kind": r.kind,
        "format": r.format,
        "title": r.title,
        "locale": r.locale,
        "scan": scan,
        "scan_id": str(r.scan_id) if r.scan_id else None,
        "organization_id": str(r.organization_id) if r.organization_id else None,
        "size_bytes": r.size_bytes,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "expires_at": r.expires_at.isoformat() if r.expires_at else None,
        "download_url": f"/api/v1/reports/{r.id}/download",
    }


def _scoped(principal: Principal) -> Select[tuple[Report]]:
    q = select(Report).where(or_(Report.expires_at.is_(None), Report.expires_at > now_utc()))
    if principal.org_id is not None:
        return q.where(Report.organization_id == principal.org_id)
    return q.where(and_(Report.user_id == principal.user_id, Report.organization_id.is_(None)))


async def _save(data: bytes) -> tuple[str, int]:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / f"{uuid.uuid4().hex}.pdf"
    await asyncio.to_thread(path.write_bytes, data)
    return str(path), len(data)


@router.post("/scans/{scan_id}/pdf", status_code=201)
async def scan_pdf(
    scan_id: uuid.UUID,
    locale: str | None = Query(None, pattern="^(kk|ru|en)$"),
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ent = await get_entitlements(db, principal)
    require_feature(ent, "pdf_reports")
    scan = await get_scan(db, principal, scan_id)
    loc = _loc(principal, locale)
    payload = result_payload(scan, scan.result, loc)
    created = scan.created_at.isoformat() if scan.created_at else now_utc().isoformat()
    data = await asyncio.to_thread(
        scan_report_pdf,
        scan_type=scan.scan_type,
        created_at=created,
        input_excerpt=scan.input_excerpt,
        result=payload,
        locale=loc,
    )
    path, size = await _save(data)
    rep = Report(
        user_id=principal.user_id,
        organization_id=principal.org_id,
        scan_id=scan.id,
        kind="scan_pdf",
        format="pdf",
        title=f"{scan.scan_type} {payload['risk_score']}/100 {created[:10]}",
        locale=loc,
        file_path=path,
        size_bytes=size,
        expires_at=scan.expires_at,
    )
    db.add(rep)
    await db.flush()
    audit(
        db,
        "report.created",
        principal=principal,
        target_type="report",
        target_id=rep.id,
        organization_id=principal.org_id,
        meta={"kind": "scan_pdf"},
    )
    await db.commit()
    await db.refresh(rep)
    return _out(rep)


@router.post("/org/summary", status_code=201)
async def org_summary(
    body: OrgSummaryIn, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    if principal.org_id is None:
        raise AppError(400, "organization_required", "Select an organization (X-Org-Id) first")
    if principal.org_role not in ("owner", "admin"):
        raise AppError(403, "insufficient_org_role", "Only organization owners and admins can create reports")
    ent = await get_entitlements(db, principal)
    require_feature(ent, "org_reports")
    org = await db.get(Organization, principal.org_id)
    if org is None:
        raise AppError(404, "not_found", "organization not found")
    loc = _loc(principal, body.locale)
    since = now_utc() - timedelta(days=body.days)
    data = await summary(
        db, and_(scope_filter(principal), Scan.created_at >= since), days=body.days, include_recent=False
    )
    for t in data.get("top_indicators", []):
        try:
            ind = get_indicator(t["code"])
            t["title"] = ind["title_i18n"].get(loc) or ind["title_i18n"]["en"]
        except KeyError:
            t["title"] = t["code"]
    pdf = await asyncio.to_thread(org_summary_pdf, org_name=org.name, data=data, locale=loc)
    path, size = await _save(pdf)
    rep = Report(
        user_id=principal.user_id,
        organization_id=org.id,
        kind="org_summary_pdf",
        format="pdf",
        title=f"{org.name} - {body.days}d - {now_utc().date().isoformat()}",
        locale=loc,
        file_path=path,
        size_bytes=size,
        expires_at=now_utc() + timedelta(days=ORG_REPORT_DAYS),
    )
    db.add(rep)
    await db.flush()
    audit(
        db,
        "report.created",
        principal=principal,
        target_type="report",
        target_id=rep.id,
        organization_id=org.id,
        meta={"kind": "org_summary_pdf", "days": body.days},
    )
    await db.commit()
    await db.refresh(rep)
    return _out(rep)


@router.get("")
async def list_reports(
    limit: int = Query(50, ge=1, le=200),
    principal: Principal = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        (await db.execute(_scoped(principal).order_by(Report.created_at.desc()).limit(limit))).scalars().all()
    )
    # One query for the scans behind the listed reports, so the page can name each report plainly.
    scan_ids = {r.scan_id for r in rows if r.scan_id}
    info: dict[uuid.UUID, dict[str, Any]] = {}
    if scan_ids:
        q = (
            select(
                Scan.id, Scan.scan_type, Scan.input_excerpt, ScanResult.risk_score, ScanResult.risk_category
            )
            .outerjoin(ScanResult, ScanResult.scan_id == Scan.id)
            .where(Scan.id.in_(scan_ids))
        )
        for sid, stype, excerpt, score, cat in (await db.execute(q)).all():
            info[sid] = {
                "scan_type": stype,
                "excerpt": (excerpt or "")[:120],
                "risk_score": score,
                "risk_category": cat,
            }
    return {"items": [_out(r, info.get(r.scan_id) if r.scan_id else None) for r in rows]}


@router.get("/{report_id}/download")
async def download(
    report_id: uuid.UUID, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> FileResponse:
    rep = (await db.execute(_scoped(principal).where(Report.id == report_id))).scalar_one_or_none()
    if rep is None:
        raise AppError(404, "not_found", "report not found")
    path = Path(rep.file_path)
    if not path.is_file() or REPORTS_DIR.resolve() not in path.resolve().parents:
        raise AppError(
            410, "report_file_missing", "The report file is no longer available, please regenerate it"
        )
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"scamshield-report-{rep.id.hex[:8]}.pdf",
        headers={"Cache-Control": "no-store"},
    )


@router.delete("/{report_id}", status_code=204)
async def delete_report(
    report_id: uuid.UUID, principal: Principal = Depends(require_user), db: AsyncSession = Depends(get_db)
) -> None:
    rep = (await db.execute(_scoped(principal).where(Report.id == report_id))).scalar_one_or_none()
    if rep is None:
        raise AppError(404, "not_found", "report not found")
    if rep.user_id != principal.user_id and principal.org_role not in ("owner", "admin"):
        raise AppError(403, "forbidden", "You can only delete your own reports")
    Path(rep.file_path).unlink(missing_ok=True)
    audit(
        db,
        "report.deleted",
        principal=principal,
        target_type="report",
        target_id=rep.id,
        organization_id=rep.organization_id,
    )
    await db.delete(rep)
    await db.commit()
