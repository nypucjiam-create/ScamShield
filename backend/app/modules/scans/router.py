"""/api/v1/scans - scanners, history (filter/search/delete) and CSV export."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, date, datetime, time
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import Principal, get_principal, require_authenticated
from app.core.errors import AppError
from app.models import Scan, ScanResult
from app.modules.billing.entitlements import require_feature
from app.modules.scans import service as svc
from app.modules.scans.schemas import BulkScanIn, MessageScanIn, UrlScanIn
from app.risk.engine import Analysis
from app.risk.present import result_payload
from app.scanners.ad_scanner import analyze_ad
from app.scanners.email_scanner import MAX_EMAIL_BYTES, analyze_email
from app.scanners.images import MAX_IMAGE_BYTES
from app.scanners.message_scanner import analyze_message, validate_text
from app.scanners.qr_scanner import analyze_qr
from app.scanners.url_scanner import analyze_url, parse_url
from app.scanners.website_scanner import analyze_website

router = APIRouter(prefix="/scans", tags=["scans"])


async def _read_upload(file: UploadFile | None, limit: int) -> bytes | None:
    if file is None:
        return None
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "file_too_large", "File is too large", extra={"max_bytes": limit})
    return data or None


@router.post("/url")
async def scan_url(
    body: UrlScanIn, principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)
):
    loc = svc.pick_locale(principal, body.locale)
    parsed = parse_url(body.url)  # validate before consuming anything

    async def run() -> Analysis:
        a, _ = await analyze_url(body.url, network=svc.network_enabled(), fetch=True)
        return a

    return await svc.execute_scan(
        db,
        principal,
        "url",
        run,
        locale=loc,
        input_for_hash=parsed.normalized,
        input_text_for_excerpt=parsed.normalized,
        source_meta={"host": parsed.host_unicode or parsed.host},
    )


@router.post("/message")
async def scan_message(
    body: MessageScanIn, principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)
):
    loc = svc.pick_locale(principal, body.locale)
    text = validate_text(body.text)

    async def run() -> Analysis:
        return await analyze_message(text, network=svc.network_enabled(), locale=loc)

    return await svc.execute_scan(
        db,
        principal,
        "message",
        run,
        locale=loc,
        input_for_hash=text,
        input_text_for_excerpt=text,
        source_meta={"characters": len(text)},
    )


@router.post("/website")
async def scan_website(
    body: UrlScanIn, principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)
):
    loc = svc.pick_locale(principal, body.locale)
    parsed = parse_url(body.url)

    async def run() -> Analysis:
        return await analyze_website(body.url, network=svc.network_enabled(), locale=loc)

    return await svc.execute_scan(
        db,
        principal,
        "website",
        run,
        locale=loc,
        input_for_hash=parsed.normalized,
        input_text_for_excerpt=parsed.normalized,
        source_meta={"host": parsed.host_unicode or parsed.host},
    )


@router.post("/qr")
async def scan_qr(
    file: UploadFile = File(...),
    locale: str | None = Form(None),
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
):
    loc = svc.pick_locale(principal, locale)
    data = await _read_upload(file, MAX_IMAGE_BYTES)
    if not data:
        raise AppError(422, "empty_file", "The uploaded file is empty")
    ent = await svc.precheck(db, principal, "qr")

    async def run() -> Analysis:
        return await analyze_qr(data, network=svc.network_enabled(), locale=loc)

    def qr_excerpt(a: Analysis) -> str:
        payloads = a.artifacts.get("payloads") or []
        return "QR: " + (" | ".join(p["payload"] for p in payloads) if payloads else "[no QR code found]")

    return await svc.execute_scan(
        db,
        principal,
        "qr",
        run,
        locale=loc,
        input_for_hash=data,
        input_text_for_excerpt=qr_excerpt,
        source_meta={
            "filename_ext": (file.filename or "").rsplit(".", 1)[-1][:8].lower(),
            "bytes": len(data),
        },
        ent=ent,
    )


@router.post("/email")
async def scan_email(
    raw: str | None = Form(None),
    file: UploadFile | None = File(None),
    locale: str | None = Form(None),
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
):
    loc = svc.pick_locale(principal, locale)
    data = await _read_upload(file, MAX_EMAIL_BYTES)
    if data is None:
        if not raw or not raw.strip():
            raise AppError(422, "empty_input", "Paste the e-mail or upload an .eml file")
        data = raw.encode("utf-8")
        if len(data) > MAX_EMAIL_BYTES:
            raise AppError(413, "file_too_large", "E-mail is too large (max 2 MB)")

    async def run() -> Analysis:
        return await analyze_email(data, network=svc.network_enabled(), locale=loc)

    preview = data[:4000].decode("utf-8", "replace")
    subj = next((ln[8:].strip() for ln in preview.splitlines() if ln.lower().startswith("subject:")), "")
    return await svc.execute_scan(
        db,
        principal,
        "email",
        run,
        locale=loc,
        input_for_hash=data,
        input_text_for_excerpt=("Subject: " + subj) if subj else preview[:300],
        source_meta={"bytes": len(data), "uploaded": file is not None},
    )


@router.post("/ad")
async def scan_ad(
    text: str | None = Form(None),
    category: str = Form("other"),
    price: float | None = Form(None),
    market_price: float | None = Form(None),
    file: UploadFile | None = File(None),
    locale: str | None = Form(None),
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
):
    loc = svc.pick_locale(principal, locale)
    if text and len(text) > 5000:
        raise AppError(422, "input_too_long", "Text is too long (max 5000 characters)")
    image = await _read_upload(file, MAX_IMAGE_BYTES)
    if not (text and text.strip()) and not image:
        raise AppError(422, "empty_input", "Provide the advertisement text or a screenshot")

    async def run() -> Analysis:
        return await analyze_ad(
            text,
            image,
            category=category,
            price=price,
            market_price=market_price,
            network=svc.network_enabled(),
            locale=loc,
        )

    return await svc.execute_scan(
        db,
        principal,
        "ad",
        run,
        locale=loc,
        input_for_hash=(text or "").encode() + (image or b""),
        input_text_for_excerpt=text or "[screenshot]",
        source_meta={
            "category": category,
            "has_image": image is not None,
            "price": price,
            "market_price": market_price,
        },
    )


@router.post("/bulk")
async def scan_bulk(
    body: BulkScanIn,
    principal: Principal = Depends(require_authenticated),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.billing.entitlements import get_entitlements

    ent = await get_entitlements(db, principal)
    require_feature(ent, "bulk_max")
    if len(body.items) > int(ent.get("bulk_max", 0)):
        raise AppError(
            422, "bulk_too_large", "Too many items for your plan", extra={"max": ent.get("bulk_max")}
        )
    loc = svc.pick_locale(principal, body.locale)
    out = []
    for item in body.items:
        try:
            if item.type == "url":
                parsed = parse_url(item.value)
                ent_i = await svc.precheck(db, principal, "url")

                async def run_url(v: str = item.value) -> Analysis:
                    a, _ = await analyze_url(v, network=svc.network_enabled())
                    return a

                r = await svc.execute_scan(
                    db,
                    principal,
                    "url",
                    run_url,
                    locale=loc,
                    ent=ent_i,
                    input_for_hash=parsed.normalized,
                    input_text_for_excerpt=parsed.normalized,
                    source_meta={"bulk": True},
                )
            else:
                text = validate_text(item.value)
                ent_i = await svc.precheck(db, principal, "message")

                async def run_msg(v: str = text) -> Analysis:
                    return await analyze_message(v, network=svc.network_enabled(), locale=loc)

                r = await svc.execute_scan(
                    db,
                    principal,
                    "message",
                    run_msg,
                    locale=loc,
                    ent=ent_i,
                    input_for_hash=text,
                    input_text_for_excerpt=text,
                    source_meta={"bulk": True},
                )
            out.append(
                {
                    "ok": True,
                    "id": r["id"],
                    "risk_score": r["result"]["risk_score"],
                    "risk_category": r["result"]["risk_category"],
                }
            )
        except AppError as exc:
            await db.rollback()
            out.append({"ok": False, "error": exc.code})
            if exc.code == "quota_exceeded":
                break
    return {"items": out}


# ------------------------------------------------------------------ history


def _filtered(
    principal: Principal,
    type_: str | None,
    category: str | None,
    q: str | None,
    date_from: date | None,
    date_to: date | None,
    min_score: int | None,
):
    stmt = svc.scoped_scans(principal).join(ScanResult, ScanResult.scan_id == Scan.id)
    if type_:
        stmt = stmt.where(Scan.scan_type.in_([t for t in type_.split(",") if t][:6]))
    if category:
        stmt = stmt.where(ScanResult.risk_category.in_([c for c in category.split(",") if c][:5]))
    if q:
        esc = q[:100].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(Scan.input_excerpt.ilike(f"%{esc}%", escape="\\"))
    if date_from:
        stmt = stmt.where(Scan.created_at >= datetime.combine(date_from, time.min, tzinfo=UTC))
    if date_to:
        stmt = stmt.where(Scan.created_at <= datetime.combine(date_to, time.max, tzinfo=UTC))
    if min_score is not None:
        stmt = stmt.where(ScanResult.risk_score >= min_score)
    return stmt


def _item(scan: Scan, principal: Principal, locale: str) -> dict[str, Any]:
    r = scan.result
    assert r is not None
    from app.risk.present import localize_indicators

    top = localize_indicators([i for i in r.indicators if i.get("kind") == "risk"][:3], locale)
    return {
        "id": str(scan.id),
        "scan_type": scan.scan_type,
        "created_at": scan.created_at.isoformat(),
        "expires_at": scan.expires_at.isoformat() if scan.expires_at else None,
        "input_excerpt": scan.input_excerpt[:200],
        "risk_score": r.risk_score,
        "risk_category": r.risk_category,
        "evidence_coverage": r.evidence_coverage,
        "top_indicators": [{"code": i["code"], "title": i["title"]} for i in top],
        "mine": scan.user_id is not None and scan.user_id == principal.user_id,
        "via_api": scan.api_key_id is not None,
    }


@router.get("")
async def list_scans(
    type: str | None = Query(None, max_length=64),
    category: str | None = Query(None, max_length=64),
    q: str | None = Query(None, max_length=100),
    date_from: date | None = None,
    date_to: date | None = None,
    min_score: int | None = Query(None, ge=0, le=100),
    page: int = Query(1, ge=1, le=10000),
    page_size: int = Query(20, ge=1, le=100),
    locale: str | None = Query(None),
    principal: Principal = Depends(require_authenticated),
    db: AsyncSession = Depends(get_db),
):
    loc = svc.pick_locale(principal, locale)
    stmt = _filtered(principal, type, category, q, date_from, date_to, min_score)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (
        (
            await db.execute(
                stmt.order_by(Scan.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
            )
        )
        .unique()
        .scalars()
        .all()
    )
    return {
        "items": [_item(s, principal, loc) for s in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def _csv_safe(value: Any) -> str:
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/export.csv")
async def export_csv(
    type: str | None = Query(None, max_length=64),
    category: str | None = Query(None, max_length=64),
    q: str | None = Query(None, max_length=100),
    date_from: date | None = None,
    date_to: date | None = None,
    min_score: int | None = Query(None, ge=0, le=100),
    principal: Principal = Depends(require_authenticated),
    db: AsyncSession = Depends(get_db),
):
    stmt = _filtered(principal, type, category, q, date_from, date_to, min_score)
    rows = (await db.execute(stmt.order_by(Scan.created_at.desc()).limit(5000))).unique().scalars().all()
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf)
    w.writerow(
        [
            "id",
            "created_at",
            "scan_type",
            "risk_score",
            "risk_category",
            "evidence_coverage",
            "indicators",
            "input_excerpt_redacted",
        ]
    )
    for s in rows:
        r = s.result
        assert r is not None
        w.writerow(
            [
                _csv_safe(x)
                for x in (
                    s.id,
                    s.created_at.isoformat(),
                    s.scan_type,
                    r.risk_score,
                    r.risk_category,
                    r.evidence_coverage,
                    " ".join(i["code"] for i in r.indicators if i.get("kind") == "risk"),
                    s.input_excerpt[:300],
                )
            ]
        )
    audit(db, "scans.exported_csv", principal=principal, meta={"rows": len(rows)})
    await db.commit()
    name = f"scamshield-history-{datetime.now(UTC):%Y%m%d}.csv"
    return StreamingResponse(
        iter([buf.getvalue().encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/{scan_id}")
async def get_scan(
    scan_id: uuid.UUID,
    locale: str | None = Query(None),
    principal: Principal = Depends(require_authenticated),
    db: AsyncSession = Depends(get_db),
):
    loc = svc.pick_locale(principal, locale)
    scan = await svc.get_scan(db, principal, scan_id)
    assert scan.result is not None
    return {
        "id": str(scan.id),
        "stored": True,
        "created_at": scan.created_at.isoformat(),
        "expires_at": scan.expires_at.isoformat() if scan.expires_at else None,
        "input_excerpt": scan.input_excerpt,
        "source_meta": scan.source_meta,
        "mine": scan.user_id == principal.user_id,
        "can_delete": svc.can_delete(principal, scan),
        "result": result_payload(scan, scan.result, loc),
    }


@router.delete("/{scan_id}", status_code=204)
async def delete_scan(
    scan_id: uuid.UUID,
    principal: Principal = Depends(require_authenticated),
    db: AsyncSession = Depends(get_db),
):
    scan = await svc.get_scan(db, principal, scan_id)
    await svc.delete_scan(db, principal, scan)
    return Response(status_code=204)
