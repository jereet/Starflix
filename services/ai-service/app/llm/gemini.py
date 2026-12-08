"""Adaptador de TranslationProvider para la API nativa de Gemini (modelos Gemma 4 / Gemini).

Reutiliza las decisiones validadas en cleaning-service (thinkingLevel='minimal', descarte
de partes thought=true, modo JSON) con un presupuesto de reintentos acotado para respuestas
interactivas detrás de api-gateway (AI_UPSTREAM_TIMEOUT_MS=30s).
"""

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

import httpx

from app.config import Settings
from app.errors import LLMUnavailableError
from app.llm.base import LLMResponseError, TranslationOptions
from app.llm.prompts import build_translation_prompt, parse_translations_payload

logger = logging.getLogger(__name__)

_TRANSIENT_STATUS = frozenset({429, 500, 502, 503, 504})
_DEFAULT_MAX_BUDGET_S = 24.0


def extract_answer(payload: dict[str, Any]) -> str:
    """Extrae el texto final descartando partes de razonamiento interno (thought: true)."""
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise LLMResponseError("La respuesta de Gemini no contiene candidatos.")
    first = candidates[0] if isinstance(candidates[0], dict) else {}
    content = first.get("content") if isinstance(first.get("content"), dict) else {}
    parts = content.get("parts")
    if not isinstance(parts, list) or not parts:
        raise LLMResponseError("El candidato de Gemini no contiene partes de texto.")
    text = "".join(
        str(part.get("text", ""))
        for part in parts
        if isinstance(part, dict) and not part.get("thought")
    )
    if not text.strip():
        raise LLMResponseError("La respuesta de Gemini no contiene texto visible.")
    return text


class GeminiTranslationProvider:
    """Proveedor de traducción basado en la API nativa de Gemini."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
        total_budget_s: float = _DEFAULT_MAX_BUDGET_S,
    ) -> None:
        self._model = settings.ai_llm_model
        self._api_key = settings.gemini_api_key_value
        self._timeout_s = settings.ai_llm_timeout_ms / 1000.0
        self._max_attempts = settings.ai_llm_max_attempts
        self._backoff_cap_s = settings.ai_llm_backoff_cap_s
        self._sleep = sleep
        self._clock = clock
        self._total_budget_s = total_budget_s
        self._client = httpx.AsyncClient(
            base_url=settings.gemini_url,
            timeout=self._timeout_s,
            transport=transport,
            headers={"x-goog-api-key": self._api_key} if self._api_key else {},
        )

    @property
    def model(self) -> str:
        return self._model

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def close(self) -> None:
        await self._client.aclose()

    async def translate_batch(
        self,
        texts: Sequence[str],
        target_language: str,
        options: TranslationOptions,
    ) -> list[str]:
        if not texts:
            return []

        if not self._api_key:
            raise LLMUnavailableError(
                "El servicio de traducción no está disponible porque falta "
                "configurar el proveedor LLM."
            )

        prompt = build_translation_prompt(texts, target_language, options)
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
                "thinkingConfig": {"thinkingLevel": "minimal"},
            },
        }

        deadline = self._clock() + self._total_budget_s
        last_reason = "error desconocido"

        for attempt in range(self._max_attempts):
            remaining = deadline - self._clock()
            if remaining <= 0:
                last_reason = "presupuesto de tiempo agotado"
                break

            request_timeout = min(self._timeout_s, max(1.0, remaining))
            try:
                response = await self._client.post(
                    f"/models/{self._model}:generateContent",
                    json=body,
                    timeout=request_timeout,
                )
            except httpx.TimeoutException:
                last_reason = "timeout de red"
            except httpx.HTTPError as exc:
                last_reason = f"error de red ({exc.__class__.__name__})"
            else:
                if response.status_code == 200:
                    try:
                        raw_answer = extract_answer(response.json())
                        return parse_translations_payload(raw_answer, len(texts))
                    except (ValueError, LLMResponseError) as exc:
                        last_reason = f"respuesta inválida del modelo ({exc})"
                elif response.status_code in _TRANSIENT_STATUS:
                    last_reason = f"HTTP {response.status_code}"
                else:
                    logger.warning(
                        "Gemini rechazó la solicitud sin reintento",
                        extra={
                            "status_code": response.status_code,
                            "model": self._model,
                        },
                    )
                    raise LLMUnavailableError(
                        "El servicio de traducción no está disponible temporalmente."
                    )

            is_last_attempt = attempt + 1 >= self._max_attempts
            if is_last_attempt:
                break

            raw_delay = min(self._backoff_cap_s, float(2**attempt) * 0.5) + random.uniform(0.0, 0.3)
            remaining_after = deadline - self._clock()
            if remaining_after <= 0.5:
                break
            delay = min(raw_delay, max(0.0, remaining_after - 0.5))
            logger.warning(
                "Reintentando solicitud de traducción con Gemini",
                extra={
                    "attempt": attempt + 1,
                    "delay_s": round(delay, 2),
                    "reason": last_reason,
                    "model": self._model,
                },
            )
            await self._sleep(delay)

        logger.warning(
            "Gemini no disponible tras agotar intentos de traducción",
            extra={"attempts": self._max_attempts, "reason": last_reason, "model": self._model},
        )
        raise LLMUnavailableError(
            "El servicio de traducción no está disponible temporalmente. "
            "Intentá nuevamente más tarde."
        )
