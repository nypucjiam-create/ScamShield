from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk

SCAN_TYPES = ("url", "message", "qr", "website", "email", "ad")


class Scan(UUIDPk, Base):
    """A submitted scan. Raw input is never stored: only a redacted excerpt and a SHA-256 hash."""

    __tablename__ = "scans"
    __table_args__ = (
        Index("ix_scans_user_created", "user_id", "created_at"),
        Index("ix_scans_org_created", "organization_id", "created_at"),
        CheckConstraint("scan_type IN ('url','message','qr','website','email','ad')", name="scan_type_valid"),
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE")
    )
    api_key_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("api_keys.id", ondelete="SET NULL")
    )
    scan_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    input_excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="completed", nullable=False)
    locale: Mapped[str] = mapped_column(String(2), default="ru", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    result: Mapped[ScanResult | None] = relationship(
        back_populates="scan", uselist=False, lazy="joined", cascade="all, delete-orphan"
    )


class ScanResult(UUIDPk, Base):
    __tablename__ = "scan_results"
    __table_args__ = (CheckConstraint("risk_score BETWEEN 0 AND 100", name="risk_score_range"),)

    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scans.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    risk_score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    evidence_coverage: Mapped[str] = mapped_column(String(8), nullable=False)
    indicators: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    data_sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    recommendations: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    artifacts: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    explanation_source: Mapped[str] = mapped_column(String(64), default="template", nullable=False)
    model_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("model_versions.id", ondelete="SET NULL")
    )
    engine_version: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    scan: Mapped[Scan] = relationship(back_populates="result")
    detected: Mapped[list[DetectedThreat]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", back_populates="scan_result"
    )


class ThreatIndicator(UUIDPk, Timestamps, Base):
    """Catalog of indicators used by the risk engine. Weights are admin-configurable."""

    __tablename__ = "threat_indicators"

    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), default="risk", nullable=False)  # risk | mitigation | info
    default_weight: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    title_i18n: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False)
    description_i18n: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False)
    recommendation_keys: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)


class DetectedThreat(UUIDPk, Base):
    __tablename__ = "detected_threats"

    scan_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scan_results.id", ondelete="CASCADE"), index=True, nullable=False
    )
    indicator_code: Mapped[str] = mapped_column(
        String(48), ForeignKey("threat_indicators.code", onupdate="CASCADE"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    weight_applied: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    strength: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    source: Mapped[str] = mapped_column(
        String(16), nullable=False
    )  # rule | ml | external | header | dns | tls
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    scan_result: Mapped[ScanResult] = relationship(back_populates="detected")


class Report(UUIDPk, Base):
    __tablename__ = "reports"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    scan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scans.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)  # scan_pdf | org_summary_pdf | history_csv
    format: Mapped[str] = mapped_column(String(8), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    locale: Mapped[str | None] = mapped_column(String(2))
    file_path: Mapped[str] = mapped_column(String(400), nullable=False)
    size_bytes: Mapped[int] = mapped_column(default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
