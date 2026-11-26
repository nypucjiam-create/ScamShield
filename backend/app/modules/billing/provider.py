"""Payment provider interface + the local SANDBOX implementation (no real money, no card data).

Real providers (Kaspi Pay, CloudPayments, Stripe...) implement the same three methods; nothing else in
the billing service depends on the sandbox.
"""

from __future__ import annotations

import json
import time
from typing import Any, Protocol

from app.core.config import get_settings
from app.core.security import constant_time_eq, hmac_hex, new_token

SIGNATURE_HEADER = "X-Sandbox-Signature"
TOLERANCE_SECONDS = 300


class PaymentProvider(Protocol):
    name: str

    def create_checkout(self, *, payment_id: str, amount_kzt: int, description: str) -> dict[str, str]: ...

    def verify_webhook(self, body: bytes, headers: dict[str, str]) -> bool: ...

    def parse_event(self, body: bytes) -> dict[str, Any]: ...


class SandboxProvider:
    """Simulated provider. The hosted 'checkout' is a ScamShield page labelled SANDBOX that only offers
    'simulate success / failure' buttons and then emits an HMAC-signed webhook."""

    name = "sandbox"

    @property
    def secret(self) -> str:
        return get_settings().webhook_secret_sandbox

    def create_checkout(self, *, payment_id: str, amount_kzt: int, description: str) -> dict[str, str]:
        session = "sbx_" + new_token(18)
        base = get_settings().public_base_url.rstrip("/")
        return {"provider_payment_id": session, "checkout_url": f"{base}/app/billing/checkout/{session}"}

    def sign(self, body: bytes, ts: int | None = None) -> str:
        ts = int(time.time()) if ts is None else ts
        return f"t={ts},v1={hmac_hex(self.secret, str(ts).encode() + b'.' + body)}"

    def verify_webhook(self, body: bytes, headers: dict[str, str]) -> bool:
        raw = headers.get(SIGNATURE_HEADER.lower(), "")
        parts = dict(p.split("=", 1) for p in raw.split(",") if "=" in p)
        try:
            ts = int(parts.get("t", ""))
        except ValueError:
            return False
        if abs(time.time() - ts) > TOLERANCE_SECONDS:
            return False
        expected = hmac_hex(self.secret, str(ts).encode() + b"." + body)
        return constant_time_eq(expected, parts.get("v1", ""))

    def parse_event(self, body: bytes) -> dict[str, Any]:
        data = json.loads(body.decode("utf-8"))
        if not isinstance(data, dict) or not {"id", "type", "data"} <= data.keys():
            raise ValueError("malformed event")
        return data

    def build_event(self, provider_payment_id: str, outcome: str) -> bytes:
        event = {
            "id": "evt_" + new_token(16),
            "type": "payment.succeeded" if outcome == "success" else "payment.failed",
            "created": int(time.time()),
            "data": {
                "provider_payment_id": provider_payment_id,
                "failure_reason": None if outcome == "success" else "simulated_decline",
            },
        }
        return json.dumps(event, separators=(",", ":")).encode()


_PROVIDERS: dict[str, PaymentProvider] = {"sandbox": SandboxProvider()}


def get_provider(name: str | None = None) -> PaymentProvider:
    name = name or get_settings().payments_provider
    prov = _PROVIDERS.get(name)
    if prov is None:
        raise KeyError(name)
    return prov
