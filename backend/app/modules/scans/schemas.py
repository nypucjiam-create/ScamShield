from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Locale = Literal["kk", "ru", "en"]


class UrlScanIn(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    locale: Locale | None = None


class MessageScanIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    locale: Locale | None = None


class BulkItem(BaseModel):
    type: Literal["url", "message"]
    value: str = Field(min_length=1, max_length=5000)


class BulkScanIn(BaseModel):
    items: list[BulkItem] = Field(min_length=1, max_length=50)
    locale: Locale | None = None
