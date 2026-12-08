"""Construcción de entradas `AuditLogInput` compartida por todas las fases."""

from typing import Any

from app.clients.repository_graphql import RepositoryGraphQLClient


def audit_entry(
    *,
    run_id: str,
    anomaly_type: str,
    collection: str,
    document_id: str,
    field: str,
    before: Any,
    after: Any,
    reason: str,
    status: str,
    label: str | None = None,
) -> dict[str, Any]:
    """Entrada de auditoría determinística.

    `repository` deriva el `_id` de `runId|collection|documentId|anomalyType|field`, así
    que reintentar la misma corrección dentro de una corrida no duplica registros.
    """
    return {
        "runId": run_id,
        "anomalyType": anomaly_type,
        "collection": collection,
        "documentId": document_id,
        "documentLabel": label or None,
        "field": field,
        "before": before,
        "after": after,
        "reason": reason,
        "status": status,
    }


async def write_in_chunks(
    repository: RepositoryGraphQLClient,
    entries: list[dict[str, Any]],
    chunk_size: int,
) -> int:
    written = 0
    for start in range(0, len(entries), chunk_size):
        chunk = entries[start : start + chunk_size]
        await repository.insert_audit_logs(chunk)
        written += len(chunk)
    return written
