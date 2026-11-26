"""Scan orchestration: entitlements -> analysis -> atomic quota -> persistence (redacted) -> notifications."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Awaitable, Callable
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import Principal
from app.core.errors import AppError
from app.core.redaction import excerpt
from app.core.settings_store import flag
from app.core.timeutil import next_kz_midnight_utc, now_utc
from app.llm.explain import flag_injection, maybe_llm_explain
from app.models import DetectedThreat, ModelVersion, Notification, Scan, ScanResult
from app.modules.billing.entitlements import (
    Entitlements,
    consume_quota,
    get_entitlements,
    require_feature,
    require_module,
    usage_today,
)
from app.risk.engine import Analysis, assess

MODULE_FLAGS = {"website": "website_scanner", "email": "email_scanner", "ad": "ad_scanner"}


def network_enabled() -> bool:
    return get_settings().scan_network_enabled


def pick_locale(principal: Principal, requested: str | None) -> str:
    if requested in ("kk", "ru", "en"):
        return requested  # type: ignore[return-value]
    if principal.user is not None and principal.user.locale in ("kk", "ru", "en"):
        return principal.user.locale
    return "ru"


def digest(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


async def precheck(db: AsyncSession, principal: Principal, scan_type: str, amount: int = 1) -> Entitlements:
    if principal.kind == "guest" and not flag("guest_scans"):
        raise AppError(401, "login_required", "Please sign in to scan")
    fl = MODULE_FLAGS.get(scan_type)
    if fl and not flag(fl):
        raise AppError(503, "module_disabled", "This scanner is temporarily disabled")
    ent = await get_entitlements(db, principal)
    if principal.kind == "api_key":
        require_feature(ent, "api_access")  # org downgraded from Business -> keys stop working
    require_module(ent, scan_type)
    if principal.kind != "guest":
        used = await usage_today(db, principal.subject_key)
        if used + amount > ent.daily_scan_limit:
            raise AppError(
                429,
                "quota_exceeded",
                "Daily limit reached for your plan",
                extra={
                    "limit": ent.daily_scan_limit,
                    "reset_at": next_kz_midnight_utc().isoformat(),
                    "plan": ent.plan_code,
                },
            )
    return ent


async def _model_version_id(db: AsyncSession, tag: str | None) -> uuid.UUID | None:
    if not tag or ":" not in tag:
        return None
    task, version = tag.split(":", 1)
    return (
        await db.execute(
            select(ModelVersion.id).where(ModelVersion.task == task, ModelVersion.version == version).limit(1)
        )
    ).scalar_one_or_none()


async def persist(
    db: AsyncSession,
    principal: Principal,
    ent: Entitlements,
    scan_type: str,
    result: dict[str, Any],
    *,
    input_hash: str,
    input_excerpt: str,
    source_meta: dict[str, Any],
    locale: str,
) -> Scan:
    days = int(ent.get("history_days", 7) or 7)
    scan = Scan(
        user_id=principal.user_id,
        organization_id=principal.org_id,
        api_key_id=principal.api_key.id if principal.api_key else None,
        scan_type=scan_type,
        input_hash=input_hash,
        input_excerpt=input_excerpt,
        source_meta=source_meta,
        status="completed",
        locale=locale,
        expires_at=now_utc() + timedelta(days=days),
    )
    db.add(scan)
    await db.flush()
    artifacts = dict(result["artifacts"])
    artifacts["_meta"] = {
        "planned": result["checks"]["planned"],
        "completed": result["checks"]["completed"],
        "coverage_ratio": result["evidence_coverage_ratio"],
        "model_version": result["model_version"],
    }
    res = ScanResult(
        scan_id=scan.id,
        risk_score=result["risk_score"],
        risk_category=result["risk_category"],
        evidence_coverage=result["evidence_coverage"],
        indicators=result["indicators"],
        data_sources=result["data_sources"],
        limitations=result["limitation_keys"],
        recommendations=result["recommendation_keys"],
        artifacts=artifacts,
        explanation=result["explanation"],
        explanation_source=result["explanation_source"],
        model_version_id=await _model_version_id(db, result["model_version"]),
        engine_version=result["engine_version"],
    )
    for ind in result["indicators"]:
        res.detected.append(
            DetectedThreat(
                indicator_code=ind["code"],
                category=ind["category"],
                weight_applied=Decimal(str(ind["weight"])),
                strength=Decimal(str(ind["strength"])),
                source=ind["source"][:16],
                evidence=ind["evidence"],
            )
        )
    db.add(res)
    if principal.user is not None and result["risk_category"] in ("high", "critical"):
        db.add(
            Notification(
                user_id=principal.user.id,
                type="high_risk_scan",
                severity="danger" if result["risk_category"] == "critical" else "warning",
                title_key="notifications.high_risk_scan",
                params={
                    "scan_type": scan_type,
                    "risk_score": result["risk_score"],
                    "risk_category": result["risk_category"],
                },
                link=f"/app/scans/{scan.id}",
            )
        )
    return scan


async def execute_scan(
    db: AsyncSession,
    principal: Principal,
    scan_type: str,
    run: Callable[[], Awaitable[Analysis]],
    *,
    locale: str,
    input_for_hash: bytes | str,
    input_text_for_excerpt: str | Callable[[Analysis], str],
    source_meta: dict[str, Any] | None = None,
    ent: Entitlements | None = None,
) -> dict[str, Any]:
    ent = ent or await precheck(db, principal, scan_type)
    if principal.kind == "guest":
        await consume_quota(db, principal, ent)
    analysis = await run()
    result = assess(analysis, scan_type, locale)
    if callable(input_text_for_excerpt):
        input_text_for_excerpt = input_text_for_excerpt(analysis)
    flag_injection(result, input_text_for_excerpt, locale)
    await maybe_llm_explain(
        result, input_text=input_text_for_excerpt, locale=locale, allowed=bool(ent.get("ai_advanced"))
    )
    quota: dict[str, Any] = {
        "limit": ent.daily_scan_limit,
        "reset_at": next_kz_midnight_utc().isoformat(),
        "plan": ent.plan_code,
    }
    if principal.kind == "guest":
        await db.rollback()
        return {
            "id": None,
            "stored": False,
            "created_at": now_utc().isoformat(),
            "input_excerpt": excerpt(input_text_for_excerpt, 300),
            "result": result,
            "quota": quota,
        }
    used = await consume_quota(db, principal, ent)
    scan = await persist(
        db,
        principal,
        ent,
        scan_type,
        result,
        input_hash=digest(input_for_hash),
        input_excerpt=excerpt(input_text_for_excerpt, 500),
        source_meta=source_meta or {},
        locale=locale,
    )
    await db.commit()
    quota["used"] = used
    return {
        "id": str(scan.id),
        "stored": True,
        "created_at": scan.created_at.isoformat() if scan.created_at else now_utc().isoformat(),
        "input_excerpt": scan.input_excerpt,
        "result": result,
        "quota": quota,
    }


# ------------------------------------------------------------------ history


def scoped_scans(principal: Principal) -> Select[tuple[Scan]]:
    """Tenant-isolated base query. Org context -> org scans; personal context -> own personal scans."""
    q = select(Scan).where(Scan.expires_at > now_utc())
    if principal.org_id is not None:
        return q.where(Scan.organization_id == principal.org_id)
    if principal.user is None:
        raise AppError(401, "unauthorized", "Authentication required")
    return q.where(and_(Scan.user_id == principal.user.id, Scan.organization_id.is_(None)))


async def get_scan(db: AsyncSession, principal: Principal, scan_id: uuid.UUID) -> Scan:
    scan = (await db.execute(scoped_scans(principal).where(Scan.id == scan_id))).unique().scalar_one_or_none()
    if scan is None or scan.result is None:
        raise AppError(404, "not_found", "scan not found")
    return scan


def can_delete(principal: Principal, scan: Scan) -> bool:
    if principal.org_id is not None:
        if principal.kind == "api_key":
            return False
        return principal.org_role in ("owner", "admin") or scan.user_id == principal.user_id
    return scan.user_id == principal.user_id


async def delete_scan(db: AsyncSession, principal: Principal, scan: Scan) -> None:
    if not can_delete(principal, scan):
        raise AppError(403, "forbidden", "You can only delete your own scans")
    audit(
        db,
        "scan.deleted",
        principal=principal,
        target_type="scan",
        target_id=scan.id,
        meta={"scan_type": scan.scan_type},
    )
    await db.delete(scan)
    await db.commit()
