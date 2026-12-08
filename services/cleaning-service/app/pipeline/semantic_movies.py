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
from app.llm.prompts import MOVIES_SYSTEM, movies_schema, render_movies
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


def validate_value(task: MovieTask, value: Any) -> Any:
    """Acepta solo valores dentro del contrato; cualquier otro se descarta (→ `None`)."""
    if value is None or not is_number(value):
        return None
    if task.field == "year":
        return int(value) if float(value).is_integer() and int(value) in task.candidates else None
    rounded = round(float(value), 1)
    return rounded if IMDB_RATING_MIN <= rounded <= IMDB_RATING_MAX else None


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
        items = [
            {"title": t.title, "field": t.field, "raw": t.raw, "candidates": t.candidates}
            for t in chunk
        ]
        try:
            answer = await self._llm.generate_json(
                MOVIES_SYSTEM, render_movies(items), movies_schema(len(chunk))
            )
        except LLMResponseError as exc:
            logger.warning("Lote de películas sin respuesta válida del LLM: %s", exc)
            return {}
        values = answer.get("values")
        if not isinstance(values, list) or len(values) != len(chunk):
            logger.warning("El LLM devolvió una cantidad de valores distinta a la del lote")
            return {}
        out: dict[str, tuple[Any, str]] = {}
        for task, proposed in zip(chunk, values):
            value = validate_value(task, proposed)
            out[task.key] = (value, _justification(task, proposed, value))
        return out


def _justification(task: MovieTask, proposed: Any, value: Any) -> str:
    if value is not None:
        if task.field == "year":
            return f"El modelo eligió {value} entre los años candidatos {list(task.candidates)}."
        return f"El modelo interpretó {task.raw!r} como un error de escala y lo llevó a {value}."
    if proposed is not None:
        return f"El modelo propuso {proposed!r}, fuera del contrato del campo; se marca como no disponible."
    return "El modelo no encontró un valor recuperable; se marca como no disponible."
