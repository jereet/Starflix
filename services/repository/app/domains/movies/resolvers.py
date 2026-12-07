from typing import Any

import strawberry

from app.db import GraphQLContext, get_db, get_settings_from_info
from app.domains.movies import service
from app.domains.movies.mappers import MOVIE_FIELD_MAP
from app.domains.movies.types import (
    Movie,
    MovieCurationPatchInput,
    MovieCursorBatch,
    MoviePage,
    MovieSort,
    QuarantineMovieInput,
    QuarantineResult,
)
from app.pagination import (
    BulkWriteResult,
    RawDocument,
    RawDocumentBatch,
    extract_mongo_projection,
)
from app.scalars import ExtendedJSON


@strawberry.type
class MovieQuery:
    @strawberry.field
    async def movies(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        page: int = 1,
        limit: int = 12,
        q: str | None = None,
        genre: str | None = None,
        genres: list[str] | None = None,
        sort_by: MovieSort = MovieSort.title_asc,
    ) -> MoviePage:
        projection = extract_mongo_projection(info, "items", MOVIE_FIELD_MAP)
        return await service.list_movies(
            get_db(info),
            get_settings_from_info(info),
            page=page,
            limit=limit,
            q=q,
            genre=genre,
            genres=genres,
            sort_by=sort_by,
            projection=projection,
        )

    @strawberry.field
    async def movies_cursor(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        after_id: strawberry.ID | None = None,
        limit: int = 1000,
    ) -> MovieCursorBatch:
        projection = extract_mongo_projection(info, "items", MOVIE_FIELD_MAP)
        return await service.list_movies_cursor(
            get_db(info),
            get_settings_from_info(info),
            after_id=after_id,
            limit=limit,
            projection=projection,
        )

    @strawberry.field
    async def movie(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        id: strawberry.ID,
    ) -> Movie | None:
        projection = extract_mongo_projection(info, None, MOVIE_FIELD_MAP)
        return await service.get_movie_by_id(
            get_db(info),
            id,
            projection=projection,
        )

    @strawberry.field
    async def movies_by_ids(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        ids: list[strawberry.ID],
    ) -> list[Movie]:
        projection = extract_mongo_projection(info, None, MOVIE_FIELD_MAP)
        return await service.get_movies_by_ids(
            get_db(info),
            get_settings_from_info(info),
            ids,
            projection=projection,
        )

    @strawberry.field
    async def genres(
        self,
        info: strawberry.Info[GraphQLContext, Any],
    ) -> list[str]:
        return await service.list_genres(get_db(info))

    @strawberry.field
    async def raw_movies_batch(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        after_id: strawberry.ID | None = None,
        limit: int = 1000,
        filter: ExtendedJSON | None = None,
    ) -> RawDocumentBatch:
        return await service.get_raw_movies_batch(
            get_db(info),
            get_settings_from_info(info),
            after_id=after_id,
            limit=limit,
            filter=filter,
        )

    @strawberry.field
    async def raw_movie(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        id: strawberry.ID,
    ) -> RawDocument | None:
        return await service.get_raw_movie_by_id(get_db(info), id)


@strawberry.type
class MovieMutation:
    @strawberry.mutation
    async def bulk_curate_movies(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        patches: list[MovieCurationPatchInput],
    ) -> BulkWriteResult:
        return await service.bulk_curate_movies(
            get_db(info),
            get_settings_from_info(info),
            patches,
        )

    @strawberry.mutation
    async def quarantine_movies(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        items: list[QuarantineMovieInput],
    ) -> QuarantineResult:
        return await service.quarantine_movies(
            get_db(info),
            get_settings_from_info(info),
            items,
        )
