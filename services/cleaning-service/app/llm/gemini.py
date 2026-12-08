"""Adaptador del puerto `LLMProvider` para la API nativa de Gemini (modelos Gemma 4).

Decisiones medidas con `gemma-4-26b-a4b-it` en el plan gratuito (D13):
- El modelo razona por defecto en partes `thought: true`, lo que suma mucha demora;
  se desactiva con `thinkingLevel: "minimal"` y esas partes se descartan al leer.
- Las instrucciones van dentro del mensaje de usuario y la salida se pide en modo
  JSON (`responseMimeType`). El modelo a veces devuelve un arreglo suelto en lugar
  del objeto pedido, así que el parseo acepta ambos.
- Los `503 UNAVAILABLE` (alta demanda) y `429` son frecuentes y llegan sin
  `Retry-After`: se reintentan con backoff exponencial y jitter.
"""

import asyncio
import json
import logging
import random
import re
from typing import Any

import httpx

from app.config import Settings
from app.llm.base import LLMResponseError, LLMUnavailableError

logger = logging.getLogger(__name__)

_TRANSIENT_STATUS = {429, 500, 502, 503, 504}
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$")


def extract_answer(payload: dict[str, Any]) -> str:
    """Texto de la respuesta sin las partes de razonamiento (`thought: true`)."""
    candidates = payload.get("candidates") or []
    if not candidates:
        raise LLMResponseError("La respuesta no trae candidatos")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(part.get("text", "") for part in parts if not part.get("thought"))


def parse_json_answer(text: str) -> Any:
    try:
        return json.loads(_FENCE_RE.sub("", text.strip()))
    except ValueError as exc:
        raise LLMResponseError(f"La respuesta no es JSON válido: {text[:120]!r}") from exc


class GeminiProvider:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep=asyncio.sleep,
    ) -> None:
        self._model = settings.llm_model
        self._api_key = settings.gemini_api_key
        self._max_attempts = settings.llm_max_attempts
        self._backoff_cap_s = settings.llm_backoff_cap_s
        self._sleep = sleep
        self._ready = False
        self._client = httpx.AsyncClient(
            base_url=settings.gemini_url,
            timeout=settings.llm_request_timeout_ms / 1000.0,
            transport=transport,
            headers={"x-goog-api-key": self._api_key},
        )

    @property
    def model(self) -> str:
        return self._model

    async def close(self) -> None:
        await self._client.aclose()

    async def ensure_ready(self, timeout_s: float) -> None:
        """Verifica que haya clave y que el modelo exista para ella (sin consumir inferencias)."""
        if self._ready:
            return
        if not self._api_key:
            raise LLMUnavailableError("GEMINI_API_KEY no está configurada")
        try:
            res = await self._client.get(f"/models/{self._model}", timeout=max(5.0, timeout_s or 10.0))
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"La API de Gemini no responde: {exc}") from exc
        if res.status_code != 200:
            raise LLMUnavailableError(
                f"El modelo {self._model} no está disponible (HTTP {res.status_code}): {res.text[:160]}"
            )
        self._ready = True

    async def generate_json(self, prompt: str) -> Any:
        """Inferencia en modo JSON; reintenta 429/5xx con backoff y lanza
        `LLMUnavailableError` si se agotan los intentos."""
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "thinkingConfig": {"thinkingLevel": "minimal"},
            },
        }
        last_error = ""
        for attempt in range(self._max_attempts):
            try:
                res = await self._client.post(f"/models/{self._model}:generateContent", json=body)
            except httpx.HTTPError as exc:
                last_error = str(exc)
            else:
                if res.status_code == 200:
                    return parse_json_answer(extract_answer(res.json()))
                if res.status_code not in _TRANSIENT_STATUS:
                    raise LLMUnavailableError(
                        f"Gemini rechazó la solicitud (HTTP {res.status_code}): {res.text[:160]}"
                    )
                last_error = f"HTTP {res.status_code}"
            delay = min(self._backoff_cap_s, 2**attempt) + random.random()
            logger.info("Gemini saturado (%s); reintento %d en %.1f s", last_error, attempt + 1, delay)
            await self._sleep(delay)
        raise LLMUnavailableError(
            f"Gemini no respondió tras {self._max_attempts} intentos ({last_error})"
        )
