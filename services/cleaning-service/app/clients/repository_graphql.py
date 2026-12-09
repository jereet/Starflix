"""Cliente GraphQL asíncrono hacia `repository` (`POST /internal/graphql`).

Cubre todas las operaciones determinísticas de la curación: lecturas crudas en
Extended JSON, parches en lote, cuarentena, auditoría, estado e índices.
"""

from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings


class RepositoryError(Exception):
    """Error devuelto por repository; `code` replica `extensions.code` de GraphQL."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class RepositoryUnavailableError(RepositoryError):
    def __init__(self, message: str) -> None:
        super().__init__("REPOSITORY_UNAVAILABLE", message)


@dataclass(frozen=True)
class RawBatch:
    items: list[dict[str, Any]]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True)
class CurationState:
    status: str
    started_at: str | None
    finished_at: str | None
    metrics: dict[str, Any] | None
    data_version: str | None


_SYSTEM_STATE_FIELDS = """
  curation { status startedAt finishedAt metrics }
  dataVersion
  updatedAt
"""

_BULK_RESULT_FIELDS = "matchedCount modifiedCount upsertedCount deletedCount"

_Q_SYSTEM_STATE = f"query {{ systemState {{ {_SYSTEM_STATE_FIELDS} }} }}"

_M_UPDATE_STATE = f"""
mutation($input: UpdateCurationStateInput!) {{
  updateCurationState(input: $input) {{ {_SYSTEM_STATE_FIELDS} }}
}}
"""

_Q_RAW_MOVIES = """
query($afterId: ID, $limit: Int!, $filter: ExtendedJSON) {
  rawMoviesBatch(afterId: $afterId, limit: $limit, filter: $filter) {
    items { id raw } nextCursor hasMore
  }
}
"""

_Q_RAW_REVIEWS = """
query($afterId: ID, $limit: Int!, $filter: ExtendedJSON) {
  rawReviewsBatch(afterId: $afterId, limit: $limit, filter: $filter) {
    items { id raw } nextCursor hasMore
  }
}
"""

_Q_QUARANTINED_MOVIES = """
query($page: Int!, $limit: Int!) {
  quarantinedMovies(page: $page, limit: $limit) {
    items { id raw } page totalPages hasNextPage
  }
}
"""

_M_BULK_MOVIES = f"""
mutation($patches: [MovieCurationPatchInput!]!) {{
  bulkCurateMovies(patches: $patches) {{ {_BULK_RESULT_FIELDS} }}
}}
"""

_M_QUARANTINE = """
mutation($items: [QuarantineMovieInput!]!) {
  quarantineMovies(items: $items) { quarantinedCount deletedCount missingIds }
}
"""

_M_BULK_REVIEWS = f"""
mutation($patches: [ReviewCurationPatchInput!], $deleteIds: [ID!]) {{
  bulkCurateReviews(patches: $patches, deleteIds: $deleteIds) {{ {_BULK_RESULT_FIELDS} }}
}}
"""

_M_AUDIT = f"""
mutation($entries: [AuditLogInput!]!) {{
  insertAuditLogs(entries: $entries) {{ {_BULK_RESULT_FIELDS} }}
}}
"""

_M_INDEXES = "mutation { ensurePostCurationIndexes { createdIndexes } }"

_M_MATERIALIZE_USERS = "mutation { materializeUsers { materializedCount } }"

_Q_AUDIT_SUMMARY = """
query { auditSummary { runId curationStatus totalRecords byType byTypeAndStatus updatedAt } }
"""

_Q_AUDIT_ENTRIES = """
query($anomalyType: AuditAnomalyType, $page: Int!, $limit: Int!) {
  auditEntries(anomalyType: $anomalyType, page: $page, limit: $limit) {
    items {
      id runId anomalyType collection documentId documentLabel field
      before after reason status createdAt
      llm { model justification confidence sourceComment }
    }
    page limit total totalPages hasNextPage hasPrevPage
  }
}
"""


class RepositoryGraphQLClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._url = settings.graphql_url
        self._client = httpx.AsyncClient(
            timeout=settings.repository_timeout_ms / 1000.0,
            transport=transport,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def execute(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            res = await self._client.post(
                self._url, json={"query": query, "variables": variables or {}}
            )
        except httpx.HTTPError as exc:
            raise RepositoryUnavailableError(f"repository no responde: {exc}") from exc

        if res.status_code >= 500:
            raise RepositoryUnavailableError(f"repository respondió HTTP {res.status_code}")
        try:
            body = res.json()
        except ValueError as exc:
            raise RepositoryUnavailableError("repository devolvió una respuesta no JSON") from exc

        errors = body.get("errors") or []
        if errors:
            first = errors[0]
            code = str((first.get("extensions") or {}).get("code") or "GRAPHQL_ERROR")
            message = str(first.get("message") or "Error GraphQL sin mensaje")
            if code == "DATABASE_UNAVAILABLE":
                raise RepositoryUnavailableError(message)
            raise RepositoryError(code, message)
        data = body.get("data")
        if not isinstance(data, dict):
            raise RepositoryUnavailableError("repository devolvió una respuesta sin 'data'")
        return data

    # --- Estado de curación ---

    async def get_system_state(self) -> CurationState:
        data = await self.execute(_Q_SYSTEM_STATE)
        return _to_state(data["systemState"])

    async def update_curation_state(self, **fields: Any) -> CurationState:
        data = await self.execute(_M_UPDATE_STATE, {"input": fields})
        return _to_state(data["updateCurationState"])

    # --- Lecturas crudas por cursor ---

    async def raw_movies_batch(
        self, after_id: str | None, limit: int, filter: dict[str, Any] | None = None
    ) -> RawBatch:
        data = await self.execute(
            _Q_RAW_MOVIES, {"afterId": after_id, "limit": limit, "filter": filter}
        )
        return _to_batch(data["rawMoviesBatch"])

    async def raw_reviews_batch(
        self, after_id: str | None, limit: int, filter: dict[str, Any] | None = None
    ) -> RawBatch:
        data = await self.execute(
            _Q_RAW_REVIEWS, {"afterId": after_id, "limit": limit, "filter": filter}
        )
        return _to_batch(data["rawReviewsBatch"])

    async def quarantined_movies(self, page: int, limit: int) -> dict[str, Any]:
        """Página de `movies_quarantine` (para reasignar reseñas a la película canónica)."""
        data = await self.execute(_Q_QUARANTINED_MOVIES, {"page": page, "limit": limit})
        return data["quarantinedMovies"]

    # --- Escrituras en lote ---

    async def bulk_curate_movies(self, patches: list[dict[str, Any]]) -> dict[str, int]:
        data = await self.execute(_M_BULK_MOVIES, {"patches": patches})
        return data["bulkCurateMovies"]

    async def quarantine_movies(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        data = await self.execute(_M_QUARANTINE, {"items": items})
        return data["quarantineMovies"]

    async def bulk_curate_reviews(
        self,
        patches: list[dict[str, Any]] | None = None,
        delete_ids: list[str] | None = None,
    ) -> dict[str, int]:
        data = await self.execute(
            _M_BULK_REVIEWS, {"patches": patches or None, "deleteIds": delete_ids or None}
        )
        return data["bulkCurateReviews"]

    async def insert_audit_logs(self, entries: list[dict[str, Any]]) -> dict[str, int]:
        data = await self.execute(_M_AUDIT, {"entries": entries})
        return data["insertAuditLogs"]

    async def ensure_post_curation_indexes(self) -> list[str]:
        data = await self.execute(_M_INDEXES)
        return list(data["ensurePostCurationIndexes"]["createdIndexes"])

    async def materialize_users(self) -> int:
        data = await self.execute(_M_MATERIALIZE_USERS)
        return int(data["materializeUsers"]["materializedCount"])

    # --- Auditoría (lecturas para /internal/audit/*) ---

    async def audit_summary(self) -> dict[str, Any]:
        data = await self.execute(_Q_AUDIT_SUMMARY)
        return data["auditSummary"]

    async def audit_entries(
        self, anomaly_type: str | None, page: int, limit: int
    ) -> dict[str, Any]:
        data = await self.execute(
            _Q_AUDIT_ENTRIES, {"anomalyType": anomaly_type, "page": page, "limit": limit}
        )
        return data["auditEntries"]


def _to_state(raw: dict[str, Any]) -> CurationState:
    curation = raw.get("curation") or {}
    metrics = curation.get("metrics")
    return CurationState(
        status=str(curation.get("status") or "pending"),
        started_at=curation.get("startedAt"),
        finished_at=curation.get("finishedAt"),
        metrics=metrics if isinstance(metrics, dict) else None,
        data_version=raw.get("dataVersion"),
    )


def _to_batch(raw: dict[str, Any]) -> RawBatch:
    return RawBatch(
        items=[item["raw"] for item in raw.get("items", [])],
        next_cursor=raw.get("nextCursor"),
        has_more=bool(raw.get("hasMore")),
    )
