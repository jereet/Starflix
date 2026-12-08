import json

import httpx
import pytest

from app.config import Settings
from app.llm.base import LLMResponseError, LLMUnavailableError
from app.llm.gemini import GeminiProvider


async def _no_sleep(_seconds):
    return None


def _provider(handler, **overrides) -> GeminiProvider:
    settings = Settings(gemini_api_key="test-key", **overrides)
    return GeminiProvider(settings, transport=httpx.MockTransport(handler), sleep=_no_sleep)


def _answer(*parts) -> httpx.Response:
    return httpx.Response(200, json={"candidates": [{"content": {"parts": list(parts)}}]})


async def test_descarta_el_razonamiento_y_parsea_json():
    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent["path"] = request.url.path
        sent["key"] = request.headers.get("x-goog-api-key")
        sent["body"] = json.loads(request.content)
        return _answer({"text": "pensando…", "thought": True}, {"text": '```json\n[{"id": "1"}]\n```'})

    out = await _provider(handler).generate_json("prompt")
    assert out == [{"id": "1"}]
    assert sent["path"].endswith("/models/gemma-4-26b-a4b-it:generateContent")
    assert sent["key"] == "test-key"
    config = sent["body"]["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["thinkingConfig"] == {"thinkingLevel": "minimal"}
    assert "systemInstruction" not in sent["body"]


async def test_reintenta_503_y_429_hasta_responder():
    codes = iter([503, 429, 503, 200])

    def handler(_request):
        code = next(codes)
        return _answer({"text": "[]"}) if code == 200 else httpx.Response(code, text="high demand")

    assert await _provider(handler).generate_json("p") == []


async def test_saturacion_persistente_es_indisponibilidad():
    calls = {"n": 0}

    def handler(_request):
        calls["n"] += 1
        return httpx.Response(503, text="high demand")

    with pytest.raises(LLMUnavailableError):
        await _provider(handler, llm_max_attempts=4).generate_json("p")
    assert calls["n"] == 4


async def test_error_no_transitorio_no_se_reintenta():
    calls = {"n": 0}

    def handler(_request):
        calls["n"] += 1
        return httpx.Response(400, text="bad request")

    with pytest.raises(LLMUnavailableError):
        await _provider(handler).generate_json("p")
    assert calls["n"] == 1


async def test_json_invalido_es_error_de_respuesta():
    with pytest.raises(LLMResponseError):
        await _provider(lambda r: _answer({"text": "no es json"})).generate_json("p")


async def test_sin_clave_no_esta_listo():
    provider = GeminiProvider(Settings(gemini_api_key=""), transport=httpx.MockTransport(lambda r: _answer()))
    with pytest.raises(LLMUnavailableError, match="GEMINI_API_KEY"):
        await provider.ensure_ready(5)


async def test_listo_si_el_modelo_existe():
    provider = _provider(lambda r: httpx.Response(200, json={"name": "models/gemma-4-26b-a4b-it"}))
    await provider.ensure_ready(5)
    with pytest.raises(LLMUnavailableError):
        await _provider(lambda r: httpx.Response(404, text="not found")).ensure_ready(5)
