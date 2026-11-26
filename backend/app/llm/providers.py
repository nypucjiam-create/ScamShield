"""Provider-independent LLM access. The platform works fully with LLM_PROVIDER=none (templates + KB).

Providers: none (NullProvider), ollama (local), openai_compatible (any /v1/chat/completions server).
No tools / function calling are ever exposed to the model.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import get_settings

log = logging.getLogger("scamshield.llm")


@dataclass
class LLMReply:
    text: str
    provider: str
    tokens: int = 0


class LLMProvider(Protocol):
    name: str

    @property
    def available(self) -> bool: ...

    async def complete(self, system: str, user: str, *, max_tokens: int = 500) -> LLMReply | None: ...


class NullProvider:
    name = "none"

    @property
    def available(self) -> bool:
        return False

    async def complete(self, system: str, user: str, *, max_tokens: int = 500) -> LLMReply | None:
        return None


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float) -> None:
        self.base_url, self.model, self.timeout = base_url.rstrip("/"), model, timeout

    @property
    def available(self) -> bool:
        return bool(self.base_url and self.model)

    async def complete(self, system: str, user: str, *, max_tokens: int = 500) -> LLMReply | None:
        payload = {
            "model": self.model,
            "stream": False,
            "options": {"temperature": 0.2, "num_predict": max_tokens},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as c:
                r = await c.post(f"{self.base_url}/api/chat", json=payload)
                r.raise_for_status()
                data = r.json()
            return LLMReply(
                text=str(data.get("message", {}).get("content", "")),
                provider=f"ollama:{self.model}",
                tokens=int(data.get("eval_count", 0) or 0),
            )
        except Exception as exc:  # network/model errors -> template fallback
            log.warning("llm_call_failed", extra={"provider": "ollama", "error": type(exc).__name__})
            return None


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(self, base_url: str, model: str, api_key: str, timeout: float) -> None:
        self.base_url, self.model, self.api_key, self.timeout = base_url.rstrip("/"), model, api_key, timeout

    @property
    def available(self) -> bool:
        return bool(self.base_url and self.model)

    async def complete(self, system: str, user: str, *, max_tokens: int = 500) -> LLMReply | None:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        payload = {
            "model": self.model,
            "temperature": 0.2,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as c:
                r = await c.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
                r.raise_for_status()
                data = r.json()
            text = data["choices"][0]["message"]["content"]
            tokens = int((data.get("usage") or {}).get("total_tokens", 0) or 0)
            return LLMReply(text=str(text or ""), provider=f"openai_compatible:{self.model}", tokens=tokens)
        except Exception as exc:
            log.warning(
                "llm_call_failed", extra={"provider": "openai_compatible", "error": type(exc).__name__}
            )
            return None


_override: LLMProvider | None = None


def set_provider_override(p: LLMProvider | None) -> None:
    """Tests inject a fake provider here."""
    global _override
    _override = p


def get_provider() -> LLMProvider:
    if _override is not None:
        return _override
    s = get_settings()
    if s.llm_provider == "ollama":
        return OllamaProvider(s.llm_base_url, s.llm_model, s.llm_timeout_seconds)
    if s.llm_provider == "openai_compatible":
        return OpenAICompatibleProvider(s.llm_base_url, s.llm_model, s.llm_api_key, s.llm_timeout_seconds)
    return NullProvider()
