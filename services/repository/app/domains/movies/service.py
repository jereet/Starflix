from datetime import datetime, timezone
import re
from typing import Any

from bson import ObjectId
from pymongo import ReplaceOne, UpdateOne
import strawberry

from app.config import Settings
from app.db import DatabaseManager
from app.domains.movies.mappers import map_movie, parse_genres_value
from app.domains.movies.types import (
    Movie,
    MovieCurationPatchInput,
    MovieCursorBatch,
    MoviePage,
    MovieSort,
    QuarantineMovieInput,
    QuarantineResult,
)
from app.errors import bad_user_input, raise_mongo_error
from app.pagination import (
    BulkWriteResult,
    RawDocument,
    RawDocumentBatch,
    build_page_meta,
    validate_bulk_size,
    validate_cursor_limit,
    validate_offset,
)
from app.scalars import parse_object_id

_SORT_SPECS: dict[MovieSort, list[tuple[str, int]]] = {
    MovieSort.title_asc: [("title", 1), ("_id", 1)],
    MovieSort.year_desc: [("year", -1), ("_id", 1)],
    MovieSort.id_asc: [("_id", 1)],
}

ALLOWED_UNSET_FIELDS: frozenset[str] = frozenset(
    {
        "title",
        "year",
        "runtime",
        "genres",
        "directors",
        "cast",
        "writers",
        "languages",
        "countries",
        "plot",
        "fullplot",
        "poster",
        "imdb",
        "imdb.rating",
        "imdb.votes",
        "awards",
        "metacritic",
        "rated",
        "released",
        "type",
        "tomatoes",
        "lastupdated",
        "num_mflix_comments",
    }
)


def _build_movies_filter(
    q: str | None,
    genre: str | None,
    genres: list[str] | None,
) -> dict[str, Any]:
    conditions: list[dict[str, Any]] = []
    if q is not None and q.strip():
        conditions.append({"title": {"$regex": re.escape(q.strip()), "$options": "i"}})

    clean_genre = genre.strip() if genre is not None else ""
    clean_genres = [g.strip() for g in (genres or []) if isinstance(g, str) and g.strip()]
    if clean_genre:
        conditions.append({"genres": clean_genre})
    if clean_genres:
        conditions.append({"genres": {"$in": clean_genres}})

    if not conditions:
        return {}
    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


async def list_movies(
    db: DatabaseManager,
    settings: Settings,
    *,
    page: int = 1,
    limit: int = 12,
    q: str | None = None,
    genre: str | None = None,
    genres: list[str] | None = None,
    sort_by: MovieSort = MovieSort.title_asc,
    projection: dict[str, int] | None = None,
) -> MoviePage:
    validate_offset(page, limit, settings.max_page_limit)
    mongo_filter = _build_movies_filter(q, genre, genres)
    sort_spec = _SORT_SPECS[sort_by]
    skip = (page - 1) * limit

    try:
        total = await db.movies.count_documents(mongo_filter)
        docs = (
            await db.movies.find(mongo_filter, projection=projection)
            .sort(sort_spec)
            .skip(skip)
            .limit(limit)
            .to_list(length=limit)
        )
    except Exception as exc:
        raise_mongo_error(exc)

    items = [map_movie(doc) for doc in docs]
    meta = build_page_meta(total, page, limit)
    return MoviePage(items=items, **meta)


async def list_movies_cursor(
    db: DatabaseManager,
    settings: Settings,
    *,
    after_id: strawberry.ID | None = None,
    limit: int = 1000,
    projection: dict[str, int] | None = None,
) -> MovieCursorBatch:
    validate_cursor_limit(limit, settings.max_cursor_limit)
    mongo_filter: dict[str, Any] = {}
    if after_id is not None:
        mongo_filter["_id"] = {"$gt": parse_object_id(str(after_id), "afterId")}

    try:
        docs = (
            await db.movies.find(mongo_filter, projection=projection)
            .sort([("_id", 1)])
            .limit(limit + 1)
            .to_list(length=limit + 1)
        )
    except Exception as exc:
        raise_mongo_error(exc)

    has_more = len(docs) > limit
    page_docs = docs[:limit]
    items = [map_movie(doc) for doc in page_docs]
    next_cursor = strawberry.ID(str(page_docs[-1]["_id"])) if has_more and page_docs else None
    return MovieCursorBatch(items=items, next_cursor=next_cursor, has_more=has_more)


async def get_movie_by_id(
    db: DatabaseManager,
    movie_id: strawberry.ID,
    *,
    projection: dict[str, int] | None = None,
) -> Movie | None:
    oid = parse_object_id(str(movie_id), "id")
    try:
        doc = await db.movies.find_one({"_id": oid}, projection=projection)
    except Exception as exc:
        raise_mongo_error(exc)
    return map_movie(doc) if doc is not None else None


async def get_movies_by_ids(
    db: DatabaseManager,
    settings: Settings,
    ids: list[strawberry.ID],
    *,
    projection: dict[str, int] | None = None,
) -> list[Movie]:
    validate_bulk_size(len(ids), settings.max_bulk_size)
    if not ids:
        return []

    parsed_oids = [parse_object_id(str(raw_id), "ids") for raw_id in ids]
    unique_oids = list(dict.fromkeys(parsed_oids))

    try:
        docs = await db.movies.find(
            {"_id": {"$in": unique_oids}},
            projection=projection,
        ).to_list(length=len(unique_oids))
    except Exception as exc:
        raise_mongo_error(exc)

    by_id = {doc["_id"]: map_movie(doc) for doc in docs}
    return [by_id[oid] for oid in parsed_oids if oid in by_id]


async def list_genres(db: DatabaseManager) -> list[str]:
    try:
        raw_values = await db.movies.distinct("genres")
    except Exception as exc:
        raise_mongo_error(exc)

    unique: set[str] = set()
    for val in raw_values:
        for genre in parse_genres_value(val):
            unique.add(genre)
    return sorted(unique)


async def get_raw_movies_batch(
    db: DatabaseManager,
    settings: Settings,
    *,
    after_id: strawberry.ID | None = None,
    limit: int = 1000,
    filter: Any = None,
) -> RawDocumentBatch:
    validate_cursor_limit(limit, settings.max_cursor_limit)
    conditions: list[dict[str, Any]] = []
    if filter is not None:
        if not isinstance(filter, dict):
            raise bad_user_input("El parámetro 'filter' debe ser un objeto JSON válido.")
        conditions.append(filter)
    if after_id is not None:
        conditions.append({"_id": {"$gt": parse_object_id(str(after_id), "afterId")}})

    mongo_filter: dict[str, Any] = {}
    if len(conditions) == 1:
        mongo_filter = conditions[0]
    elif len(conditions) > 1:
        mongo_filter = {"$and": conditions}

    try:
        docs = (
            await db.movies.find(mongo_filter)
            .sort([("_id", 1)])
            .limit(limit + 1)
            .to_list(length=limit + 1)
        )
    except Exception as exc:
        raise_mongo_error(exc)

    has_more = len(docs) > limit
    page_docs = docs[:limit]
    items = [RawDocument(id=strawberry.ID(str(doc["_id"])), raw=doc) for doc in page_docs]
    next_cursor = strawberry.ID(str(page_docs[-1]["_id"])) if has_more and page_docs else None
    return RawDocumentBatch(items=items, next_cursor=next_cursor, has_more=has_more)


async def get_raw_movie_by_id(
    db: DatabaseManager,
    movie_id: strawberry.ID,
) -> RawDocument | None:
    oid = parse_object_id(str(movie_id), "id")
    try:
        doc = await db.movies.find_one({"_id": oid})
    except Exception as exc:
        raise_mongo_error(exc)
    if doc is None:
        return None
    return RawDocument(id=strawberry.ID(str(doc["_id"])), raw=doc)


def _build_curation_update(patch: MovieCurationPatchInput) -> UpdateOne:
    oid = parse_object_id(str(patch.id), "patches.id")
    set_doc: dict[str, Any] = {}
    unset_doc: dict[str, str] = {}

    if patch.title is not strawberry.UNSET:
        set_doc["title"] = patch.title
    if patch.year is not strawberry.UNSET:
        set_doc["year"] = patch.year
    if patch.runtime is not strawberry.UNSET:
        set_doc["runtime"] = patch.runtime
    if patch.genres is not strawberry.UNSET:
        set_doc["genres"] = patch.genres

    if patch.imdb is not strawberry.UNSET:
        if patch.imdb is None:
            set_doc["imdb"] = None
        else:
            if patch.imdb.rating is not strawberry.UNSET:
                set_doc["imdb.rating"] = patch.imdb.rating
            if patch.imdb.votes is not strawberry.UNSET:
                set_doc["imdb.votes"] = patch.imdb.votes

    if patch.unset_fields is not strawberry.UNSET and patch.unset_fields is not None:
        for field in patch.unset_fields:
            if not isinstance(field, str) or field not in ALLOWED_UNSET_FIELDS:
                raise bad_user_input(f"Campo no permitido en unsetFields: '{field}'.")
            if (
                field in set_doc
                or any(key.startswith(f"{field}.") for key in set_doc)
                or (field.startswith("imdb.") and "imdb" in set_doc)
            ):
                raise bad_user_input(
                    f"El campo '{field}' no puede estar en $set y $unset simultáneamente."
                )
            unset_doc[field] = ""

    if not set_doc and not unset_doc:
        raise bad_user_input(
            f"El parche para '{patch.id}' debe incluir al menos un campo a actualizar o eliminar."
        )

    update_doc: dict[str, Any] = {}
    if set_doc:
        update_doc["$set"] = set_doc
    if unset_doc:
        update_doc["$unset"] = unset_doc
    return UpdateOne({"_id": oid}, update_doc)


async def bulk_curate_movies(
    db: DatabaseManager,
    settings: Settings,
    patches: list[MovieCurationPatchInput],
) -> BulkWriteResult:
    validate_bulk_size(len(patches), settings.max_bulk_size)
    if not patches:
        return BulkWriteResult(
            matched_count=0,
            modified_count=0,
            upserted_count=0,
            deleted_count=0,
        )

    operations = [_build_curation_update(patch) for patch in patches]
    try:
        res = await db.movies.bulk_write(operations, ordered=False)
    except Exception as exc:
        raise_mongo_error(exc)

    return BulkWriteResult(
        matched_count=res.matched_count,
        modified_count=res.modified_count,
        upserted_count=res.upserted_count,
        deleted_count=res.deleted_count,
    )


async def quarantine_movies(
    db: DatabaseManager,
    settings: Settings,
    items: list[QuarantineMovieInput],
) -> QuarantineResult:
    validate_bulk_size(len(items), settings.max_bulk_size)
    if not items:
        return QuarantineResult(quarantined_count=0, deleted_count=0, missing_ids=[])

    ordered_oids: list[ObjectId] = []
    items_by_oid: dict[ObjectId, tuple[QuarantineMovieInput, str | None]] = {}
    for item in items:
        oid = parse_object_id(str(item.id), "items.id")
        canonical_id: str | None = None
        if item.canonical_movie_id is not None:
            canonical_id = str(
                parse_object_id(str(item.canonical_movie_id), "canonicalMovieId")
            )
        if oid not in items_by_oid:
            ordered_oids.append(oid)
        items_by_oid[oid] = (item, canonical_id)

    try:
        movie_docs = await db.movies.find({"_id": {"$in": ordered_oids}}).to_list(
            length=len(ordered_oids)
        )
        movies_by_id = {doc["_id"]: doc for doc in movie_docs}

        not_in_movies = [oid for oid in ordered_oids if oid not in movies_by_id]
        already_quarantined: set[ObjectId] = set()
        if not_in_movies:
            quarantined_docs = await db.movies_quarantine.find(
                {"_id": {"$in": not_in_movies}},
                projection={"_id": 1},
            ).to_list(length=len(not_in_movies))
            already_quarantined = {doc["_id"] for doc in quarantined_docs}

        missing_ids = [
            strawberry.ID(str(oid))
            for oid in ordered_oids
            if oid not in movies_by_id and oid not in already_quarantined
        ]
        found_oids = [oid for oid in ordered_oids if oid in movies_by_id]
        if not found_oids:
            return QuarantineResult(
                quarantined_count=0,
                deleted_count=0,
                missing_ids=missing_ids,
            )

        now = datetime.now(timezone.utc)
        replace_ops: list[ReplaceOne[dict[str, Any]]] = []
        for oid in found_oids:
            item, canonical_id = items_by_oid[oid]
            quarantine_meta = {
                "reason": item.reason,
                "canonicalMovieId": canonical_id,
                "runId": item.run_id,
                "quarantinedAt": now,
            }
            replace_ops.append(
                ReplaceOne(
                    {"_id": oid},
                    {**movies_by_id[oid], "_quarantine": quarantine_meta},
                    upsert=True,
                )
            )

        await db.movies_quarantine.bulk_write(replace_ops, ordered=False)
        del_res = await db.movies.delete_many({"_id": {"$in": found_oids}})
    except Exception as exc:
        raise_mongo_error(exc)

    return QuarantineResult(
        quarantined_count=len(found_oids),
        deleted_count=del_res.deleted_count,
        missing_ids=missing_ids,
    )
