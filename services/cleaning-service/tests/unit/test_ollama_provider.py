import json

import httpx
import pytest

from app.config import Settings
from app.llm.base import LLMResponseError, LLMUnavailableError
from app.llm.ollama import OllamaProvider


def _provider(handler, **overrides) -> OllamaProvider:
    settings = Settings(llm_model="qwen2.5:1.5b", **overrides)
    return OllamaProvider(settings, transport=httpx.MockTransport(handler))


def _tags(*names: str) -> httpx.Response:
    return httpx.Response(200, json={"models": [{"name": n} for n in names]})


async def test_listo_si_el_modelo_esta_descargado():
    provider = _provider(lambda req: _tags("qwen2.5:1.5b"))
    await provider.ensure_ready(timeout_s=1)


async def test_sin_ollama_y_sin_espera_lanza_indisponible():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMUnavailableError):
        await _provider(handler).ensure_ready(timeout_s=0)


async def test_dispara_la_descarga_si_falta_el_modelo():
    pulls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/pull":
            pulls.append(json.loads(request.content))
            return httpx.Response(200, json={"status": "success"})
        return _tags("otro:7b")

    provider = _provider(handler)
    with pytest.raises(LLMUnavailableError):
        await provider.ensure_ready(timeout_s=0)
    await provider._pull_task
    assert pulls == [{"model": "qwen2.5:1.5b", "stream": False}]
    await provider.close()


async def test_genera_json_con_esquema_y_temperatura_cero():
    sent: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": '{"items": []}'}})

    out = await _provider(handler).generate_json("sys", "user", {"type": "object"})
    assert out == {"items": []}
    assert sent["format"] == {"type": "object"}
    assert sent["options"] == {"temperature": 0}
    assert sent["stream"] is False


async def test_reintenta_respuestas_invalidas_y_luego_falla():
    calls = {"n": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"message": {"content": "no es json"}})

    with pytest.raises(LLMResponseError):
        await _provider(handler, llm_max_retries=2).generate_json("s", "u", {})
    assert calls["n"] == 3


async def test_reintento_exitoso_tras_respuesta_invalida():
    answers = iter(["basura", '{"ok": true}'])

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": next(answers)}})

    assert await _provider(handler).generate_json("s", "u", {}) == {"ok": True}


async def test_error_5xx_es_indisponibilidad():
    with pytest.raises(LLMUnavailableError):
        await _provider(lambda req: httpx.Response(500, text="boom")).generate_json("s", "u", {})
