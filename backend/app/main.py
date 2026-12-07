"""FastAPI application factory for ScamShield KZ."""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import dispose_engine, get_sessionmaker
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import CSRFMiddleware, RequestContextMiddleware, SecurityHeadersMiddleware
from app.core.ratelimit import get_limiter
from app.core.settings_store import load_settings

log = logging.getLogger("scamshield")

API_PREFIX = "/api/v1"
ENGINE_VERSION = "1.0.0"

# Routers are listed by module path so optional modules can be added incrementally.
ROUTER_MODULES = [
    "app.modules.auth.router",
    "app.modules.users.router",
    "app.modules.billing.router",
    "app.modules.billing.sandbox",
    "app.modules.scans.router",
    "app.modules.reports.router",
    "app.modules.dashboard.router",
    "app.modules.notifications.router",
    "app.modules.orgs.router",
    "app.modules.admin.router",
    "app.modules.admin.insights",
    "app.modules.assistant.router",
    "app.modules.public.router",
    "app.modules.support.router",
]


async def _startup_load() -> None:
    try:
        async with get_sessionmaker()() as db:
            await load_settings(db)
            try:
                from app.risk.catalog import load_catalog
                from app.risk.indicators import seed_indicators

                # New indicators ship with the code; a scan that reports one must find its row.
                await seed_indicators(db)
                await db.commit()
                await load_catalog(db)
            except ImportError:
                pass
    except Exception as exc:  # DB may be unavailable at boot; readiness probe reports it.
        log.warning("startup_settings_load_failed", extra={"error": type(exc).__name__})


async def _background_loop() -> None:
    try:
        from app.jobs import run_daily_jobs
    except ImportError:
        return
    while True:
        try:
            await run_daily_jobs()
        except Exception as exc:
            log.warning("background_job_failed", extra={"error": type(exc).__name__})
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await _startup_load()
    task = None
    if get_settings().run_background_jobs:
        task = asyncio.create_task(_background_loop())
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    await dispose_engine()


def _health_router() -> APIRouter:
    r = APIRouter(prefix="/health", tags=["health"])

    @r.get("/live")
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @r.get("/ready")
    async def ready() -> dict[str, object]:
        checks: dict[str, str] = {}
        try:
            async with get_sessionmaker()() as db:
                await db.execute(text("select 1"))
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "unavailable"
        redis_ok = await get_limiter().ping()
        checks["redis"] = "not_configured" if redis_ok is None else ("ok" if redis_ok else "unavailable")
        try:
            from app.ml.inference import model_status

            checks["ml"] = model_status()
        except ImportError:
            checks["ml"] = "not_installed"
        status = "ok" if checks["database"] == "ok" else "degraded"
        if status != "ok":
            from app.core.errors import AppError

            raise AppError(503, "not_ready", "Service not ready", extra={"checks": checks})
        return {"status": status, "checks": checks, "engine_version": ENGINE_VERSION}

    return r


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title="ScamShield KZ API",
        version=ENGINE_VERSION,
        description="Check. Protect. Prevent. - fraud and phishing risk assessment API (results are risk "
        "estimates, never guarantees of safety).",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    # Order: last added = outermost.
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=[
            "Content-Type",
            "X-CSRF-Token",
            "X-Org-Id",
            "X-API-Key",
            "X-Request-ID",
            "Idempotency-Key",
        ],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)

    app.include_router(_health_router(), prefix=API_PREFIX)
    for mod_path in ROUTER_MODULES:
        try:
            mod = importlib.import_module(mod_path)
        except ModuleNotFoundError as exc:
            if exc.name and exc.name.startswith(mod_path):
                continue
            raise
        app.include_router(mod.router, prefix=API_PREFIX)

    try:
        from prometheus_fastapi_instrumentator import Instrumentator

        Instrumentator(excluded_handlers=["/metrics", "/api/v1/health/.*"]).instrument(app).expose(
            app, endpoint="/metrics", include_in_schema=False
        )
    except ImportError:
        pass
    return app


app = create_app()
