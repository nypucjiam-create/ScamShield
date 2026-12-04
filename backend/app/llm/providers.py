"""Provider-independent LLM access. The platform works fully with LLM_PROVIDER=none (templates + KB).

Providers: none (NullProvider), ollama (local), openai_compatible (any /v1/chat/completions server),
gemini (Google AI Studio API; its free tier needs only an API key).
No tools / function calling are ever exposed to the model.
"""

from __future__ import annotations

import asyncio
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


GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    """Google Gemini over its REST API. The host is fixed, so a settings change cannot point it elsewhere."""

    name = "gemini"

    def __init__(self, model: str, api_key: str, timeout: float) -> None:
        self.model, self.api_key, self.timeout = model.strip(), api_key.strip(), timeout

    @property
    def available(self) -> bool:
        return bool(self.model and self.api_key)

    async def complete(self, system: str, user: str, *, max_tokens: int = 500) -> LLMReply | None:
        config: dict[str, object] = {"temperature": 0.3, "maxOutputTokens": max_tokens}
        if self.model.startswith("gemini-2.5-flash"):
            # 2.5 Flash spends output tokens on hidden reasoning unless told not to; a chat reply does not need it.
            config["thinkingConfig"] = {"thinkingBudget": 0}
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": config,
        }
        url = f"{GEMINI_BASE_URL}/models/{self.model}:generateContent"
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as c:
                r = await c.post(url, json=payload, headers={"x-goog-api-key": self.api_key})
                if r.status_code == 503:  # "model overloaded" is usually momentary: one retry
                    await asyncio.sleep(1.5)
                    r = await c.post(url, json=payload, headers={"x-goog-api-key": self.api_key})
                r.raise_for_status()
                data = r.json()
            parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
            text = "".join(str(p.get("text", "")) for p in parts if not p.get("thought"))
            tokens = int((data.get("usageMetadata") or {}).get("totalTokenCount", 0) or 0)
            return LLMReply(text=text, provider=f"gemini:{self.model}", tokens=tokens)
        except Exception as exc:  # quota, network or model errors -> knowledge-base fallback
            status = getattr(getattr(exc, "response", None), "status_code", None)
            log.warning(
                "llm_call_failed",
                extra={"provider": "gemini", "error": type(exc).__name__, "status": status},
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
    if s.llm_provider == "gemini":
        return GeminiProvider(s.llm_model, s.llm_api_key, s.llm_timeout_seconds)
    return NullProvider()
