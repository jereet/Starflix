from bson import ObjectId
from httpx import AsyncClient

from app.db import DatabaseManager
from app.domains.ops.types import AuditAnomalyType

GRAPHQL_ENDPOINT = "/internal/graphql"


async def _gql(
    client: AsyncClient,
    query: str,
    variables: dict | None = None,
) -> dict:
    response = await client.post(
        GRAPHQL_ENDPOINT,
        json={"query": query, "variables": variables or {}},
    )
    assert response.status_code == 200
    return response.json()


async def test_system_state_default_and_isolated_updates(
    graphql_client: AsyncClient,
) -> None:
    query_state = """
    query {
      systemState {
        curation {
          status
          startedAt
          finishedAt
          metrics
        }
        recommendations {
          status
          indexedAt
          version
        }
        dataVersion
        updatedAt
      }
    }
    """
    res_default = await _gql(graphql_client, query_state)
    assert "errors" not in res_default
    state = res_default["data"]["systemState"]
    assert state["curation"]["status"] == "pending"
    assert state["recommendations"]["status"] == "pending"
    assert state["dataVersion"] is None
    assert state["updatedAt"] is None

    mut_curation = """
    mutation UpdateCuration($input: UpdateCurationStateInput!) {
      updateCurationState(input: $input) {
        curation {
          status
          startedAt
          finishedAt
          metrics
        }
        recommendations {
          status
          indexedAt
          version
        }
        dataVersion
        updatedAt
      }
    }
    """
    res_curation = await _gql(
        graphql_client,
        mut_curation,
        {
            "input": {
                "status": "done",
                "startedAt": "2026-06-01T10:00:00Z",
                "finishedAt": "2026-06-01T10:05:00Z",
                "metrics": {"fixed": 42},
                "dataVersion": "curated-20260601",
            }
        },
    )
    assert "errors" not in res_curation
    curation_state = res_curation["data"]["updateCurationState"]
    assert curation_state["curation"]["status"] == "done"
    assert curation_state["curation"]["metrics"] == {"fixed": 42}
    assert curation_state["recommendations"]["status"] == "pending"
    assert curation_state["dataVersion"] == "curated-20260601"

    mut_recs = """
    mutation UpdateRecs($input: UpdateRecommendationsStateInput!) {
      updateRecommendationsState(input: $input) {
        curation {
          status
          startedAt
          finishedAt
          metrics
        }
        recommendations {
          status
          indexedAt
          version
        }
        dataVersion
        updatedAt
      }
    }
    """
    res_recs = await _gql(
        graphql_client,
        mut_recs,
        {
            "input": {
                "status": "ready",
                "indexedAt": "2026-06-01T10:10:00Z",
                "version": "rec-v2",
            }
        },
    )
    assert "errors" not in res_recs
    recs_state = res_recs["data"]["updateRecommendationsState"]
    assert recs_state["recommendations"]["status"] == "ready"
    assert recs_state["recommendations"]["indexedAt"] == "2026-06-01T10:10:00Z"
    assert recs_state["recommendations"]["version"] == "rec-v2"
    # No pisa el subdocumento curation ni dataVersion
    assert recs_state["curation"]["status"] == "done"
    assert recs_state["curation"]["metrics"] == {"fixed": 42}
    assert recs_state["dataVersion"] == "curated-20260601"


async def test_audit_logs_idempotency_summary_and_entries(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    mut_insert = """
    mutation InsertLogs($entries: [AuditLogInput!]!) {
      insertAuditLogs(entries: $entries) {
        matchedCount
        modifiedCount
        upsertedCount
        deletedCount
      }
    }
    """
    entries = [
        {
            "runId": "run-100",
            "anomalyType": "invalid_year",
            "collection": "movies",
            "documentId": "507f1f77bcf86cd799439011",
            "documentLabel": "The Matrix",
            "field": "year",
            "before": {"raw": "1999e"},
            "after": 1999,
            "reason": "Año con sufijo alfabético normalizado a entero.",
            "status": "fixed",
            "createdAt": "2026-06-01T10:01:00Z",
        },
        {
            "runId": "run-100",
            "anomalyType": "llm_rating_inference",
            "collection": "reviews",
            "documentId": "507f1f77bcf86cd799439012",
            "documentLabel": "usr_0001",
            "field": "rating",
            "before": None,
            "after": 5,
            "reason": "Calificación inferida a partir del comentario positivo.",
            "llm": {
                "model": "llama3.1:8b",
                "justification": "El comentario elogia la película sin reservas.",
                "confidence": 0.94,
                "sourceComment": "Obra maestra absoluta.",
            },
            "status": "inferred",
            "createdAt": "2026-06-01T10:02:00Z",
        },
        {
            "runId": "run-099",
            "anomalyType": "spam_review",
            "collection": "reviews",
            "documentId": "507f1f77bcf86cd799439013",
            "field": "comment",
            "before": {"text": "buy crypto"},
            "after": None,
            "reason": "Comentario spam eliminado.",
            "status": "removed",
            "createdAt": "2026-05-30T08:00:00Z",
        },
    ]

    first = await _gql(graphql_client, mut_insert, {"entries": entries})
    assert "errors" not in first
    assert first["data"]["insertAuditLogs"]["upsertedCount"] == 3

    # Re-inserción idempotente no debe duplicar documentos
    second = await _gql(graphql_client, mut_insert, {"entries": entries})
    assert "errors" not in second
    assert second["data"]["insertAuditLogs"]["upsertedCount"] == 0
    assert second["data"]["insertAuditLogs"]["matchedCount"] == 3
    assert await test_db.audit_logs.count_documents({}) == 3

    query_summary = """
    query Summary($runId: String) {
      auditSummary(runId: $runId) {
        runId
        curationStatus
        totalRecords
        byType
        counts {
          anomalyType
          count
        }
        updatedAt
      }
    }
    """
    summary_all = await _gql(graphql_client, query_summary, {"runId": None})
    assert "errors" not in summary_all
    s_all = summary_all["data"]["auditSummary"]
    assert s_all["runId"] == "run-100"
    assert s_all["totalRecords"] == 3
    assert s_all["updatedAt"] == "2026-06-01T10:02:00Z"
    assert len(s_all["byType"]) == 11
    for anomaly in AuditAnomalyType:
        assert anomaly.value in s_all["byType"]
    assert s_all["byType"]["invalid_year"] == 1
    assert s_all["byType"]["llm_rating_inference"] == 1
    assert s_all["byType"]["spam_review"] == 1
    assert s_all["byType"]["duplicate_movie"] == 0
    assert len(s_all["counts"]) == 11

    summary_run = await _gql(graphql_client, query_summary, {"runId": "run-100"})
    assert summary_run["data"]["auditSummary"]["totalRecords"] == 2
    assert summary_run["data"]["auditSummary"]["byType"]["spam_review"] == 0

    query_entries = """
    query Entries($anomalyType: AuditAnomalyType, $runId: String, $page: Int!, $limit: Int!) {
      auditEntries(anomalyType: $anomalyType, runId: $runId, page: $page, limit: $limit) {
        total
        page
        limit
        totalPages
        hasNextPage
        hasPrevPage
        items {
          id
          runId
          anomalyType
          collection
          documentId
          documentLabel
          field
          before
          after
          reason
          llm {
            model
            justification
            confidence
            sourceComment
          }
          status
          createdAt
        }
      }
    }
    """
    page1 = await _gql(
        graphql_client,
        query_entries,
        {"anomalyType": None, "runId": None, "page": 1, "limit": 2},
    )
    assert "errors" not in page1
    p1 = page1["data"]["auditEntries"]
    assert p1["total"] == 3
    assert p1["totalPages"] == 2
    assert p1["hasNextPage"] is True
    assert p1["hasPrevPage"] is False
    assert [item["anomalyType"] for item in p1["items"]] == [
        "llm_rating_inference",
        "invalid_year",
    ]
    assert p1["items"][0]["llm"]["model"] == "llama3.1:8b"

    filtered = await _gql(
        graphql_client,
        query_entries,
        {"anomalyType": "invalid_year", "runId": None, "page": 1, "limit": 10},
    )
    assert filtered["data"]["auditEntries"]["total"] == 1
    assert filtered["data"]["auditEntries"]["items"][0]["documentLabel"] == "The Matrix"


async def test_translations_and_quarantined_movies(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    mut_save = """
    mutation SaveTranslations($entries: [TranslationInput!]!) {
      saveTranslations(entries: $entries) {
        upsertedCount
        matchedCount
      }
    }
    """
    save_res = await _gql(
        graphql_client,
        mut_save,
        {
            "entries": [
                {
                    "id": "hash-es-1",
                    "sourceHash": "src-abc",
                    "language": "es",
                    "translated": "Un programador descubre la verdad.",
                    "model": "llama3.1:8b",
                }
            ]
        },
    )
    assert "errors" not in save_res
    assert save_res["data"]["saveTranslations"]["upsertedCount"] == 1

    query_translations = """
    query GetTranslations($ids: [ID!]!) {
      translations(ids: $ids) {
        id
        sourceHash
        language
        translated
        model
        createdAt
      }
    }
    """
    tr_res = await _gql(
        graphql_client,
        query_translations,
        {"ids": ["hash-es-1", "missing-id"]},
    )
    assert "errors" not in tr_res
    items = tr_res["data"]["translations"]
    assert len(items) == 1
    assert items[0]["id"] == "hash-es-1"
    assert items[0]["translated"] == "Un programador descubre la verdad."

    q_id = ObjectId()
    await test_db.movies_quarantine.insert_one(
        {"_id": q_id, "title": "Duplicate Film", "year": 2001}
    )
    query_quarantine = """
    query Quarantined($page: Int!, $limit: Int!) {
      quarantinedMovies(page: $page, limit: $limit) {
        total
        page
        limit
        items {
          id
          raw
        }
      }
    }
    """
    q_res = await _gql(graphql_client, query_quarantine, {"page": 1, "limit": 10})
    assert "errors" not in q_res
    q_page = q_res["data"]["quarantinedMovies"]
    assert q_page["total"] == 1
    assert q_page["items"][0]["id"] == str(q_id)
    assert q_page["items"][0]["raw"]["title"] == "Duplicate Film"


async def test_ensure_post_curation_indexes_success_and_conflict(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    movie_id = ObjectId()
    await test_db.movies.insert_one({"_id": movie_id, "title": "Inception", "genres": ["Sci-Fi"]})
    await test_db.reviews.insert_one(
        {"_id": ObjectId(), "user_id": "usr_0001", "movie_id": movie_id, "rating": 5}
    )

    mut_indexes = """
    mutation {
      ensurePostCurationIndexes {
        createdIndexes
      }
    }
    """
    ok_res = await _gql(graphql_client, mut_indexes)
    assert "errors" not in ok_res
    created = ok_res["data"]["ensurePostCurationIndexes"]["createdIndexes"]
    assert len(created) == 5

    review_indexes = await test_db.reviews.index_information()
    assert any(
        idx.get("unique") is True and idx.get("key") == [("user_id", 1), ("movie_id", 1)]
        for idx in review_indexes.values()
    )

    # Limpiamos índice único y creamos duplicados para verificar CONFLICT
    await test_db.reviews.drop_indexes()
    await test_db.reviews.insert_one(
        {"_id": ObjectId(), "user_id": "usr_0001", "movie_id": movie_id, "rating": 4}
    )

    conflict_res = await _gql(graphql_client, mut_indexes)
    assert "errors" in conflict_res
    assert conflict_res["errors"][0]["extensions"]["code"] == "CONFLICT"
