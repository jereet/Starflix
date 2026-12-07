import math
from typing import Any

import strawberry
from strawberry.types.nodes import InlineFragment, SelectedField

from app.errors import bad_user_input
from app.scalars import ExtendedJSON


@strawberry.type
class RawDocument:
    id: strawberry.ID
    raw: ExtendedJSON


@strawberry.type
class RawDocumentBatch:
    items: list[RawDocument]
    next_cursor: strawberry.ID | None
    has_more: bool


@strawberry.type
class RawDocumentPage:
    items: list[RawDocument]
    page: int
    limit: int
    total: int
    total_pages: int
    has_next_page: bool
    has_prev_page: bool


@strawberry.type
class BulkWriteResult:
    matched_count: int
    modified_count: int
    upserted_count: int
    deleted_count: int


def validate_offset(page: int, limit: int, max_limit: int) -> tuple[int, int]:
    if page < 1:
        raise bad_user_input("El parámetro 'page' debe ser mayor o igual a 1.")
    if limit < 1 or limit > max_limit:
        raise bad_user_input(f"El parámetro 'limit' debe estar entre 1 y {max_limit}.")
    return page, limit


def validate_cursor_limit(limit: int, max_limit: int) -> int:
    if limit < 1 or limit > max_limit:
        raise bad_user_input(f"El parámetro 'limit' debe estar entre 1 y {max_limit}.")
    return limit


def validate_bulk_size(count: int, max_bulk_size: int) -> None:
    if count > max_bulk_size:
        raise bad_user_input(
            f"El lote excede el máximo permitido de {max_bulk_size} elementos."
        )


def build_page_meta(total: int, page: int, limit: int) -> dict[str, Any]:
    total_pages = math.ceil(total / limit) if total > 0 else 0
    return {
        "page": page,
        "limit": limit,
        "total": total,
        "total_pages": total_pages,
        "has_next_page": page < total_pages,
        "has_prev_page": page > 1 and total > 0,
    }


def extract_mongo_projection(
    info: strawberry.Info[Any, Any],
    item_field: str | None,
    field_map: dict[str, list[str]],
) -> dict[str, int] | None:
    """Traduce el selection set GraphQL a proyección MongoDB, o None ante fragmentos complejos."""
    selected = getattr(info, "selected_fields", None)
    if not selected:
        return None

    root_selections = selected[0].selections
    target_selections = root_selections

    if item_field is not None:
        matched: SelectedField | None = None
        for sel in root_selections:
            if isinstance(sel, SelectedField) and sel.name == item_field:
                matched = sel
                break
            if isinstance(sel, InlineFragment):
                return None
        if matched is None:
            return {"_id": 1}
        target_selections = matched.selections

    projection: dict[str, int] = {"_id": 1}
    for sel in target_selections:
        if not isinstance(sel, SelectedField):
            return None
        if sel.name.startswith("__"):
            continue
        mongo_fields = field_map.get(sel.name)
        if mongo_fields is None:
            return None
        for mf in mongo_fields:
            projection[mf] = 1

    return projection
