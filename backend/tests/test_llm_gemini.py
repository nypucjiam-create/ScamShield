import httpx

from app.llm import providers
from app.llm.providers import GeminiProvider


async def test_gemini_request_shape_and_reply(monkeypatch):
    seen: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["key"], seen["body"] = str(req.url), req.headers.get("x-goog-api-key"), req.content
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": "hidden", "thought": True}, {"text": "Ответ"}]}}
                ],
                "usageMetadata": {"totalTokenCount": 42},
            },
        )

    real = httpx.AsyncClient
    monkeypatch.setattr(
        providers.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )
    reply = await GeminiProvider("gemini-3.5-flash-lite", "test-key", 5).complete("sys", "q", max_tokens=100)
    assert reply is not None and reply.text == "Ответ" and reply.tokens == 42
    assert reply.provider == "gemini:gemini-3.5-flash-lite"
    assert seen["url"].startswith(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:"
    )
    assert seen["key"] == "test-key" and b"thinkingBudget" not in seen["body"]  # 2.5-only knob


async def test_gemini_error_falls_back(monkeypatch):
    real = httpx.AsyncClient
    monkeypatch.setattr(
        providers.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(lambda r: httpx.Response(429)), **kw),
    )
    assert await GeminiProvider("gemini-3.5-flash-lite", "k", 5).complete("s", "u") is None
    assert not GeminiProvider("gemini-3.5-flash-lite", "", 5).available


async def test_gemini_retries_once_on_503(monkeypatch):
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})

    real = httpx.AsyncClient
    monkeypatch.setattr(
        providers.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )

    async def no_sleep(_s):
        return None

    monkeypatch.setattr(providers.asyncio, "sleep", no_sleep)
    reply = await GeminiProvider("gemini-3.5-flash-lite", "k", 5).complete("s", "u")
    assert reply is not None and reply.text == "ok"
    assert len(calls) == 2
