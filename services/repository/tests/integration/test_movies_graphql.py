from datetime import datetime, timezone

from bson import ObjectId
from httpx import AsyncClient

from app.db import DatabaseManager


async def _gql(
    client: AsyncClient,
    query: str,
    variables: dict | None = None,
) -> dict:
    payload: dict = {"query": query}
    if variables is not None:
        payload["variables"] = variables
    response = await client.post("/internal/graphql", json=payload)
    assert response.status_code == 200
    return response.json()


async def test_movies_search_filter_sort_and_projection(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    id_a = ObjectId("650000000000000000000001")
    id_b = ObjectId("650000000000000000000002")
    id_c = ObjectId("650000000000000000000003")

    await test_db.movies.insert_many(
        [
            {
                "_id": id_a,
                "title": "Learn C++ Today",
                "year": 2021,
                "genres": ["Documentary", "Tech"],
            },
            {
                "_id": id_b,
                "title": "Mastering c++ Patterns",
                "year": 2019,
                "genres": ["Drama", "Tech"],
            },
            {
                "_id": id_c,
                "title": "Alpha Drama",
                "year": 2024,
                "genres": ["Drama"],
            },
        ]
    )

    query = """
    query Movies($page: Int!, $limit: Int!, $q: String, $genre: String, $genres: [String!], $sortBy: MovieSort!) {
      movies(page: $page, limit: $limit, q: $q, genre: $genre, genres: $genres, sortBy: $sortBy) {
        items {
          id
          title
          year
          genres
        }
        page
        limit
        total
        totalPages
        hasNextPage
        hasPrevPage
      }
    }
    """

    res_cpp = await _gql(
        graphql_client,
        query,
        {
            "page": 1,
            "limit": 10,
            "q": "C++",
            "sortBy": "year_desc",
        },
    )
    assert "errors" not in res_cpp
    data = res_cpp["data"]["movies"]
    assert data["total"] == 2
    assert [item["title"] for item in data["items"]] == [
        "Learn C++ Today",
        "Mastering c++ Patterns",
    ]

    res_genre = await _gql(
        graphql_client,
        query,
        {
            "page": 1,
            "limit": 10,
            "genre": "Drama",
            "genres": ["Tech", "Comedy"],
            "sortBy": "title_asc",
        },
    )
    assert "errors" not in res_genre
    assert [item["id"] for item in res_genre["data"]["movies"]["items"]] == [str(id_b)]


async def test_movies_cursor_and_lookup_queries(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    id1 = ObjectId("650000000000000000000011")
    id2 = ObjectId("650000000000000000000012")
    id3 = ObjectId("650000000000000000000013")
    missing_id = ObjectId("650000000000000000000099")

    await test_db.movies.insert_many(
        [
            {"_id": id1, "title": "First", "genres": "Action, Drama"},
            {"_id": id2, "title": "Second", "genres": ["Comedy|Drama"]},
            {"_id": id3, "title": "Third", "genres": ["Drama / Thriller"]},
        ]
    )

    cursor_query = """
    query Cursor($afterId: ID, $limit: Int!) {
      moviesCursor(afterId: $afterId, limit: $limit) {
        items { id title }
        nextCursor
        hasMore
      }
    }
    """
    page1 = await _gql(graphql_client, cursor_query, {"limit": 2})
    assert "errors" not in page1
    b1 = page1["data"]["moviesCursor"]
    assert [i["id"] for i in b1["items"]] == [str(id1), str(id2)]
    assert b1["hasMore"] is True
    assert b1["nextCursor"] == str(id2)

    page2 = await _gql(graphql_client, cursor_query, {"afterId": b1["nextCursor"], "limit": 2})
    assert "errors" not in page2
    b2 = page2["data"]["moviesCursor"]
    assert [i["id"] for i in b2["items"]] == [str(id3)]
    assert b2["hasMore"] is False
    assert b2["nextCursor"] is None

    single = await _gql(
        graphql_client,
        "query($id: ID!) { movie(id: $id) { id title } }",
        {"id": str(id2)},
    )
    assert single["data"]["movie"] == {"id": str(id2), "title": "Second"}

    invalid_single = await _gql(
        graphql_client,
        "query($id: ID!) { movie(id: $id) { id } }",
        {"id": "not-an-oid"},
    )
    assert invalid_single["errors"][0]["extensions"]["code"] == "BAD_USER_INPUT"

    by_ids = await _gql(
        graphql_client,
        "query($ids: [ID!]!) { moviesByIds(ids: $ids) { id title } }",
        {"ids": [str(id3), str(missing_id), str(id1), str(id2)]},
    )
    assert "errors" not in by_ids
    assert [m["id"] for m in by_ids["data"]["moviesByIds"]] == [
        str(id3),
        str(id1),
        str(id2),
    ]

    genres_res = await _gql(graphql_client, "query { genres }")
    assert "errors" not in genres_res
    assert genres_res["data"]["genres"] == ["Action", "Comedy", "Drama", "Thriller"]


async def test_raw_movies_batch_preserves_extended_json(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    oid = ObjectId("650000000000000000000021")
    released_at = datetime(2005, 6, 15, 0, 0, 0, tzinfo=timezone.utc)
    await test_db.movies.insert_one(
        {
            "_id": oid,
            "title": "Raw Film",
            "year": "2005è",
            "released": released_at,
        }
    )

    res = await _gql(
        graphql_client,
        """
        query RawBatch($limit: Int!) {
          rawMoviesBatch(limit: $limit) {
            items { id raw }
            nextCursor
            hasMore
          }
        }
        """,
        {"limit": 10},
    )
    assert "errors" not in res
    batch = res["data"]["rawMoviesBatch"]
    assert batch["hasMore"] is False
    assert len(batch["items"]) == 1
    raw_doc = batch["items"][0]["raw"]
    assert raw_doc["_id"] == {"$oid": str(oid)}
    assert raw_doc["year"] == "2005è"
    assert "$date" in raw_doc["released"]


async def test_bulk_curate_movies_unset_vs_none_and_dot_notation(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    oid = ObjectId("650000000000000000000031")
    await test_db.movies.insert_one(
        {
            "_id": oid,
            "title": "  Old Title  ",
            "year": "1994",
            "runtime": "120 min",
            "genres": "Action, Drama",
            "fullplot": "To be unset",
            "imdb": {"rating": 60, "votes": "1,208", "id": 987654},
        }
    )

    mutation = """
    mutation Curate($patches: [MovieCurationPatchInput!]!) {
      bulkCurateMovies(patches: $patches) {
        matchedCount
        modifiedCount
        upsertedCount
        deletedCount
      }
    }
    """
    res = await _gql(
        graphql_client,
        mutation,
        {
            "patches": [
                {
                    "id": str(oid),
                    "title": "Old Title",
                    "year": None,
                    "imdb": {"rating": 8.4},
                    "unsetFields": ["fullplot"],
                }
            ]
        },
    )
    assert "errors" not in res
    assert res["data"]["bulkCurateMovies"]["matchedCount"] == 1
    assert res["data"]["bulkCurateMovies"]["modifiedCount"] == 1

    updated = await test_db.movies.find_one({"_id": oid})
    assert updated is not None
    assert updated["title"] == "Old Title"
    assert "year" in updated and updated["year"] is None
    assert updated["runtime"] == "120 min"
    assert updated["genres"] == "Action, Drama"
    assert "fullplot" not in updated
    assert updated["imdb"] == {"rating": 8.4, "votes": "1,208", "id": 987654}

    bad_unset = await _gql(
        graphql_client,
        mutation,
        {"patches": [{"id": str(oid), "unsetFields": ["_id"]}]},
    )
    assert bad_unset["errors"][0]["extensions"]["code"] == "BAD_USER_INPUT"


async def test_quarantine_movies_is_idempotent(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    canonical_id = ObjectId("650000000000000000000040")
    dup_id = ObjectId("650000000000000000000041")
    missing_id = ObjectId("650000000000000000000042")

    await test_db.movies.insert_many(
        [
            {"_id": canonical_id, "title": "Canonical", "year": 2000},
            {"_id": dup_id, "title": "Duplicate", "year": 2000},
        ]
    )

    mutation = """
    mutation Quarantine($items: [QuarantineMovieInput!]!) {
      quarantineMovies(items: $items) {
        quarantinedCount
        deletedCount
        missingIds
      }
    }
    """

    first = await _gql(
        graphql_client,
        mutation,
        {
            "items": [
                {
                    "id": str(dup_id),
                    "reason": "duplicate",
                    "canonicalMovieId": str(canonical_id),
                    "runId": "run-001",
                },
                {
                    "id": str(missing_id),
                    "reason": "duplicate",
                },
            ]
        },
    )
    assert "errors" not in first
    assert first["data"]["quarantineMovies"] == {
        "quarantinedCount": 1,
        "deletedCount": 1,
        "missingIds": [str(missing_id)],
    }

    assert await test_db.movies.find_one({"_id": dup_id}) is None
    quarantined = await test_db.movies_quarantine.find_one({"_id": dup_id})
    assert quarantined is not None
    assert quarantined["title"] == "Duplicate"
    assert quarantined["_quarantine"]["reason"] == "duplicate"
    assert quarantined["_quarantine"]["canonicalMovieId"] == str(canonical_id)
    assert quarantined["_quarantine"]["runId"] == "run-001"
    assert isinstance(quarantined["_quarantine"]["quarantinedAt"], datetime)

    retry = await _gql(
        graphql_client,
        mutation,
        {
            "items": [
                {
                    "id": str(dup_id),
                    "reason": "duplicate",
                    "canonicalMovieId": str(canonical_id),
                    "runId": "run-001",
                }
            ]
        },
    )
    assert "errors" not in retry
    assert retry["data"]["quarantineMovies"] == {
        "quarantinedCount": 0,
        "deletedCount": 0,
        "missingIds": [],
    }
