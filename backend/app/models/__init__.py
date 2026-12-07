"""Import all models so Alembic and SQLAlchemy see the full metadata."""

from app.models.base import Base
from app.models.billing import Payment, PaymentEvent, Subscription, SubscriptionPlan, UsageRecord
from app.models.misc import (
    AIConversation,
    AIMessage,
    AuditLog,
    ModelVersion,
    Notification,
    SupportTicket,
    SystemSetting,
    TicketMessage,
)
from app.models.orgs import ApiKey, Organization, OrganizationInvitation, OrganizationMember
from app.models.scans import DetectedThreat, Report, Scan, ScanResult, ThreatIndicator
from app.models.users import PasswordResetToken, Role, Session, User, UserRole

__all__ = [
    "AIConversation",
    "AIMessage",
    "ApiKey",
    "AuditLog",
    "Base",
    "DetectedThreat",
    "ModelVersion",
    "Notification",
    "Organization",
    "OrganizationInvitation",
    "OrganizationMember",
    "PasswordResetToken",
    "Payment",
    "PaymentEvent",
    "Report",
    "Role",
    "Scan",
    "ScanResult",
    "Session",
    "Subscription",
    "SubscriptionPlan",
    "SupportTicket",
    "SystemSetting",
    "TicketMessage",
    "ThreatIndicator",
    "UsageRecord",
    "User",
    "UserRole",
]
