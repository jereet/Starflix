"""Adaptador del puerto `LLMProvider` para Ollama local (`/api/tags`, `/api/pull`, `/api/chat`)."""

import asyncio
import json
import logging
import time
from typing import Any

import httpx

from app.config import Settings
from app.llm.base import LLMResponseError, LLMUnavailableError

logger = logging.getLogger(__name__)

_POLL_INTERVAL_S = 5.0
_PULL_TIMEOUT_S = 3600.0


class OllamaProvider:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._model = settings.llm_model
        self._max_retries = settings.llm_max_retries
        self._client = httpx.AsyncClient(
            base_url=settings.ollama_url,
            timeout=settings.llm_request_timeout_ms / 1000.0,
            transport=transport,
        )
        self._pull_task: asyncio.Task[None] | None = None
        self._ready = False

    @property
    def model(self) -> str:
        return self._model

    async def close(self) -> None:
        if self._pull_task is not None and not self._pull_task.done():
            self._pull_task.cancel()
        await self._client.aclose()

    def prefetch(self) -> None:
        """Dispara la descarga del modelo en paralelo a las fases determinísticas (D7)."""
        if self._ready or (self._pull_task is not None and not self._pull_task.done()):
            return
        self._pull_task = asyncio.create_task(self._pull(), name="ollama-pull")

    async def _pull(self) -> None:
        try:
            if await self._model_present():
                return
            logger.info("Descargando el modelo %s en Ollama (primer arranque)", self._model)
            res = await self._client.post(
                "/api/pull",
                json={"model": self._model, "stream": False},
                timeout=_PULL_TIMEOUT_S,
            )
            res.raise_for_status()
            logger.info("Modelo %s descargado", self._model)
        except (httpx.HTTPError, LLMUnavailableError) as exc:
            logger.warning("No se pudo descargar el modelo %s todavía: %s", self._model, exc)

    async def _model_present(self) -> bool:
        try:
            res = await self._client.get("/api/tags", timeout=10.0)
            res.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"Ollama no responde: {exc}") from exc
        names = {str(item.get("name") or item.get("model") or "") for item in res.json().get("models", [])}
        wanted = {self._model, f"{self._model}:latest"} if ":" not in self._model else {self._model}
        return bool(names & wanted)

    async def ensure_ready(self, timeout_s: float) -> None:
        """Espera hasta `timeout_s` a que Ollama esté arriba y el modelo descargado."""
        if self._ready:
            return
        deadline = time.monotonic() + timeout_s
        last_error = "modelo no descargado"
        while True:
            try:
                if await self._model_present():
                    self._ready = True
                    return
                self.prefetch()
            except LLMUnavailableError as exc:
                last_error = str(exc)
            if time.monotonic() >= deadline:
                raise LLMUnavailableError(
                    f"El modelo {self._model} no estuvo listo en {timeout_s:.0f} s ({last_error})"
                )
            await asyncio.sleep(min(_POLL_INTERVAL_S, max(0.0, deadline - time.monotonic())))

    async def generate_json(
        self, system: str, user: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        """Inferencia con salida forzada por JSON Schema; reintenta respuestas inválidas."""
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "format": schema,
            "options": {"temperature": 0},
            "keep_alive": "15m",
        }
        last_error: Exception | None = None
        for _attempt in range(self._max_retries + 1):
            try:
                res = await self._client.post("/api/chat", json=payload)
            except httpx.HTTPError as exc:
                raise LLMUnavailableError(f"Ollama no responde: {exc}") from exc
            if res.status_code >= 500 or res.status_code == 404:
                raise LLMUnavailableError(f"Ollama respondió HTTP {res.status_code}: {res.text[:200]}")
            try:
                content = res.json()["message"]["content"]
                parsed = json.loads(content)
            except (ValueError, KeyError, TypeError) as exc:
                last_error = exc
                continue
            if isinstance(parsed, dict):
                return parsed
            last_error = ValueError("la respuesta no es un objeto JSON")
        raise LLMResponseError(f"Respuesta inválida del modelo tras reintentos: {last_error}")
