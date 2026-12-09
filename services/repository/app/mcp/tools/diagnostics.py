"""Herramientas MCP de diagnóstico de solo lectura para Repository MCP."""

from collections import defaultdict
from collections.abc import Callable
from typing import Any

from app.domains.movies.service import list_movies
from app.domains.movies.types import MovieSort
from app.domains.ops.service import get_system_state
from app.mcp.context import MCPContext, clamp_batch_limit
from app.mcp.contract_checks import (
    MOVIE_INVALID_GENRES_FILTER,
    MOVIE_INVALID_IMDB_RATING_FILTER,
    MOVIE_INVALID_IMDB_VOTES_FILTER,
    MOVIE_INVALID_RUNTIME_FILTER,
    MOVIE_TITLE_WHITESPACE_FILTER,
    REPEATED_COMMENT_MIN_COUNT,
    REVIEW_INVALID_DATE_FILTER,
    REVIEW_INVALID_USER_FILTER,
    REVIEW_OUT_OF_RANGE_OR_NON_INT_RATING_FILTER,
    REVIEW_SEED_FILTER,
    REVIEW_SUSPICIOUS_STRUCTURAL_COMMENT_FILTER,
    REVIEW_UNRATED_FILTER,
    movie_invalid_year_filter,
    normalize_title_key,
)
from app.mcp.schemas import (
    AnomalousValueGroup,
    AnomalousValueTarget,
    CatalogMovieSummary,
    CurationSnapshotOutput,
    DiscoverAnomalousValuesOutput,
    MovieViolationCounts,
    ReviewViolationCounts,
    SearchCatalogMoviesOutput,
)
from app.scalars import serialize_extended_json

# El filtro se construye por consulta: el de `year` depende del año en curso.
_SCALAR_TARGET_SPECS: dict[str, tuple[str, Callable[[], dict[str, Any]], str]] = {
    "movie_year": ("movies", movie_invalid_year_filter, "year"),
    "movie_runtime": ("movies", lambda: MOVIE_INVALID_RUNTIME_FILTER, "runtime"),
    "movie_genres": ("movies", lambda: MOVIE_INVALID_GENRES_FILTER, "genres"),
    "movie_imdb_rating": ("movies", lambda: MOVIE_INVALID_IMDB_RATING_FILTER, "imdb.rating"),
    "review_date": ("reviews", lambda: REVIEW_INVALID_DATE_FILTER, "date"),
    "review_rating": ("reviews", lambda: REVIEW_OUT_OF_RANGE_OR_NON_INT_RATING_FILTER, "rating"),
}


def _hashable_key(value: Any) -> Any:
    try:
        hash(value)
        return value
    except TypeError:
        return repr(value)


def _merge_anomalous_group(
    merged: dict[tuple[str, str], AnomalousValueGroup],
    raw_val: Any,
    bson_type: str,
    count: int,
    sample_ids: list[Any],
) -> None:
    serialized = serialize_extended_json(raw_val)
    group = AnomalousValueGroup(
        raw_value=serialized,
        bson_type=bson_type,
        count=count,
        sample_ids=[str(item_id) for item_id in sample_ids],
    )
    dedup_key = (str(serialized).strip().lower(), bson_type)
    existing = merged.get(dedup_key)
    if existing is None or group.count > existing.count:
        merged[dedup_key] = group


async def get_curation_snapshot(ctx: MCPContext) -> CurationSnapshotOutput:
    """Devuelve un resumen completo del estado de curación y conteo de violaciones."""
    curation_status = (await get_system_state(ctx.db)).curation.status.value

    movies_total = await ctx.db.movies.count_documents({})
    reviews_total = await ctx.db.reviews.count_documents({})

    title_whitespace = await ctx.db.movies.count_documents(MOVIE_TITLE_WHITESPACE_FILTER)
    invalid_year = await ctx.db.movies.count_documents(movie_invalid_year_filter())
    invalid_runtime = await ctx.db.movies.count_documents(MOVIE_INVALID_RUNTIME_FILTER)
    invalid_genres = await ctx.db.movies.count_documents(MOVIE_INVALID_GENRES_FILTER)
    invalid_imdb_rating = await ctx.db.movies.count_documents(
        MOVIE_INVALID_IMDB_RATING_FILTER
    )
    invalid_imdb_votes = await ctx.db.movies.count_documents(
        MOVIE_INVALID_IMDB_VOTES_FILTER
    )

    movie_title_docs = await ctx.db.movies.find(
        {}, {"_id": 1, "title": 1, "year": 1}
    ).to_list(length=None)
    duplicate_counts: dict[tuple[str, Any], int] = defaultdict(int)
    valid_movie_ids: set[Any] = set()
    for doc in movie_title_docs:
        valid_movie_ids.add(doc["_id"])
        title_key = normalize_title_key(doc.get("title"))
        if not title_key:
            continue
        duplicate_counts[(title_key, _hashable_key(doc.get("year")))] += 1
    duplicate_groups = sum(1 for count in duplicate_counts.values() if count >= 2)

    invalid_user_reviews = await ctx.db.reviews.count_documents(REVIEW_INVALID_USER_FILTER)
    invalid_dates = await ctx.db.reviews.count_documents(REVIEW_INVALID_DATE_FILTER)
    out_of_range_or_string_ratings = await ctx.db.reviews.count_documents(
        REVIEW_OUT_OF_RANGE_OR_NON_INT_RATING_FILTER
    )
    unrated_reviews = await ctx.db.reviews.count_documents(REVIEW_UNRATED_FILTER)

    orphan_cursor = await ctx.db.reviews.aggregate(
        [{"$group": {"_id": "$movie_id", "count": {"$sum": 1}}}]
    )
    orphan_rows = await orphan_cursor.to_list(length=None)
    orphan_reviews = sum(
        int(row["count"])
        for row in orphan_rows
        if row.get("_id") not in valid_movie_ids
    )

    dup_votes_cursor = await ctx.db.reviews.aggregate(
        [
            {"$group": {"_id": {"u": "$user_id", "m": "$movie_id"}, "c": {"$sum": 1}}},
            {"$match": {"c": {"$gt": 1}}},
            {"$count": "total"},
        ]
    )
    dup_votes_rows = await dup_votes_cursor.to_list(length=1)
    duplicate_vote_groups = int(dup_votes_rows[0]["total"]) if dup_votes_rows else 0

    structural_docs = await ctx.db.reviews.find(
        REVIEW_SUSPICIOUS_STRUCTURAL_COMMENT_FILTER, {"_id": 1}
    ).to_list(length=None)
    suspicious_ids = {doc["_id"] for doc in structural_docs}

    repeated_cursor = await ctx.db.reviews.aggregate(
        [
            {"$match": {**REVIEW_SEED_FILTER, "comment": {"$type": "string"}}},
            {
                "$project": {
                    "_id": 1,
                    "norm": {"$toLower": {"$trim": {"input": "$comment"}}},
                }
            },
            {"$match": {"norm": {"$ne": ""}}},
            {
                "$group": {
                    "_id": "$norm",
                    "count": {"$sum": 1},
                    "ids": {"$push": "$_id"},
                }
            },
            {"$match": {"count": {"$gte": REPEATED_COMMENT_MIN_COUNT}}},
        ]
    )
    repeated_rows = await repeated_cursor.to_list(length=None)
    for row in repeated_rows:
        suspicious_ids.update(row.get("ids", []))

    return CurationSnapshotOutput(
        curation_status=curation_status,
        movies_total=movies_total,
        reviews_total=reviews_total,
        movies=MovieViolationCounts(
            title_whitespace=title_whitespace,
            invalid_year=invalid_year,
            invalid_runtime=invalid_runtime,
            invalid_genres=invalid_genres,
            invalid_imdb_rating=invalid_imdb_rating,
            invalid_imdb_votes=invalid_imdb_votes,
            duplicate_groups=duplicate_groups,
        ),
        reviews=ReviewViolationCounts(
            orphan_reviews=orphan_reviews,
            invalid_user_reviews=invalid_user_reviews,
            duplicate_vote_groups=duplicate_vote_groups,
            invalid_dates=invalid_dates,
            out_of_range_or_string_ratings=out_of_range_or_string_ratings,
            suspicious_comments=len(suspicious_ids),
            unrated_reviews=unrated_reviews,
        ),
    )


async def discover_anomalous_values(
    ctx: MCPContext,
    target: AnomalousValueTarget,
    limit: int = 40,
) -> DiscoverAnomalousValuesOutput:
    """Agrupa valores anómalos distintos por tipo BSON y frecuencia descendente."""
    eff_limit = clamp_batch_limit(limit, ctx.settings, default=40)

    if target == "review_suspicious_comment":
        structural_cursor = await ctx.db.reviews.aggregate(
            [
                {"$match": REVIEW_SUSPICIOUS_STRUCTURAL_COMMENT_FILTER},
                {
                    "$group": {
                        "_id": {"val": "$comment", "bsonType": {"$type": "$comment"}},
                        "count": {"$sum": 1},
                        "sampleIds": {"$push": "$_id"},
                    }
                },
                {"$sort": {"count": -1}},
                {"$limit": eff_limit},
                {
                    "$project": {
                        "_id": 1,
                        "count": 1,
                        "sampleIds": {"$slice": ["$sampleIds", 3]},
                    }
                },
            ]
        )
        structural_rows = await structural_cursor.to_list(length=eff_limit)

        repeated_cursor = await ctx.db.reviews.aggregate(
            [
                {"$match": {**REVIEW_SEED_FILTER, "comment": {"$type": "string"}}},
                {
                    "$group": {
                        "_id": {"$toLower": {"$trim": {"input": "$comment"}}},
                        "rawVal": {"$first": "$comment"},
                        "bsonType": {"$first": {"$type": "$comment"}},
                        "count": {"$sum": 1},
                        "sampleIds": {"$push": "$_id"},
                    }
                },
                {"$match": {"count": {"$gte": REPEATED_COMMENT_MIN_COUNT}}},
                {"$sort": {"count": -1}},
                {"$limit": eff_limit},
                {
                    "$project": {
                        "_id": 1,
                        "rawVal": 1,
                        "bsonType": 1,
                        "count": 1,
                        "sampleIds": {"$slice": ["$sampleIds", 3]},
                    }
                },
            ]
        )
        repeated_rows = await repeated_cursor.to_list(length=eff_limit)

        merged: dict[tuple[str, str], AnomalousValueGroup] = {}
        for row in structural_rows:
            group_id = row.get("_id") or {}
            _merge_anomalous_group(
                merged,
                raw_val=group_id.get("val"),
                bson_type=str(group_id.get("bsonType") or "missing"),
                count=int(row["count"]),
                sample_ids=row.get("sampleIds", []),
            )
        for row in repeated_rows:
            _merge_anomalous_group(
                merged,
                raw_val=row.get("rawVal"),
                bson_type=str(row.get("bsonType") or "string"),
                count=int(row["count"]),
                sample_ids=row.get("sampleIds", []),
            )

        groups = sorted(
            merged.values(), key=lambda item: item.count, reverse=True
        )[:eff_limit]
        return DiscoverAnomalousValuesOutput(target=target, groups=groups)

    spec = _SCALAR_TARGET_SPECS.get(target)
    if spec is None:
        raise ValueError(f"Target de anomalía no soportado: {target}")

    collection_name, build_filter, field = spec
    filt = build_filter()
    collection = getattr(ctx.db, collection_name)
    pipeline: list[dict[str, Any]] = [
        {"$match": filt},
        {
            "$group": {
                "_id": {"val": f"${field}", "bsonType": {"$type": f"${field}"}},
                "count": {"$sum": 1},
                "sampleIds": {"$push": "$_id"},
            }
        },
        {"$sort": {"count": -1}},
        {"$limit": eff_limit},
        {"$project": {"_id": 1, "count": 1, "sampleIds": {"$slice": ["$sampleIds", 3]}}},
    ]
    cursor = await collection.aggregate(pipeline)
    rows = await cursor.to_list(length=eff_limit)

    groups = []
    for row in rows:
        group_id = row.get("_id") or {}
        groups.append(
            AnomalousValueGroup(
                raw_value=serialize_extended_json(group_id.get("val")),
                bson_type=str(group_id.get("bsonType") or "missing"),
                count=int(row["count"]),
                sample_ids=[str(item_id) for item_id in row.get("sampleIds", [])],
            )
        )
    return DiscoverAnomalousValuesOutput(target=target, groups=groups)


async def search_catalog_movies(
    ctx: MCPContext,
    query: str,
    limit: int = 5,
) -> SearchCatalogMoviesOutput:
    """Busca películas del catálogo por título para desambiguar duplicados o contexto."""
    eff_limit = max(1, min(limit, 20))
    page = await list_movies(
        ctx.db,
        ctx.settings,
        page=1,
        limit=eff_limit,
        q=query,
        sort_by=MovieSort.title_asc,
    )
    items = [
        CatalogMovieSummary(
            id=str(movie.id),
            title=movie.title,
            year=movie.year,
            runtime=movie.runtime,
            genres=movie.genres,
            directors=movie.directors,
            plot=movie.plot,
        )
        for movie in page.items
    ]
    return SearchCatalogMoviesOutput(items=items)
