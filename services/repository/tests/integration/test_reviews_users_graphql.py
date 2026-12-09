from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from httpx import AsyncClient
import pytest

from app.db import DatabaseManager


async def _gql(
    client: AsyncClient,
    query: str,
    variables: dict[str, Any] | None = None,
) -> dict[str, Any]:
    resp = await client.post(
        "/internal/graphql",
        json={"query": query, "variables": variables or {}},
    )
    assert resp.status_code == 200
    return resp.json()


@pytest.mark.asyncio
async def test_reviews_by_movie_and_pagination(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    movie_id = ObjectId()
    other_movie_id = ObjectId()
    await test_db.movies.insert_one({"_id": movie_id, "title": "Matrix"})

    docs = [
        {
            "_id": ObjectId(),
            "movie_id": movie_id,
            "user_id": "usr_0001",
            "user_name": "Alice",
            "user_email": "alice@example.com",
            "rating": 5,
            "comment": "Oldest",
            "date": datetime(2024, 1, 1, tzinfo=timezone.utc),
        },
        {
            "_id": ObjectId(),
            "movie_id": movie_id,
            "user_id": "usr_0002",
            "user_name": "Bob",
            "user_email": "bob@example.com",
            "rating": "4",
            "comment": "Middle",
            "date": datetime(2024, 2, 1, tzinfo=timezone.utc),
        },
        {
            "_id": ObjectId(),
            "movie_id": movie_id,
            "user_id": "usr_0003",
            "user_name": "Carol",
            "user_email": "carol@example.com",
            "rating": 3,
            "comment": "Newest",
            "date": datetime(2024, 3, 1, tzinfo=timezone.utc),
        },
        {
            "_id": ObjectId(),
            "movie_id": other_movie_id,
            "user_id": "usr_0004",
            "user_name": "Dave",
            "user_email": "dave@example.com",
            "rating": 5,
            "comment": "Other movie",
            "date": datetime(2024, 4, 1, tzinfo=timezone.utc),
        },
    ]
    await test_db.reviews.insert_many(docs)

    query = """
    query($movieId: ID!, $page: Int!, $limit: Int!) {
      reviewsByMovie(movieId: $movieId, page: $page, limit: $limit) {
        items {
          id
          movieId
          userId
          rating
          comment
          date
          source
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
    payload = await _gql(
        graphql_client,
        query,
        {"movieId": str(movie_id), "page": 1, "limit": 2},
    )
    assert "errors" not in payload
    page_data = payload["data"]["reviewsByMovie"]
    assert page_data["total"] == 3
    assert page_data["totalPages"] == 2
    assert page_data["hasNextPage"] is True
    assert page_data["hasPrevPage"] is False
    assert [item["comment"] for item in page_data["items"]] == ["Newest", "Middle"]
    assert [item["rating"] for item in page_data["items"]] == [3, 4]
    assert all(item["source"] == "dataset" for item in page_data["items"])


@pytest.mark.asyncio
async def test_reviews_cursor_only_rated_and_raw_reviews_batch(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    movie_id = ObjectId()
    id_valid_1 = ObjectId()
    id_invalid_user = ObjectId()
    id_invalid_rating = ObjectId()
    id_valid_2 = ObjectId()
    dt = datetime(2024, 6, 15, 8, 0, 0, tzinfo=timezone.utc)

    await test_db.reviews.insert_many(
        [
            {
                "_id": id_valid_1,
                "movie_id": movie_id,
                "user_id": "usr_0010",
                "user_name": "U10",
                "user_email": "u10@example.com",
                "rating": 5,
                "comment": "Valid 1",
                "date": dt,
            },
            {
                "_id": id_invalid_user,
                "movie_id": movie_id,
                "user_id": "usr_0000",
                "user_name": "Bad",
                "user_email": "bad@example.com",
                "rating": 4,
                "comment": "Invalid user",
                "date": dt,
            },
            {
                "_id": id_invalid_rating,
                "movie_id": movie_id,
                "user_id": "usr_0011",
                "user_name": "U11",
                "user_email": "u11@example.com",
                "rating": 999,
                "comment": "Invalid rating",
                "date": dt,
            },
            {
                "_id": id_valid_2,
                "movie_id": movie_id,
                "user_id": "usr_0012",
                "user_name": "U12",
                "user_email": "u12@example.com",
                "rating": 2,
                "comment": "Valid 2",
                "date": dt,
            },
        ]
    )

    cursor_query = """
    query($afterId: ID, $limit: Int!, $onlyRated: Boolean!) {
      reviewsCursor(afterId: $afterId, limit: $limit, onlyRated: $onlyRated) {
        items { id userId rating }
        nextCursor
        hasMore
      }
    }
    """
    first_page = await _gql(
        graphql_client,
        cursor_query,
        {"afterId": None, "limit": 1, "onlyRated": True},
    )
    assert "errors" not in first_page
    batch1 = first_page["data"]["reviewsCursor"]
    assert batch1["hasMore"] is True
    assert batch1["nextCursor"] == str(id_valid_1)
    assert [item["userId"] for item in batch1["items"]] == ["usr_0010"]

    second_page = await _gql(
        graphql_client,
        cursor_query,
        {"afterId": batch1["nextCursor"], "limit": 10, "onlyRated": True},
    )
    assert "errors" not in second_page
    batch2 = second_page["data"]["reviewsCursor"]
    assert batch2["hasMore"] is False
    assert batch2["nextCursor"] is None
    assert [item["userId"] for item in batch2["items"]] == ["usr_0012"]

    raw_query = """
    query($limit: Int!) {
      rawReviewsBatch(limit: $limit) {
        items { id raw }
        hasMore
      }
    }
    """
    raw_payload = await _gql(graphql_client, raw_query, {"limit": 1})
    assert "errors" not in raw_payload
    raw_batch = raw_payload["data"]["rawReviewsBatch"]
    assert raw_batch["hasMore"] is True
    raw_doc = raw_batch["items"][0]["raw"]
    assert raw_doc["_id"] == {"$oid": str(id_valid_1)}
    assert raw_doc["movie_id"] == {"$oid": str(movie_id)}
    assert "$date" in raw_doc["date"]


@pytest.mark.asyncio
async def test_lazy_users_materialization_excludes_invalid_ids(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    movie_id = ObjectId()
    await test_db.reviews.insert_many(
        [
            {
                "_id": ObjectId(),
                "movie_id": movie_id,
                "user_id": "usr_0000",
                "user_name": "Invalid Zero",
                "user_email": "zero@example.com",
                "rating": 3,
                "comment": "zero",
                "date": datetime(2024, 1, 1, tzinfo=timezone.utc),
            },
            {
                "_id": ObjectId(),
                "movie_id": movie_id,
                "user_id": "",
                "user_name": "Empty",
                "user_email": "empty@example.com",
                "rating": 3,
                "comment": "empty",
                "date": datetime(2024, 1, 1, tzinfo=timezone.utc),
            },
            {
                "_id": ObjectId(),
                "movie_id": movie_id,
                "user_id": "usr_0005",
                "user_name": "Elena Rostova",
                "user_email": "elena@example.com",
                "rating": 5,
                "comment": "Great",
                "date": datetime(2024, 1, 1, tzinfo=timezone.utc),
            },
            {
                "_id": ObjectId(),
                "movie_id": movie_id,
                "user_id": "usr_2000",
                "user_name": "Zoe Vance",
                "user_email": "zoe@example.com",
                "rating": 4,
                "comment": "Nice",
                "date": datetime(2024, 1, 1, tzinfo=timezone.utc),
            },
        ]
    )

    # Colección users vacía inicialmente; user("usr_0000") no materializa ni falla.
    invalid_user_payload = await _gql(
        graphql_client,
        'query { user(id: "usr_0000") { id displayName email } }',
    )
    assert "errors" not in invalid_user_payload
    assert invalid_user_payload["data"]["user"] is None
    assert await test_db.users.count_documents({}) == 0

    users_query = """
    query($q: String, $limit: Int!) {
      users(q: $q, limit: $limit) {
        items { id displayName email }
        total
      }
    }
    """
    all_users_payload = await _gql(graphql_client, users_query, {"q": None, "limit": 50})
    assert "errors" not in all_users_payload
    users_res = all_users_payload["data"]["users"]
    assert users_res["total"] == 2
    assert [u["id"] for u in users_res["items"]] == ["usr_0005", "usr_2000"]

    filtered_payload = await _gql(graphql_client, users_query, {"q": "elena", "limit": 50})
    assert filtered_payload["data"]["users"]["total"] == 1
    assert filtered_payload["data"]["users"]["items"][0]["displayName"] == "Elena Rostova"

    valid_user_payload = await _gql(
        graphql_client,
        'query { user(id: "usr_2000") { id displayName email } }',
    )
    assert valid_user_payload["data"]["user"] == {
        "id": "usr_2000",
        "displayName": "Zoe Vance",
        "email": "zoe@example.com",
    }


@pytest.mark.asyncio
async def test_upsert_review_validation_hydration_and_idempotency(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    movie_id = ObjectId()
    await test_db.movies.insert_one({"_id": movie_id, "title": "Inception"})
    await test_db.users.insert_one(
        {"_id": "usr_0007", "displayName": "James Bond", "email": "007@example.com"}
    )

    mutation = """
    mutation($input: UpsertReviewInput!) {
      upsertReview(input: $input) {
        id
        movieId
        userId
        userName
        userEmail
        rating
        comment
        date
        source
      }
    }
    """

    # Rating inválido -> BAD_USER_INPUT (400)
    bad_rating = await _gql(
        graphql_client,
        mutation,
        {
            "input": {
                "movieId": str(movie_id),
                "userId": "usr_0007",
                "rating": 6,
                "comment": "Invalid",
            }
        },
    )
    assert bad_rating["errors"][0]["extensions"]["code"] == "BAD_USER_INPUT"

    # Película inexistente -> NOT_FOUND (404)
    missing_movie = await _gql(
        graphql_client,
        mutation,
        {
            "input": {
                "movieId": str(ObjectId()),
                "userId": "usr_0007",
                "rating": 5,
                "comment": "Missing",
            }
        },
    )
    assert missing_movie["errors"][0]["extensions"]["code"] == "NOT_FOUND"

    # Upsert inicial hidratando desde users y guardando ObjectId + datetime + source="user"
    created = await _gql(
        graphql_client,
        mutation,
        {
            "input": {
                "movieId": str(movie_id),
                "userId": "usr_0007",
                "rating": 4,
                "comment": "Muy buena",
            }
        },
    )
    assert "errors" not in created
    rev1 = created["data"]["upsertReview"]
    assert rev1["userName"] == "James Bond"
    assert rev1["userEmail"] == "007@example.com"
    assert rev1["rating"] == 4
    assert rev1["source"] == "user"

    stored = await test_db.reviews.find_one({"user_id": "usr_0007", "movie_id": movie_id})
    assert stored is not None
    assert isinstance(stored["movie_id"], ObjectId)
    assert isinstance(stored["date"], datetime)
    assert stored["source"] == "user"

    # Segundo upsert por el mismo (user_id, movie_id) actualiza idempotentemente
    updated = await _gql(
        graphql_client,
        mutation,
        {
            "input": {
                "movieId": str(movie_id),
                "userId": "usr_0007",
                "rating": 5,
                "comment": "Obra maestra",
            }
        },
    )
    assert "errors" not in updated
    rev2 = updated["data"]["upsertReview"]
    assert rev2["id"] == rev1["id"]
    assert rev2["rating"] == 5
    assert rev2["comment"] == "Obra maestra"
    assert await test_db.reviews.count_documents({"user_id": "usr_0007", "movie_id": movie_id}) == 1


@pytest.mark.asyncio
async def test_bulk_curate_reviews_patches_and_deletes(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    movie_id = ObjectId()
    id_patch = ObjectId()
    id_delete = ObjectId()
    await test_db.reviews.insert_many(
        [
            {
                "_id": id_patch,
                "movie_id": movie_id,
                "user_id": "usr_0020",
                "user_name": "U20",
                "user_email": "u20@example.com",
                "rating": "4",
                "comment": "Original",
                "date": "06/04/2024",
            },
            {
                "_id": id_delete,
                "movie_id": movie_id,
                "user_id": "usr_0000",
                "user_name": "Bad",
                "user_email": "bad@example.com",
                "rating": None,
                "comment": "Orphan",
                "date": "yesterday",
            },
        ]
    )

    mutation = """
    mutation($patches: [ReviewCurationPatchInput!], $deleteIds: [ID!]) {
      bulkCurateReviews(patches: $patches, deleteIds: $deleteIds) {
        matchedCount
        modifiedCount
        upsertedCount
        deletedCount
      }
    }
    """
    payload = await _gql(
        graphql_client,
        mutation,
        {
            "patches": [
                {
                    "id": str(id_patch),
                    "rating": 4,
                    "dateIso": "2024-04-06T00:00:00Z",
                }
            ],
            "deleteIds": [str(id_delete)],
        },
    )
    assert "errors" not in payload
    res = payload["data"]["bulkCurateReviews"]
    assert res["matchedCount"] == 1
    assert res["modifiedCount"] == 1
    assert res["deletedCount"] == 1

    patched_doc = await test_db.reviews.find_one({"_id": id_patch})
    assert patched_doc is not None
    assert patched_doc["rating"] == 4
    assert patched_doc["comment"] == "Original"
    assert patched_doc["date"] == datetime(2024, 4, 6, 0, 0, tzinfo=timezone.utc)
    assert await test_db.reviews.find_one({"_id": id_delete}) is None


@pytest.mark.asyncio
async def test_bulk_curate_reviews_reassigns_movie_id(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    canonical_id = ObjectId()
    duplicate_id = ObjectId()
    review_id = ObjectId()
    await test_db.movies.insert_one({"_id": canonical_id, "title": "Heat", "year": 1995})
    await test_db.reviews.insert_one(
        {"_id": review_id, "movie_id": duplicate_id, "user_id": "usr_0021", "rating": 4}
    )
    mutation = """
    mutation($patches: [ReviewCurationPatchInput!]) {
      bulkCurateReviews(patches: $patches) { modifiedCount }
    }
    """
    ok = await _gql(
        graphql_client,
        mutation,
        {"patches": [{"id": str(review_id), "movieId": str(canonical_id)}]},
    )
    assert "errors" not in ok
    assert ok["data"]["bulkCurateReviews"]["modifiedCount"] == 1
    doc = await test_db.reviews.find_one({"_id": review_id})
    assert doc is not None and doc["movie_id"] == canonical_id

    missing = await _gql(
        graphql_client,
        mutation,
        {"patches": [{"id": str(review_id), "movieId": str(duplicate_id)}]},
    )
    assert missing["errors"][0]["extensions"]["code"] == "NOT_FOUND"


@pytest.mark.asyncio
async def test_review_by_user_and_movie(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    movie_id = ObjectId()
    await test_db.reviews.insert_many(
        [
            {
                "_id": ObjectId(),
                "movie_id": movie_id,
                "user_id": "usr_0001",
                "rating": 2,
                "comment": "Voto viejo",
                "date": datetime(2024, 1, 1, tzinfo=timezone.utc),
            },
            {
                "_id": ObjectId(),
                "movie_id": movie_id,
                "user_id": "usr_0001",
                "rating": 5,
                "comment": "Voto nuevo",
                "date": datetime(2024, 6, 1, tzinfo=timezone.utc),
            },
        ]
    )

    query = """
    query($userId: ID!, $movieId: ID!) {
      review(userId: $userId, movieId: $movieId) { movieId userId rating comment }
    }
    """
    body = await _gql(graphql_client, query, {"userId": "usr_0001", "movieId": str(movie_id)})
    assert body["data"]["review"] == {
        "movieId": str(movie_id),
        "userId": "usr_0001",
        "rating": 5,
        "comment": "Voto nuevo",
    }

    missing = await _gql(graphql_client, query, {"userId": "usr_0002", "movieId": str(movie_id)})
    assert missing["data"]["review"] is None

    invalid = await _gql(graphql_client, query, {"userId": "usr_9999", "movieId": str(movie_id)})
    assert invalid["errors"][0]["extensions"]["code"] == "BAD_USER_INPUT"


@pytest.mark.asyncio
async def test_reviews_by_user_orders_filters_and_includes_title(
    graphql_client: AsyncClient,
    test_db: DatabaseManager,
) -> None:
    matrix, alien, heat = ObjectId(), ObjectId(), ObjectId()
    orphan = ObjectId()
    await test_db.movies.insert_many(
        [
            {"_id": matrix, "title": "Matrix"},
            {"_id": alien, "title": "Alien"},
            {"_id": heat, "title": "Heat"},
        ]
    )
    base = {"user_id": "usr_0001", "comment": "", "user_name": "Ana"}
    await test_db.reviews.insert_many(
        [
            {**base, "movie_id": matrix, "rating": 4, "date": datetime(2025, 3, 1, tzinfo=timezone.utc)},
            {**base, "movie_id": alien, "rating": "5", "date": datetime(2024, 1, 1, tzinfo=timezone.utc)},
            {**base, "movie_id": heat, "rating": 3, "date": datetime(2025, 5, 1, tzinfo=timezone.utc)},
            {**base, "movie_id": orphan, "rating": 5, "date": datetime(2025, 6, 1, tzinfo=timezone.utc)},
            {**base, "movie_id": heat, "user_id": "usr_0002", "rating": 5},
        ]
    )

    query = """
    query($userId: ID!, $minRating: Int!, $limit: Int!) {
      reviewsByUser(userId: $userId, minRating: $minRating, limit: $limit) {
        movieId
        movieTitle
        rating
      }
    }
    """
    payload = await _gql(
        graphql_client, query, {"userId": "usr_0001", "minRating": 4, "limit": 5}
    )
    assert "errors" not in payload
    items = payload["data"]["reviewsByUser"]
    assert [item["movieTitle"] for item in items] == ["Alien", "Matrix"]
    assert [item["rating"] for item in items] == [5, 4]

    bad = await _gql(graphql_client, query, {"userId": "usr_9999", "minRating": 4, "limit": 5})
    assert bad["errors"][0]["extensions"]["code"] == "BAD_USER_INPUT"
