"""Application configuration loaded from environment variables (see .env.example)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "app" / "data"
VAR_DIR = BACKEND_DIR / "var"

_INSECURE_DEFAULT = "insecure-dev-secret-change-me-0000000000"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "ScamShield KZ"
    public_base_url: str = "http://localhost:3000"
    log_level: str = "INFO"

    secret_key: str = _INSECURE_DEFAULT
    api_key_pepper: str = "insecure-dev-pepper"
    webhook_secret_sandbox: str = "insecure-dev-webhook-secret"  # noqa: S105
    cookie_secure: bool = False
    # NoDecode: accept "a,b" from the environment (split below) instead of requiring a JSON list.
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:3000"])
    access_token_minutes: int = 15
    refresh_token_days: int = 14

    database_url: str = "postgresql+asyncpg://scamshield:scamshield-dev-password@localhost:55432/scamshield"
    redis_url: str = ""
    # Sign-ups allowed per IP per hour. A local e2e run registers ~20 test users from one address.
    register_limit_per_hour: int = 10

    scan_network_enabled: bool = True
    scan_http_timeout_seconds: float = 5.0
    enable_rdap: bool = True
    enable_dns_filters: bool = True  # only the host name is sent, to Cloudflare and Quad9
    google_safe_browsing_api_key: str = ""
    urlhaus_auth_key: str = ""
    tesseract_cmd: str = ""

    llm_provider: Literal["none", "ollama", "openai_compatible", "gemini"] = "none"
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "llama3.1:8b"
    llm_api_key: str = ""
    llm_timeout_seconds: float = 20.0

    payments_provider: Literal["sandbox"] = "sandbox"

    email_mode: Literal["outbox", "smtp"] = "outbox"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "no-reply@scamshield.local"

    run_background_jobs: bool = True
    trust_forwarded_for: bool = False  # true only behind a trusted reverse proxy (compose sets it)
    trusted_proxy_hops: int = Field(default=1, ge=1)  # proxies that append to X-Forwarded-For

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str):
            if v.strip().startswith("["):
                return json.loads(v)
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def validate_for_production(self) -> None:
        if self.is_production:
            weak = [
                name
                for name in ("secret_key", "api_key_pepper", "webhook_secret_sandbox")
                if getattr(self, name).startswith("insecure") or "change-me" in getattr(self, name)
            ]
            if weak:
                raise RuntimeError(f"Refusing to start in production with default secrets: {weak}")
            if not self.cookie_secure:
                raise RuntimeError("COOKIE_SECURE must be true in production")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.validate_for_production()
    return s
