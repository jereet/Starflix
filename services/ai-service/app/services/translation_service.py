"""Servicio de dominio para traducción dinámica con caché en repository y degradación controlada."""

import hashlib
import logging
from dataclasses import dataclass

from app.clients.repository_cache import (
    CachedTranslation,
    RepositoryCacheError,
    TranslationCacheClient,
    TranslationCacheWrite,
)
from app.config import Settings
from app.errors import BadUserInputError
from app.llm import TranslationOptions, TranslationProvider
from app.schemas.translate import (
    TranslateBatchResponse,
    TranslatedItem,
    TranslateRequest,
    TranslateSingleResponse,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _CacheKey:
    text: str
    source_hash: str
    cache_id: str


def compute_source_hash(text: str) -> str:
    """Calcula el hash SHA-256 determinístico del texto fuente normalizado."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_cache_id(
    source_hash: str,
    *,
    target_language: str,
    model: str,
    options: TranslationOptions,
) -> str:
    """Genera el _id determinístico para la colección translations (texto + idioma + modelo)."""
    title_token = (options.movie_title or "").strip().lower() if options.preserve_title else ""
    raw = (
        f"v1|{source_hash}|{target_language}|{model}|"
        f"{options.content_type}|{int(options.preserve_title)}|{title_token}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class TranslationService:
    """Orquesta validaciones de dominio, caché persistida en repository y traducción vía LLM."""

    def __init__(
        self,
        settings: Settings,
        cache_client: TranslationCacheClient,
        provider: TranslationProvider,
    ) -> None:
        self._settings = settings
        self._cache = cache_client
        self._provider = provider
        self._supported_languages = frozenset(settings.supported_languages)

    async def translate(
        self,
        request: TranslateRequest,
        *,
        request_id: str | None = None,
    ) -> TranslateSingleResponse | TranslateBatchResponse:
        """Traduce un texto individual o un lote respetando caché, orden 1:1 y degradación."""
        self._validate_domain_limits(request)

        target_language = request.target_language
        items = request.items
        model_name = self._provider.model

        # Cortocircuito: si el idioma origen coincide con el destino, no invocar caché ni LLM.
        if request.source_language and request.source_language == target_language:
            return self._build_response(
                request=request,
                resolved_items=[(text, False) for text in items],
                model=model_name,
            )

        options = TranslationOptions(
            content_type=request.content_type,
            movie_title=request.movie_title,
            preserve_title=request.preserve_title,
            source_language=request.source_language,
        )

        # Claves determinísticas y deduplicación intra-lote preservando orden de aparición.
        keys_per_position: list[_CacheKey] = []
        unique_keys: dict[str, _CacheKey] = {}
        for text in items:
            source_hash = compute_source_hash(text)
            cache_id = compute_cache_id(
                source_hash,
                target_language=target_language,
                model=model_name,
                options=options,
            )
            key = _CacheKey(text=text, source_hash=source_hash, cache_id=cache_id)
            keys_per_position.append(key)
            unique_keys.setdefault(cache_id, key)

        cached_map = await self._read_cache_safely(
            list(unique_keys.keys()),
            request_id=request_id,
        )

        miss_keys = [key for cache_id, key in unique_keys.items() if cache_id not in cached_map]
        fresh_map: dict[str, str] = {}

        if miss_keys:
            translated_misses = await self._provider.translate_batch(
                [key.text for key in miss_keys],
                target_language,
                options,
            )
            to_persist: list[TranslationCacheWrite] = []
            for key, translated_text in zip(miss_keys, translated_misses, strict=True):
                fresh_map[key.cache_id] = translated_text
                to_persist.append(
                    TranslationCacheWrite(
                        id=key.cache_id,
                        source_hash=key.source_hash,
                        language=target_language,
                        translated=translated_text,
                        model=model_name,
                    )
                )
            await self._write_cache_safely(to_persist, request_id=request_id)

        resolved_items: list[tuple[str, bool]] = []
        for key in keys_per_position:
            cached_entry = cached_map.get(key.cache_id)
            if cached_entry is not None:
                resolved_items.append((cached_entry.translated, True))
            else:
                resolved_items.append((fresh_map[key.cache_id], False))

        return self._build_response(
            request=request,
            resolved_items=resolved_items,
            model=model_name,
        )

    def _validate_domain_limits(self, request: TranslateRequest) -> None:
        if request.target_language not in self._supported_languages:
            supported = ", ".join(self._settings.supported_languages)
            raise BadUserInputError(
                f"El idioma destino '{request.target_language}' no está soportado. "
                f"Idiomas disponibles: {supported}."
            )

        items = request.items
        if len(items) > self._settings.ai_llm_max_batch_size:
            raise BadUserInputError(
                f"El lote excede el máximo permitido de "
                f"{self._settings.ai_llm_max_batch_size} textos por solicitud."
            )

        max_len = self._settings.ai_max_text_length
        for item in items:
            if len(item) > max_len:
                raise BadUserInputError(
                    f"Cada texto a traducir no puede superar los {max_len} caracteres."
                )

    async def _read_cache_safely(
        self,
        ids: list[str],
        *,
        request_id: str | None,
    ) -> dict[str, CachedTranslation]:
        try:
            return await self._cache.get_translations(ids)
        except RepositoryCacheError as exc:
            logger.warning(
                "Error consultando caché de traducciones; continuando con LLM",
                extra={
                    "request_id": request_id,
                    "graphql_code": exc.graphql_code,
                    "reason": str(exc),
                },
            )
            return {}

    async def _write_cache_safely(
        self,
        entries: list[TranslationCacheWrite],
        *,
        request_id: str | None,
    ) -> None:
        try:
            await self._cache.save_translations(entries)
        except RepositoryCacheError as exc:
            logger.warning(
                "Error persistiendo traducciones en caché; devolviendo resultado al cliente",
                extra={
                    "request_id": request_id,
                    "graphql_code": exc.graphql_code,
                    "entries_count": len(entries),
                    "reason": str(exc),
                },
            )

    @staticmethod
    def _build_response(
        *,
        request: TranslateRequest,
        resolved_items: list[tuple[str, bool]],
        model: str,
    ) -> TranslateSingleResponse | TranslateBatchResponse:
        if not request.is_batch:
            translated_text, is_cached = resolved_items[0]
            return TranslateSingleResponse(
                translated_text=translated_text,
                target_language=request.target_language,
                cached=is_cached,
                model=model,
            )

        translations = [
            TranslatedItem(translated_text=text, cached=is_cached)
            for text, is_cached in resolved_items
        ]
        cached_count = sum(1 for _, is_cached in resolved_items if is_cached)
        return TranslateBatchResponse(
            translations=translations,
            target_language=request.target_language,
            cached_count=cached_count,
            model=model,
        )
