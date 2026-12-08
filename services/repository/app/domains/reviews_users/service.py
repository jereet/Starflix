from datetime import datetime, timezone
import re
from typing import Any

from pymongo import DeleteOne, ReplaceOne, ReturnDocument, UpdateOne
from pymongo.errors import PyMongoError
import strawberry

from app.config import Settings
from app.db import DatabaseManager
from app.domains.reviews_users.mappers import map_review, map_user
from app.domains.reviews_users.types import (
    Review,
    ReviewCurationPatchInput,
    ReviewCursorBatch,
    ReviewPage,
    UpsertReviewInput,
    User,
    UserReview,
    UsersResult,
)
from app.errors import bad_user_input, not_found, raise_mongo_error
from app.pagination import (
    BulkWriteResult,
    RawDocument,
    RawDocumentBatch,
    build_page_meta,
    validate_bulk_size,
    validate_cursor_limit,
    validate_offset,
)
from app.scalars import (
    VALID_USER_ID_PATTERN,
    is_valid_user_id,
    parse_iso_datetime,
    parse_object_id,
    require_valid_user_id,
)


def _is_valid_rating(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 5


async def materialize_users(db_manager: DatabaseManager) -> int:
    """Materializa de forma idempotente la colección `users` desde `reviews` válidas."""
    pipeline = [
        {"$match": {"user_id": {"$regex": VALID_USER_ID_PATTERN}}},
        {
            "$group": {
                "_id": "$user_id",
                "user_name": {"$first": "$user_name"},
                "user_email": {"$first": "$user_email"},
            }
        },
    ]
    try:
        cursor = await db_manager.reviews.aggregate(pipeline)
        docs = await cursor.to_list(length=None)
        if not docs:
            return 0

        ops: list[ReplaceOne[dict[str, Any]]] = []
        for doc in docs:
            uid = str(doc["_id"])
            raw_name = doc.get("user_name")
            display_name = raw_name if isinstance(raw_name, str) and raw_name.strip() else uid
            raw_email = doc.get("user_email")
            email = raw_email if isinstance(raw_email, str) else None
            ops.append(
                ReplaceOne(
                    {"_id": uid},
                    {"_id": uid, "displayName": display_name, "email": email},
                    upsert=True,
                )
            )

        await db_manager.users.bulk_write(ops, ordered=False)
        await db_manager.users.create_index([("displayName", 1)])
        return len(ops)
    except PyMongoError as exc:
        raise_mongo_error(exc)


async def ensure_users_materialized(db_manager: DatabaseManager) -> None:
    """Ejecuta `materialize_users` si la colección `users` aún no tiene documentos."""
    try:
        existing = await db_manager.users.find_one({}, {"_id": 1})
        if existing is None:
            await materialize_users(db_manager)
    except PyMongoError as exc:
        raise_mongo_error(exc)


async def get_reviews_by_movie(
    db_manager: DatabaseManager,
    settings: Settings,
    movie_id: str,
    page: int,
    limit: int,
    projection: dict[str, int] | None,
) -> ReviewPage:
    """Obtiene una página de reseñas de una película ordenadas de más reciente a más antigua."""
    validate_offset(page, limit, settings.max_page_limit)
    movie_oid = parse_object_id(movie_id, "movieId")
    query_filter: dict[str, Any] = {"movie_id": movie_oid}
    skip = (page - 1) * limit

    try:
        total = await db_manager.reviews.count_documents(query_filter)
        cursor = (
            db_manager.reviews.find(query_filter, projection)
            .sort([("date", -1), ("_id", -1)])
            .skip(skip)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
    except PyMongoError as exc:
        raise_mongo_error(exc)

    items = [map_review(doc) for doc in docs]
    meta = build_page_meta(total, page, limit)
    return ReviewPage(items=items, **meta)


async def get_reviews_by_user(
    db_manager: DatabaseManager,
    settings: Settings,
    user_id: str,
    min_rating: int,
    limit: int,
) -> list[UserReview]:
    """Reseñas de un usuario con `rating >= min_rating`, de mayor a menor calificación.

    Desempata por fecha y `_id` descendentes. Acepta ratings válidos enteros o string
    numérico (dataset sin curar) y descarta reseñas cuya película ya no existe en
    `movies` (huérfanas o en cuarentena). Incluye el título de la película.
    """
    valid_user_id = require_valid_user_id(user_id, "userId")
    if min_rating < 1 or min_rating > 5:
        raise bad_user_input("El parámetro 'minRating' debe estar entre 1 y 5.")
    if limit < 1 or limit > settings.max_page_limit:
        raise bad_user_input(
            f"El parámetro 'limit' debe estar entre 1 y {settings.max_page_limit}."
        )

    accepted = list(range(min_rating, 6))
    pipeline: list[dict[str, Any]] = [
        {
            "$match": {
                "user_id": valid_user_id,
                "rating": {"$in": accepted + [str(value) for value in accepted]},
            }
        },
        {"$addFields": {"_rating_num": {"$toInt": "$rating"}}},
        {"$sort": {"_rating_num": -1, "date": -1, "_id": -1}},
        {
            "$lookup": {
                "from": "movies",
                "localField": "movie_id",
                "foreignField": "_id",
                "pipeline": [{"$project": {"title": 1}}],
                "as": "_movie",
            }
        },
        {"$match": {"_movie.0": {"$exists": True}}},
        {"$limit": limit},
    ]

    try:
        cursor = await db_manager.reviews.aggregate(pipeline)
        docs = await cursor.to_list(length=limit)
    except PyMongoError as exc:
        raise_mongo_error(exc)

    items: list[UserReview] = []
    for doc in docs:
        review = map_review(doc)
        raw_title = doc["_movie"][0].get("title")
        items.append(
            UserReview(
                **vars(review),
                movie_title=raw_title if isinstance(raw_title, str) else "",
            )
        )
    return items


async def get_reviews_cursor(
    db_manager: DatabaseManager,
    settings: Settings,
    after_id: str | None,
    limit: int,
    only_rated: bool,
    projection: dict[str, int] | None,
) -> ReviewCursorBatch:
    """Recorre reseñas por cursor ascendente de `_id`, opcionalmente solo calificadas válidas."""
    validate_cursor_limit(limit, settings.max_cursor_limit)
    query_filter: dict[str, Any] = {}
    if only_rated:
        query_filter["rating"] = {"$in": [1, 2, 3, 4, 5]}
        query_filter["user_id"] = {"$regex": VALID_USER_ID_PATTERN}
    if after_id is not None:
        query_filter["_id"] = {"$gt": parse_object_id(after_id, "afterId")}

    try:
        cursor = (
            db_manager.reviews.find(query_filter, projection)
            .sort([("_id", 1)])
            .limit(limit + 1)
        )
        docs = await cursor.to_list(length=limit + 1)
    except PyMongoError as exc:
        raise_mongo_error(exc)

    has_more = len(docs) > limit
    page_docs = docs[:limit]
    next_cursor = strawberry.ID(str(page_docs[-1]["_id"])) if has_more and page_docs else None
    return ReviewCursorBatch(
        items=[map_review(doc) for doc in page_docs],
        next_cursor=next_cursor,
        has_more=has_more,
    )


async def get_raw_reviews_batch(
    db_manager: DatabaseManager,
    settings: Settings,
    after_id: str | None,
    limit: int,
    filter_doc: Any,
) -> RawDocumentBatch:
    """Devuelve lotes crudos de `reviews` preservando tipos BSON en ExtendedJSON."""
    validate_cursor_limit(limit, settings.max_cursor_limit)
    query_filter: dict[str, Any] = {}
    if filter_doc is not None:
        if not isinstance(filter_doc, dict):
            raise bad_user_input("El parámetro 'filter' debe ser un objeto JSON válido.")
        query_filter = dict(filter_doc)

    if after_id is not None:
        after_oid = parse_object_id(after_id, "afterId")
        if "_id" in query_filter:
            query_filter = {"$and": [query_filter, {"_id": {"$gt": after_oid}}]}
        else:
            query_filter["_id"] = {"$gt": after_oid}

    try:
        cursor = (
            db_manager.reviews.find(query_filter)
            .sort([("_id", 1)])
            .limit(limit + 1)
        )
        docs = await cursor.to_list(length=limit + 1)
    except PyMongoError as exc:
        raise_mongo_error(exc)

    has_more = len(docs) > limit
    page_docs = docs[:limit]
    items = [RawDocument(id=strawberry.ID(str(doc["_id"])), raw=doc) for doc in page_docs]
    next_cursor = strawberry.ID(str(page_docs[-1]["_id"])) if has_more and page_docs else None
    return RawDocumentBatch(items=items, next_cursor=next_cursor, has_more=has_more)


async def list_users(
    db_manager: DatabaseManager,
    settings: Settings,
    q: str | None,
    limit: int,
) -> UsersResult:
    """Lista usuarios materializados filtrando por `_id` o `displayName`."""
    if limit < 1 or limit > settings.max_page_limit:
        raise bad_user_input(
            f"El parámetro 'limit' debe estar entre 1 y {settings.max_page_limit}."
        )

    await ensure_users_materialized(db_manager)

    query_filter: dict[str, Any] = {}
    if q is not None and q.strip():
        escaped = re.escape(q.strip())
        regex = {"$regex": escaped, "$options": "i"}
        query_filter = {"$or": [{"_id": regex}, {"displayName": regex}]}

    try:
        total = await db_manager.users.count_documents(query_filter)
        cursor = db_manager.users.find(query_filter).sort([("_id", 1)]).limit(limit)
        docs = await cursor.to_list(length=limit)
    except PyMongoError as exc:
        raise_mongo_error(exc)

    return UsersResult(items=[map_user(doc) for doc in docs], total=total)


async def get_user_by_id(
    db_manager: DatabaseManager,
    user_id: str,
) -> User | None:
    """Busca un usuario válido `usr_0001..usr_2000`; retorna `None` fuera de rango."""
    if not is_valid_user_id(user_id):
        return None

    await ensure_users_materialized(db_manager)

    try:
        doc = await db_manager.users.find_one({"_id": user_id})
    except PyMongoError as exc:
        raise_mongo_error(exc)

    if doc is None:
        return None
    return map_user(doc)


async def get_review_by_user_and_movie(
    db_manager: DatabaseManager,
    user_id: str,
    movie_id: str,
) -> Review | None:
    """Obtiene la reseña de un usuario sobre una película; `None` si no existe.

    Si el catálogo aún no fue curado y hay votos duplicados para el par
    `(user_id, movie_id)`, devuelve el más reciente (por `date` y luego `_id`).
    """
    valid_user_id = require_valid_user_id(user_id, "userId")
    movie_oid = parse_object_id(movie_id, "movieId")

    try:
        doc = await db_manager.reviews.find_one(
            {"user_id": valid_user_id, "movie_id": movie_oid},
            sort=[("date", -1), ("_id", -1)],
        )
    except PyMongoError as exc:
        raise_mongo_error(exc)

    if doc is None:
        return None
    return map_review(doc)


async def upsert_review(
    db_manager: DatabaseManager,
    input_data: UpsertReviewInput,
) -> Review:
    """Inserta o actualiza idempotentemente una reseña de usuario por `(user_id, movie_id)`."""
    if not _is_valid_rating(input_data.rating):
        raise bad_user_input("El campo 'rating' debe ser un entero entre 1 y 5.")

    user_id = require_valid_user_id(input_data.user_id, "userId")
    movie_oid = parse_object_id(str(input_data.movie_id), "movieId")

    try:
        movie_doc = await db_manager.movies.find_one({"_id": movie_oid}, {"_id": 1})
        if movie_doc is None:
            raise not_found(f"No existe una película con id '{input_data.movie_id}'.")

        resolved_name = (
            input_data.user_name.strip()
            if isinstance(input_data.user_name, str) and input_data.user_name.strip()
            else None
        )
        resolved_email = (
            input_data.user_email.strip()
            if isinstance(input_data.user_email, str) and input_data.user_email.strip()
            else None
        )

        if resolved_name is None or resolved_email is None:
            await ensure_users_materialized(db_manager)
            user_doc = await db_manager.users.find_one(
                {"_id": user_id},
                {"displayName": 1, "email": 1},
            )
            if resolved_name is None:
                if (
                    user_doc
                    and isinstance(user_doc.get("displayName"), str)
                    and user_doc["displayName"]
                ):
                    resolved_name = user_doc["displayName"]
                else:
                    resolved_name = user_id
            if (
                resolved_email is None
                and user_doc
                and isinstance(user_doc.get("email"), str)
            ):
                resolved_email = user_doc["email"]

        doc = await db_manager.reviews.find_one_and_update(
            {"user_id": user_id, "movie_id": movie_oid},
            {
                "$set": {
                    "movie_id": movie_oid,
                    "user_id": user_id,
                    "user_name": resolved_name,
                    "user_email": resolved_email,
                    "rating": input_data.rating,
                    "comment": input_data.comment,
                    "date": datetime.now(timezone.utc),
                    "source": "user",
                }
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
    except PyMongoError as exc:
        raise_mongo_error(exc)

    assert doc is not None
    return map_review(doc)


async def _validate_patch_movie_ids(
    db_manager: DatabaseManager,
    patches: list[ReviewCurationPatchInput],
) -> dict[str, Any]:
    """Valida los `movieId` de reasignación: deben existir en `movies` (nunca en cuarentena)."""
    requested: dict[str, Any] = {}
    for patch in patches:
        if patch.movie_id is strawberry.UNSET:
            continue
        if patch.movie_id is None:
            raise bad_user_input(
                f"El parche para '{patch.id}' no puede dejar la reseña sin 'movieId'."
            )
        requested[str(patch.movie_id)] = parse_object_id(str(patch.movie_id), "movieId")
    if not requested:
        return requested
    try:
        existing = await db_manager.movies.find(
            {"_id": {"$in": list(requested.values())}}, {"_id": 1}
        ).to_list(length=len(requested))
    except PyMongoError as exc:
        raise_mongo_error(exc)
    existing_ids = {doc["_id"] for doc in existing}
    missing = [raw for raw, oid in requested.items() if oid not in existing_ids]
    if missing:
        raise not_found(
            "No existe una película con id '" + "', '".join(sorted(missing)) + "'."
        )
    return requested


async def bulk_curate_reviews(
    db_manager: DatabaseManager,
    settings: Settings,
    patches: list[ReviewCurationPatchInput] | None,
    delete_ids: list[str] | None,
) -> BulkWriteResult:
    """Aplica actualizaciones parciales y eliminaciones en lote sobre `reviews`."""
    patch_list = patches or []
    delete_list = delete_ids or []
    total_ops = len(patch_list) + len(delete_list)
    validate_bulk_size(total_ops, settings.max_bulk_size)

    if total_ops == 0:
        return BulkWriteResult(
            matched_count=0,
            modified_count=0,
            upserted_count=0,
            deleted_count=0,
        )

    target_movie_oids = await _validate_patch_movie_ids(db_manager, patch_list)

    ops: list[UpdateOne | DeleteOne] = []
    for patch in patch_list:
        oid = parse_object_id(str(patch.id), "id")
        updates: dict[str, Any] = {}

        if patch.movie_id is not strawberry.UNSET:
            updates["movie_id"] = target_movie_oids[str(patch.movie_id)]

        if patch.rating is not strawberry.UNSET:
            if patch.rating is None:
                updates["rating"] = None
            elif _is_valid_rating(patch.rating):
                updates["rating"] = patch.rating
            else:
                raise bad_user_input(
                    "El campo 'rating' debe ser null o un entero entre 1 y 5."
                )

        if patch.comment is not strawberry.UNSET:
            updates["comment"] = patch.comment

        if patch.date_iso is not strawberry.UNSET:
            updates["date"] = (
                None
                if patch.date_iso is None
                else parse_iso_datetime(patch.date_iso, "dateIso")
            )

        if patch.user_name is not strawberry.UNSET:
            updates["user_name"] = patch.user_name

        if patch.user_email is not strawberry.UNSET:
            updates["user_email"] = patch.user_email

        if not updates:
            raise bad_user_input(
                f"El parche para '{patch.id}' debe incluir al menos un campo a actualizar."
            )

        ops.append(UpdateOne({"_id": oid}, {"$set": updates}))

    for del_id in delete_list:
        oid = parse_object_id(str(del_id), "deleteIds")
        ops.append(DeleteOne({"_id": oid}))

    try:
        result = await db_manager.reviews.bulk_write(ops, ordered=False)
    except PyMongoError as exc:
        raise_mongo_error(exc)

    return BulkWriteResult(
        matched_count=result.matched_count,
        modified_count=result.modified_count,
        upserted_count=result.upserted_count,
        deleted_count=result.deleted_count,
    )
