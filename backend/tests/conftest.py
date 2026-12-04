"""Integration-test harness: real PostgreSQL test database, in-memory rate limiter, ASGI client."""

from __future__ import annotations

import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://scamshield:scamshield-dev-password@localhost:55432/scamshield_test",
)
os.environ["REDIS_URL"] = ""
os.environ["APP_ENV"] = "test"
os.environ["RUN_BACKGROUND_JOBS"] = "false"
os.environ["SCAN_NETWORK_ENABLED"] = "false"
os.environ["ENABLE_RDAP"] = "false"
os.environ["LLM_PROVIDER"] = "none"
os.environ["EMAIL_MODE"] = "outbox"

import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy import text

from app.core.db import get_engine, get_sessionmaker
from app.core.ratelimit import get_limiter
from app.core.settings_store import load_settings, reset_cache
from app.main import create_app
from app.models import Base

STRONG_PW = "Correct-horse-42-battery"


@pytest.fixture(scope="session", autouse=True)
async def _schema() -> AsyncIterator[None]:
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS citext"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
async def _clean_db(_schema: None) -> AsyncIterator[None]:
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with get_engine().begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    from app.cli import seed_reference

    async with get_sessionmaker()() as db:
        await seed_reference(db)
        await db.commit()
        reset_cache()
        await load_settings(db)
        try:
            from app.risk.catalog import load_catalog

            await load_catalog(db)
        except ImportError:
            pass
    get_limiter().reset_memory()
    yield


@pytest.fixture(scope="session")
def app():  # type: ignore[no-untyped-def]
    return create_app()


class Client(httpx.AsyncClient):
    """ASGI client that transparently performs the CSRF double-submit handshake."""

    async def ensure_csrf(self) -> str:
        tok = self.cookies.get("ss_csrf")
        if not tok:
            r = await self.get("/api/v1/auth/csrf")
            tok = r.json()["csrf_token"]
        return tok

    async def request(self, method, url, **kwargs):  # type: ignore[no-untyped-def,override]
        if method.upper() in {"POST", "PUT", "PATCH", "DELETE"} and "x-api-key" not in {
            k.lower() for k in (kwargs.get("headers") or {})
        }:
            headers = dict(kwargs.pop("headers", None) or {})
            headers.setdefault("X-CSRF-Token", await self.ensure_csrf())
            kwargs["headers"] = headers
        return await super().request(method, url, **kwargs)


@pytest.fixture
async def client(app) -> AsyncIterator[Client]:  # type: ignore[no-untyped-def]
    async with Client(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def make_client(app):  # type: ignore[no-untyped-def]
    clients: list[Client] = []

    def _make() -> Client:
        c = Client(transport=httpx.ASGITransport(app=app), base_url="http://test")
        clients.append(c)
        return c

    yield _make


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"


async def register(
    c: Client, email: str | None = None, password: str = STRONG_PW, locale: str = "ru"
) -> dict:
    email = email or unique_email()
    r = await c.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": "Test User",
            "locale": locale,
            "accept_terms": True,
        },
    )
    assert r.status_code == 201, r.text
    return {**r.json(), "password": password}


async def grant_plan(user_id: str, plan_code: str) -> None:
    from datetime import timedelta

    from sqlalchemy import select

    from app.core.security import utcnow
    from app.models import Subscription, SubscriptionPlan

    async with get_sessionmaker()() as db:
        plan = (
            await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code))
        ).scalar_one()
        db.add(
            Subscription(
                plan_id=plan.id,
                user_id=uuid.UUID(user_id),
                status="active",
                current_period_start=utcnow(),
                current_period_end=utcnow() + timedelta(days=30),
            )
        )
        await db.commit()


async def make_admin(user_id: str) -> None:
    from sqlalchemy import select

    from app.models import Role, UserRole

    async with get_sessionmaker()() as db:
        role = (await db.execute(select(Role).where(Role.code == "admin"))).scalar_one()
        db.add(UserRole(user_id=uuid.UUID(user_id), role_id=role.id))
        await db.commit()
