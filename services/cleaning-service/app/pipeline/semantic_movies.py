"""Fase 5a: casos residuales de `movies` resueltos con LLM vía Repository MCP.

Llegan acá solo los valores que las reglas no pudieron resolver con certeza:
ratings de IMDb fuera de `0..10` y años con más de un candidato (D1 y D3).
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from app.clients.repository_mcp import McpSession
from app.config import Settings
from app.llm.base import LLMProvider, LLMResponseError
from app.llm.prompts import (
    IMDB_SYSTEM,
    YEARS_SYSTEM,
    imdb_schema,
    render_imdb,
    render_years,
    years_schema,
)
from app.pipeline.movies_rules import (
    IMDB_RATING_MAX,
    IMDB_RATING_MIN,
    MOVIE_YEAR_MAX,
    MOVIE_YEAR_MIN,
    is_number,
)

logger = logging.getLogger(__name__)

_YEAR_TOKEN_RE = re.compile(r"(?<!\d)(\d{4})(?!\d)")
_NUMERIC_RE = re.compile(r"^-?\d+(?:\.\d+)?$")


@dataclass(frozen=True)
class MovieTask:
    key: str
    movie_id: str
    title: str
    field: str  # "year" | "imdb_rating"
    raw: Any
    candidates: tuple[int, ...] = ()


@dataclass
class SemanticMoviesResult:
    tasks: int = 0
    resolved_by_llm: int = 0
    fallback_null: int = 0
    rejected: list[dict[str, Any]] = field(default_factory=list)


def tasks_from_item(item: dict[str, Any]) -> list[MovieTask]:
    """Detecta en un ítem de `get_anomalous_movies_batch` los casos delegados al LLM."""
    tasks: list[MovieTask] = []
    raw = item.get("raw_fields") or {}
    movie_id = str(item["id"])
    title = str(item.get("title") or "")

    year = raw.get("year")
    if isinstance(year, str):
        candidates = tuple(
            dict.fromkeys(
                int(tok)
                for tok in _YEAR_TOKEN_RE.findall(year)
                if MOVIE_YEAR_MIN <= int(tok) <= MOVIE_YEAR_MAX
            )
        )
        if len(candidates) > 1:
            tasks.append(MovieTask(f"{movie_id}:year", movie_id, title, "year", year, candidates))

    imdb = raw.get("imdb") if isinstance(raw.get("imdb"), dict) else {}
    rating = imdb.get("rating")
    numeric: float | None = None
    if is_number(rating):
        numeric = float(rating)
    elif isinstance(rating, str) and _NUMERIC_RE.match(rating.strip()):
        numeric = float(rating.strip())
    if numeric is not None and not (IMDB_RATING_MIN <= numeric <= IMDB_RATING_MAX):
        tasks.append(MovieTask(f"{movie_id}:imdb_rating", movie_id, title, "imdb_rating", rating))
    return tasks


def _numeric(raw: Any) -> float | None:
    if is_number(raw):
        return float(raw)
    if isinstance(raw, str) and _NUMERIC_RE.match(raw.strip()):
        return float(raw.strip())
    return None


def decide_imdb(task: MovieTask, label: Any) -> tuple[Any, str] | None:
    """El LLM decide si es un error de escala; el reescalado `x/10` lo calcula el código."""
    if label == "irrecuperable":
        return None, f"El modelo consideró {task.raw!r} irrecuperable como rating; se marca como no disponible."
    if label != "escala 0-100":
        return None  # etiqueta fuera del enum: se trata como respuesta inválida
    value = _numeric(task.raw)
    rescaled = round(value / 10, 1) if value is not None else None
    if rescaled is None or not (IMDB_RATING_MIN <= rescaled <= IMDB_RATING_MAX):
        return None, f"El modelo lo interpretó como escala 0-100, pero {task.raw!r} no entra en 0-10 al reescalarlo; se marca como no disponible."
    return rescaled, f"El modelo interpretó {task.raw!r} como un rating en escala 0-100; se reescaló a {rescaled}."


def decide_year(task: MovieTask, position: Any) -> tuple[Any, str]:
    if isinstance(position, int) and not isinstance(position, bool) and 0 <= position < len(task.candidates):
        year = task.candidates[position]
        return year, f"El modelo eligió {year} entre los años candidatos {list(task.candidates)}."
    return None, f"El modelo no eligió un año plausible entre {list(task.candidates)}; se marca como no disponible."


class SemanticMoviesStage:
    def __init__(self, llm: LLMProvider, settings: Settings) -> None:
        self._llm = llm
        self._batch = settings.llm_batch_size
        self._mcp_batch = settings.mcp_batch_size

    async def collect_tasks(self, session: McpSession) -> list[MovieTask]:
        tasks: list[MovieTask] = []
        after_id: str | None = None
        while True:
            page = await session.get_anomalous_movies_batch(after_id, self._mcp_batch)
            for item in page.get("items", []):
                tasks.extend(tasks_from_item(item))
            after_id = page.get("next_cursor")
            if not page.get("has_more") or not after_id:
                return tasks

    async def run(self, session: McpSession, run_id: str) -> SemanticMoviesResult:
        tasks = await self.collect_tasks(session)
        result = SemanticMoviesResult(tasks=len(tasks))
        # Lotes homogéneos por campo: cada uno usa su propio prompt y esquema.
        tasks.sort(key=lambda task: task.field)
        fixes: list[dict[str, Any]] = []
        for start in range(0, len(tasks), self._batch):
            chunk = tasks[start : start + self._batch]
            decisions = await self._decide(chunk)
            for task in chunk:
                value, justification = decisions.get(
                    task.key,
                    (None, "El modelo no devolvió una respuesta válida; se marca como no disponible."),
                )
                if value is None:
                    result.fallback_null += 1
                else:
                    result.resolved_by_llm += 1
                fixes.append(
                    {
                        "movie_id": task.movie_id,
                        "field": task.field,
                        "new_value": value,
                        "reason": justification,
                        "justification": justification,
                    }
                )

        for start in range(0, len(fixes), self._mcp_batch):
            applied = await session.apply_movie_curation_decisions(
                run_id, self._llm.model, fixes[start : start + self._mcp_batch]
            )
            result.rejected.extend(applied.get("rejected") or [])
        logger.info(
            "Fase 5a completada: %d casos, %d resueltos por el LLM, %d marcados no disponibles",
            result.tasks,
            result.resolved_by_llm,
            result.fallback_null,
        )
        return result

    async def _decide(self, chunk: list[MovieTask]) -> dict[str, tuple[Any, str]]:
        out: dict[str, tuple[Any, str]] = {}
        imdb = [t for t in chunk if t.field == "imdb_rating"]
        years = [t for t in chunk if t.field == "year"]
        if imdb:
            labels = await self._ask(IMDB_SYSTEM, render_imdb(_items(imdb)), imdb_schema(len(imdb)), "labels", len(imdb))
            for task, label in zip(imdb, labels or []):
                decision = decide_imdb(task, label)
                if decision is not None:
                    out[task.key] = decision
        if years:
            positions = await self._ask(YEARS_SYSTEM, render_years(_items(years)), years_schema(len(years)), "positions", len(years))
            for task, position in zip(years, positions or []):
                out[task.key] = decide_year(task, position)
        return out

    async def _ask(self, system: str, user: str, schema: dict[str, Any], key: str, count: int) -> list[Any] | None:
        try:
            answer = await self._llm.generate_json(system, user, schema)
        except LLMResponseError as exc:
            logger.warning("Lote de películas sin respuesta válida del LLM: %s", exc)
            return None
        values = answer.get(key)
        if not isinstance(values, list) or len(values) != count:
            logger.warning("El LLM devolvió una cantidad de respuestas distinta a la del lote")
            return None
        return values


def _items(tasks: list[MovieTask]) -> list[dict[str, Any]]:
    return [{"title": t.title, "raw": t.raw, "candidates": t.candidates} for t in tasks]
