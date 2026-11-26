"""Static seed data: roles and subscription plans (business assumptions, admin-editable after seeding)."""

from __future__ import annotations

ROLES = [
    ("free_user", "Free user", "Registered user on the Free plan"),
    ("pro_user", "Pro user", "Registered user with an active Pro subscription"),
    ("business_owner", "Business owner", "Owner of a business workspace"),
    ("business_member", "Business member", "Member of a business workspace"),
    ("admin", "Administrator", "Platform administrator (no access to private scan content)"),
]

ALL_MODULES = ["url", "message", "qr", "website", "email", "ad"]

PLANS = [
    {
        "code": "free",
        "name": "Free",
        "price_kzt": 0,
        "sort_order": 0,
        "entitlements": {
            "daily_scan_limit": 5,
            "modules": ["url", "message", "qr"],
            "history_days": 7,
            "pdf_reports": False,
            "api_access": False,
            "bulk_max": 0,
            "seats": 1,
            "ai_advanced": False,
            "csv_export": True,
            "assistant_daily": 10,
            "priority": False,
            "org_reports": False,
        },
    },
    {
        "code": "pro",
        "name": "Pro",
        "price_kzt": 2990,
        "sort_order": 1,
        "entitlements": {
            "daily_scan_limit": 100,
            "modules": ALL_MODULES,
            "history_days": 90,
            "pdf_reports": True,
            "api_access": False,
            "bulk_max": 0,
            "seats": 1,
            "ai_advanced": True,
            "csv_export": True,
            "assistant_daily": 100,
            "priority": True,
            "org_reports": False,
        },
    },
    {
        "code": "business",
        "name": "Business",
        "price_kzt": 19990,
        "sort_order": 2,
        "entitlements": {
            "daily_scan_limit": 1000,
            "modules": ALL_MODULES,
            "history_days": 365,
            "pdf_reports": True,
            "api_access": True,
            "bulk_max": 50,
            "seats": 10,
            "ai_advanced": True,
            "csv_export": True,
            "assistant_daily": 300,
            "priority": True,
            "org_reports": True,
        },
    },
]
