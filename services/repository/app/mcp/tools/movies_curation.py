"""Herramientas MCP para diagnóstico por lotes y curación de películas."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Literal

from bson import ObjectId
import strawberry

from app.domains.movies.service import bulk_curate_movies, quarantine_movies
from app.domains.movies.types import (
    MovieCurationPatchInput,
    MovieImdbPatchInput,
    QuarantineMovieInput,
)
from app.domains.ops.service import insert_audit_logs
from app.domains.ops.types import (
    AuditAnomalyType,
    AuditCollection,
    AuditEntryStatus,
    AuditLlmDetailsInput,
    AuditLogInput,
)
from app.mcp.context import MCPContext, clamp_batch_limit, ensure_batch_limit
from app.mcp.contract_checks import (
    detect_movie_violations,
    is_valid_genres_list,
    is_valid_imdb_rating,
    is_valid_imdb_votes,
    is_valid_movie_runtime,
    is_valid_movie_title,
    is_valid_movie_year,
    movie_any_violation_filter,
    normalize_title_key,
)
from app.mcp.schemas import (
    AnomalousMovieItem,
    AnomalousMoviesBatchOutput,
    ApplyMovieCurationOutput,
    DuplicateMovieCandidate,
    DuplicateMovieGroup,
    MovieFixItem,
    MovieQuarantineItem,
    RejectedDecision,
)
from app.scalars import serialize_extended_json

_FIELD_VIOLATIONS_PROJECTION: dict[str, int] = {
    "_id": 1,
    "title": 1,
    "year": 1,
    "runtime": 1,
    "genres": 1,
    "imdb": 1,
}

_DUPLICATE_GROUPS_PROJECTION: dict[str, int] = {
    "_id": 1,
    "title": 1,
    "year": 1,
    "runtime": 1,
    "directors": 1,
    "imdb.votes": 1,
    "plot": 1,
}


@dataclass(frozen=True)
class _FixFieldRule:
    mongo_field: str
    anomaly_type: AuditAnomalyType
    validator: Callable[[Any], bool]


_FIX_FIELD_RULES: dict[str, _FixFieldRule] = {
    "year": _FixFieldRule(
        mongo_field="year",
        anomaly_type=AuditAnomalyType.invalid_year,
        validator=lambda v: v is None or is_valid_movie_year(v),
    ),
    "runtime": _FixFieldRule(
        mongo_field="runtime",
        anomaly_type=AuditAnomalyType.invalid_runtime,
        validator=lambda v: v is None or is_valid_movie_runtime(v),
    ),
    "genres": _FixFieldRule(
        mongo_field="genres",
        anomaly_type=AuditAnomalyType.invalid_genres,
        validator=is_valid_genres_list,
    ),
    "imdb_rating": _FixFieldRule(
        mongo_field="imdb.rating",
        anomaly_type=AuditAnomalyType.invalid_imdb_rating,
        validator=lambda v: v is None or is_valid_imdb_rating(v),
    ),
    "imdb_votes": _FixFieldRule(
        mongo_field="imdb.votes",
        anomaly_type=AuditAnomalyType.invalid_imdb_rating,
        validator=lambda v: v is None or is_valid_imdb_votes(v),
    ),
    "title": _FixFieldRule(
        mongo_field="title",
        anomaly_type=AuditAnomalyType.title_whitespace,
        validator=is_valid_movie_title,
    ),
}


class _PendingMoviePatch:
    """Acumula múltiples correcciones por película en un único parche."""

    def __init__(self, oid: ObjectId) -> None:
        self.oid = oid
        self.title: Any = strawberry.UNSET
        self.year: Any = strawberry.UNSET
        self.runtime: Any = strawberry.UNSET
        self.genres: Any = strawberry.UNSET
        self.imdb_rating: Any = strawberry.UNSET
        self.imdb_votes: Any = strawberry.UNSET

    def apply(self, field: str, value: Any) -> None:
        if field == "title":
            self.title = value
        elif field == "year":
            self.year = value
        elif field == "runtime":
            self.runtime = value
        elif field == "genres":
            self.genres = value
        elif field == "imdb_rating":
            self.imdb_rating = value
        elif field == "imdb_votes":
            self.imdb_votes = value

    def to_input(self) -> MovieCurationPatchInput:
        imdb_patch: Any = strawberry.UNSET
        if (
            self.imdb_rating is not strawberry.UNSET
            or self.imdb_votes is not strawberry.UNSET
        ):
            imdb_patch = MovieImdbPatchInput(
                rating=self.imdb_rating,
                votes=self.imdb_votes,
            )
        return MovieCurationPatchInput(
            id=strawberry.ID(str(self.oid)),
            title=self.title,
            year=self.year,
            runtime=self.runtime,
            genres=self.genres,
            imdb=imdb_patch,
        )


def _safe_str(value: Any) -> str:
    return "" if value is None else str(value)


def _build_duplicate_candidate(doc: dict[str, Any]) -> DuplicateMovieCandidate:
    raw_directors = doc.get("directors")
    directors = (
        [str(d) for d in raw_directors if d is not None]
        if isinstance(raw_directors, list)
        else []
    )
    imdb = doc.get("imdb")
    imdb_votes = imdb.get("votes") if isinstance(imdb, dict) else None
    plot = doc.get("plot")
    plot_length = len(plot) if isinstance(plot, str) else 0
    return DuplicateMovieCandidate(
        id=str(doc["_id"]),
        title=_safe_str(doc.get("title")),
        year=serialize_extended_json(doc.get("year")),
        runtime=serialize_extended_json(doc.get("runtime")),
        directors=directors,
        imdb_votes=serialize_extended_json(imdb_votes),
        plot_length=plot_length,
    )


def _extract_before_value(doc: dict[str, Any], field: str) -> Any:
    if field == "imdb_rating":
        imdb = doc.get("imdb")
        return imdb.get("rating") if isinstance(imdb, dict) else None
    if field == "imdb_votes":
        imdb = doc.get("imdb")
        return imdb.get("votes") if isinstance(imdb, dict) else None
    return doc.get(field)


def _build_llm_details(
    model: str | None,
    justification: str,
) -> AuditLlmDetailsInput | None:
    if not model:
        return None
    return AuditLlmDetailsInput(model=model, justification=justification)


async def _get_field_violations_batch(
    ctx: MCPContext,
    eff_limit: int,
    after_id: str | None,
) -> AnomalousMoviesBatchOutput:
    violation_filter = movie_any_violation_filter()
    mongo_filter: dict[str, Any] = violation_filter
    if after_id is not None:
        if not isinstance(after_id, str) or not ObjectId.is_valid(after_id):
            raise ValueError(f"after_id inválido: {after_id!r}")
        mongo_filter = {
            "$and": [
                violation_filter,
                {"_id": {"$gt": ObjectId(after_id)}},
            ]
        }

    cursor = (
        ctx.db.movies.find(mongo_filter, projection=_FIELD_VIOLATIONS_PROJECTION)
        .sort([("_id", 1)])
        .limit(eff_limit + 1)
    )
    docs = await cursor.to_list(length=eff_limit + 1)

    has_more = len(docs) > eff_limit
    page_docs = docs[:eff_limit]
    items = [
        AnomalousMovieItem(
            id=str(doc["_id"]),
            title=_safe_str(doc.get("title")),
            violations=detect_movie_violations(doc),
            raw_fields=serialize_extended_json(
                {
                    "year": doc.get("year"),
                    "runtime": doc.get("runtime"),
                    "genres": doc.get("genres"),
                    "imdb": doc.get("imdb"),
                }
            ),
        )
        for doc in page_docs
    ]
    next_cursor = items[-1].id if has_more and items else None
    return AnomalousMoviesBatchOutput(
        focus="field_violations",
        items=items,
        duplicate_groups=[],
        next_cursor=next_cursor,
        has_more=has_more,
    )


async def _get_duplicate_groups_batch(
    ctx: MCPContext,
    eff_limit: int,
    after_id: str | None,
) -> AnomalousMoviesBatchOutput:
    docs = await ctx.db.movies.find(
        {}, projection=_DUPLICATE_GROUPS_PROJECTION
    ).to_list(length=None)

    grouped: dict[tuple[str, Any], list[dict[str, Any]]] = defaultdict(list)
    for doc in docs:
        title_key = normalize_title_key(doc.get("title"))
        if not title_key:
            continue
        year_val = doc.get("year")
        try:
            hash(year_val)
            group_key: tuple[str, Any] = (title_key, year_val)
        except TypeError:
            group_key = (title_key, repr(year_val))
        grouped[group_key].append(doc)

    groups: list[DuplicateMovieGroup] = []
    for (title_key, year_val), group_docs in grouped.items():
        if len(group_docs) < 2:
            continue
        candidates = [_build_duplicate_candidate(doc) for doc in group_docs]
        candidates.sort(key=lambda c: c.id)
        groups.append(
            DuplicateMovieGroup(
                key=f"{title_key}::{year_val}",
                candidates=candidates,
            )
        )

    groups.sort(key=lambda g: g.key)
    if after_id is not None:
        groups = [g for g in groups if g.key > after_id]

    has_more = len(groups) > eff_limit
    page_groups = groups[:eff_limit]
    next_cursor = page_groups[-1].key if has_more and page_groups else None
    return AnomalousMoviesBatchOutput(
        focus="duplicate_groups",
        items=[],
        duplicate_groups=page_groups,
        next_cursor=next_cursor,
        has_more=has_more,
    )


async def get_anomalous_movies_batch(
    ctx: MCPContext,
    focus: Literal["field_violations", "duplicate_groups"] = "field_violations",
    limit: int = 25,
    after_id: str | None = None,
) -> AnomalousMoviesBatchOutput:
    """Devuelve un lote paginado de películas con violaciones o grupos duplicados."""
    eff_limit = clamp_batch_limit(limit, ctx.settings, default=25)
    if focus == "field_violations":
        return await _get_field_violations_batch(ctx, eff_limit, after_id)
    if focus == "duplicate_groups":
        return await _get_duplicate_groups_batch(ctx, eff_limit, after_id)
    raise ValueError(f"focus inválido: {focus!r}")


async def _process_movie_fixes(
    ctx: MCPContext,
    run_id: str,
    model: str | None,
    fixes_list: list[MovieFixItem],
    rejected: list[RejectedDecision],
    audit_entries: list[AuditLogInput],
) -> int:
    if not fixes_list:
        return 0

    valid_oids: list[ObjectId] = []
    seen_oids: set[ObjectId] = set()
    for fix in fixes_list:
        if isinstance(fix.movie_id, str) and ObjectId.is_valid(fix.movie_id):
            oid = ObjectId(fix.movie_id)
            if oid not in seen_oids:
                seen_oids.add(oid)
                valid_oids.append(oid)

    movies_by_id: dict[ObjectId, dict[str, Any]] = {}
    if valid_oids:
        docs = await ctx.db.movies.find(
            {"_id": {"$in": valid_oids}}
        ).to_list(length=len(valid_oids))
        movies_by_id = {doc["_id"]: doc for doc in docs}

    pending_by_oid: dict[ObjectId, _PendingMoviePatch] = {}
    applied_fixes = 0

    for fix in fixes_list:
        if not isinstance(fix.movie_id, str) or not ObjectId.is_valid(fix.movie_id):
            rejected.append(
                RejectedDecision(
                    item_id=str(fix.movie_id),
                    reason="movie_id no es un ObjectId válido.",
                )
            )
            continue

        oid = ObjectId(fix.movie_id)
        doc = movies_by_id.get(oid)
        if doc is None:
            rejected.append(
                RejectedDecision(
                    item_id=str(fix.movie_id),
                    reason="Película no encontrada en movies.",
                )
            )
            continue

        rule = _FIX_FIELD_RULES.get(fix.field)
        if rule is None:
            rejected.append(
                RejectedDecision(
                    item_id=str(fix.movie_id),
                    reason=f"Campo de corrección no soportado: {fix.field!r}.",
                )
            )
            continue

        if not rule.validator(fix.new_value):
            rejected.append(
                RejectedDecision(
                    item_id=str(fix.movie_id),
                    reason=f"Valor inválido para '{fix.field}': {fix.new_value!r}.",
                )
            )
            continue

        pending = pending_by_oid.get(oid)
        if pending is None:
            pending = _PendingMoviePatch(oid)
            pending_by_oid[oid] = pending
        pending.apply(fix.field, fix.new_value)

        before_val = _extract_before_value(doc, fix.field)
        audit_entries.append(
            AuditLogInput(
                run_id=run_id,
                anomaly_type=rule.anomaly_type,
                collection=AuditCollection.movies,
                document_id=str(oid),
                document_label=_safe_str(doc.get("title")),
                field=rule.mongo_field,
                before=serialize_extended_json(before_val),
                after=serialize_extended_json(fix.new_value),
                reason=fix.reason,
                llm=_build_llm_details(model, fix.justification or fix.reason),
                status=AuditEntryStatus.fixed,
            )
        )
        applied_fixes += 1

    if pending_by_oid:
        patches = [pending.to_input() for pending in pending_by_oid.values()]
        await bulk_curate_movies(ctx.db, ctx.settings, patches)

    return applied_fixes


async def _process_movie_quarantines(
    ctx: MCPContext,
    run_id: str,
    model: str | None,
    quarantine_list: list[MovieQuarantineItem],
    rejected: list[RejectedDecision],
    audit_entries: list[AuditLogInput],
) -> int:
    if not quarantine_list:
        return 0

    candidate_oids: list[ObjectId] = []
    seen_candidate_oids: set[ObjectId] = set()
    parsed_pairs: list[
        tuple[MovieQuarantineItem, ObjectId | None, ObjectId | None]
    ] = []

    for item in quarantine_list:
        dup_valid = isinstance(item.duplicate_movie_id, str) and ObjectId.is_valid(
            item.duplicate_movie_id
        )
        can_valid = isinstance(item.canonical_movie_id, str) and ObjectId.is_valid(
            item.canonical_movie_id
        )
        dup_oid = ObjectId(item.duplicate_movie_id) if dup_valid else None
        can_oid = ObjectId(item.canonical_movie_id) if can_valid else None
        parsed_pairs.append((item, dup_oid, can_oid))

        if dup_oid is not None and can_oid is not None and dup_oid != can_oid:
            for oid in (dup_oid, can_oid):
                if oid not in seen_candidate_oids:
                    seen_candidate_oids.add(oid)
                    candidate_oids.append(oid)

    movies_by_id: dict[ObjectId, dict[str, Any]] = {}
    if candidate_oids:
        docs = await ctx.db.movies.find(
            {"_id": {"$in": candidate_oids}}
        ).to_list(length=len(candidate_oids))
        movies_by_id = {doc["_id"]: doc for doc in docs}

    quarantine_inputs: list[QuarantineMovieInput] = []
    seen_dup_oids: set[ObjectId] = set()

    for item, dup_oid, can_oid in parsed_pairs:
        if dup_oid is None or can_oid is None:
            rejected.append(
                RejectedDecision(
                    item_id=str(item.duplicate_movie_id),
                    reason="duplicate_movie_id o canonical_movie_id no es un ObjectId válido.",
                )
            )
            continue

        if dup_oid == can_oid:
            rejected.append(
                RejectedDecision(
                    item_id=str(item.duplicate_movie_id),
                    reason="duplicate_movie_id y canonical_movie_id no pueden ser iguales.",
                )
            )
            continue

        if can_oid not in movies_by_id:
            rejected.append(
                RejectedDecision(
                    item_id=str(item.duplicate_movie_id),
                    reason=f"Película canónica '{item.canonical_movie_id}' no encontrada en movies.",
                )
            )
            continue

        dup_doc = movies_by_id.get(dup_oid)
        if dup_doc is None:
            rejected.append(
                RejectedDecision(
                    item_id=str(item.duplicate_movie_id),
                    reason=f"Película duplicada '{item.duplicate_movie_id}' no encontrada en movies.",
                )
            )
            continue

        if dup_oid in seen_dup_oids:
            rejected.append(
                RejectedDecision(
                    item_id=str(item.duplicate_movie_id),
                    reason="duplicate_movie_id repetido dentro del mismo lote.",
                )
            )
            continue

        seen_dup_oids.add(dup_oid)
        quarantine_inputs.append(
            QuarantineMovieInput(
                id=strawberry.ID(str(dup_oid)),
                reason=item.reason,
                canonical_movie_id=strawberry.ID(str(can_oid)),
                run_id=run_id,
            )
        )
        audit_entries.append(
            AuditLogInput(
                run_id=run_id,
                anomaly_type=AuditAnomalyType.duplicate_movie,
                collection=AuditCollection.movies,
                document_id=str(dup_oid),
                document_label=_safe_str(dup_doc.get("title")),
                field="_id",
                before=serialize_extended_json(dup_doc),
                after={"canonicalMovieId": str(can_oid)},
                reason=item.reason,
                llm=_build_llm_details(model, item.reason),
                status=AuditEntryStatus.quarantined,
            )
        )

    if not quarantine_inputs:
        return 0

    quarantine_res = await quarantine_movies(ctx.db, ctx.settings, quarantine_inputs)
    raw_count = getattr(quarantine_res, "quarantined_count", None)
    if isinstance(raw_count, int) and not isinstance(raw_count, bool):
        return raw_count
    return len(quarantine_inputs)


async def apply_movie_curation_decisions(
    ctx: MCPContext,
    run_id: str,
    model: str | None = None,
    fixes: list[MovieFixItem] | None = None,
    quarantine: list[MovieQuarantineItem] | None = None,
) -> ApplyMovieCurationOutput:
    """Valida y aplica correcciones y cuarentenas de películas con auditoría."""
    fixes_list = fixes or []
    quarantine_list = quarantine or []
    ensure_batch_limit(
        len(fixes_list) + len(quarantine_list),
        ctx.settings,
        "lote de curación de películas",
    )

    rejected: list[RejectedDecision] = []
    audit_entries: list[AuditLogInput] = []

    applied_fixes = await _process_movie_fixes(
        ctx=ctx,
        run_id=run_id,
        model=model,
        fixes_list=fixes_list,
        rejected=rejected,
        audit_entries=audit_entries,
    )
    quarantined_movies = await _process_movie_quarantines(
        ctx=ctx,
        run_id=run_id,
        model=model,
        quarantine_list=quarantine_list,
        rejected=rejected,
        audit_entries=audit_entries,
    )

    if audit_entries:
        await insert_audit_logs(ctx.db, ctx.settings, audit_entries)

    return ApplyMovieCurationOutput(
        applied_fixes=applied_fixes,
        quarantined_movies=quarantined_movies,
        audit_logs_written=len(audit_entries),
        rejected=rejected,
    )
