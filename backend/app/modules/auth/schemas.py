from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

Locale = Literal["kk", "ru", "en"]


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    full_name: str = Field(default="", max_length=120)
    locale: Locale = "ru"
    accept_terms: bool = Field(description="User accepted the (draft) Terms and Privacy Policy")


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ForgotIn(BaseModel):
    email: EmailStr
    locale: Locale = "ru"


class ResetIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=128)
    locale: Locale = "ru"


class OrgMembershipOut(BaseModel):
    organization_id: uuid.UUID
    name: str
    slug: str
    role: str


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    locale: str
    theme: str
    roles: list[str]
    created_at: datetime
    is_admin: bool


class MeOut(BaseModel):
    user: UserOut
    plan: dict[str, object]
    organizations: list[OrgMembershipOut]
    usage_today: int
