from typing import Any, Literal

from fastapi import APIRouter, Query

from app.clients.repository_graphql import (
    RepositoryError,
    RepositoryGraphQLClient,
    RepositoryUnavailableError,
)
from app.errors import ApiError, bad_user_input, repository_unavailable

ANOMALY_TYPES: tuple[str, ...] = (
    "duplicate_movie",
    "invalid_year",
    "invalid_runtime",
    "invalid_genres",
    "invalid_imdb_rating",
    "title_whitespace",
    "spam_review",
    "invalid_review_user",
    "invalid_review_rating",
    "duplicate_movie_review",
    "invalid_date",
    "orphan_review",
    "duplicate_vote",
    "llm_rating_inference",
)

AnomalyType = Literal[
    "duplicate_movie",
    "invalid_year",
    "invalid_runtime",
    "invalid_genres",
    "invalid_imdb_rating",
    "title_whitespace",
    "spam_review",
    "invalid_review_user",
    "invalid_review_rating",
    "duplicate_movie_review",
    "invalid_date",
    "orphan_review",
    "duplicate_vote",
    "llm_rating_inference",
]

DEFAULT_PAGE = 1
DEFAULT_LIMIT = 20
MAX_LIMIT = 100


def build_audit_router(repository: RepositoryGraphQLClient) -> APIRouter:
    """Rutas internas consumidas por api-gateway (`/api/audit/*`) con el contrato de audit.ts."""
    router = APIRouter(prefix="/internal/audit")

    @router.get("/summary")
    async def summary() -> dict[str, Any]:
        raw = await _call(repository.audit_summary())
        by_type = raw.get("byType") or {}
        return {
            "runId": raw.get("runId"),
            "curationStatus": raw.get("curationStatus") or "pending",
            "totalRecords": int(raw.get("totalRecords") or 0),
            "byType": {anomaly: int(by_type.get(anomaly, 0)) for anomaly in ANOMALY_TYPES},
            "byTypeAndStatus": _by_type_and_status(raw.get("byTypeAndStatus")),
            "updatedAt": raw.get("updatedAt"),
        }

    @router.get("/entries")
    async def entries(
        type: AnomalyType | None = Query(default=None),
        page: int = Query(default=DEFAULT_PAGE),
        limit: int = Query(default=DEFAULT_LIMIT),
    ) -> dict[str, Any]:
        if page < 1:
            raise bad_user_input("El parámetro 'page' debe ser mayor o igual a 1.")
        if limit < 1 or limit > MAX_LIMIT:
            raise bad_user_input(f"El parámetro 'limit' debe estar entre 1 y {MAX_LIMIT}.")

        raw = await _call(repository.audit_entries(type, page, limit))
        return {
            "items": [_map_entry(item) for item in raw.get("items", [])],
            "page": raw["page"],
            "limit": raw["limit"],
            "total": raw["total"],
            "totalPages": raw["totalPages"],
            "hasNextPage": raw["hasNextPage"],
            "hasPrevPage": raw["hasPrevPage"],
        }

    return router


def _by_type_and_status(raw: Any) -> dict[str, dict[str, int]]:
    """Desglose por acción (`fixed`, `removed`, ...) de cada tipo; `{}` si no hay registros."""
    source = raw if isinstance(raw, dict) else {}
    result: dict[str, dict[str, int]] = {}
    for anomaly in ANOMALY_TYPES:
        statuses = source.get(anomaly)
        result[anomaly] = (
            {str(status): int(count) for status, count in statuses.items() if int(count) > 0}
            if isinstance(statuses, dict)
            else {}
        )
    return result


async def _call(awaitable):
    try:
        return await awaitable
    except RepositoryUnavailableError as exc:
        raise repository_unavailable() from exc
    except RepositoryError as exc:
        if exc.code == "BAD_USER_INPUT":
            raise bad_user_input(exc.message) from exc
        raise ApiError(502, exc.code, exc.message) from exc


def _map_entry(item: dict[str, Any]) -> dict[str, Any]:
    llm = item.get("llm")
    return {
        "id": item["id"],
        "runId": item["runId"],
        "anomalyType": item["anomalyType"],
        "collection": item["collection"],
        "documentId": item["documentId"],
        "documentLabel": item.get("documentLabel"),
        "field": item["field"],
        "before": item.get("before"),
        "after": item.get("after"),
        "reason": item["reason"],
        "llm": (
            {
                "model": llm.get("model"),
                "justification": llm.get("justification"),
                "confidence": llm.get("confidence"),
                "sourceComment": llm.get("sourceComment"),
            }
            if isinstance(llm, dict)
            else None
        ),
        "status": item["status"],
        "createdAt": item["createdAt"],
    }
