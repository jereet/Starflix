from typing import Any

import strawberry

from app.db import GraphQLContext, get_db, get_settings_from_info
from app.domains.reviews_users import service
from app.domains.reviews_users.mappers import REVIEW_FIELD_MAP
from app.domains.reviews_users.types import (
    MaterializeUsersResult,
    Review,
    ReviewCurationPatchInput,
    ReviewCursorBatch,
    ReviewPage,
    UpsertReviewInput,
    User,
    UserReview,
    UsersResult,
)
from app.pagination import BulkWriteResult, RawDocumentBatch, extract_mongo_projection
from app.scalars import ExtendedJSON


@strawberry.type
class ReviewUserQuery:
    """Queries GraphQL para el dominio de reseñas y usuarios."""

    @strawberry.field
    async def reviews_by_movie(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        movie_id: strawberry.ID,
        page: int = 1,
        limit: int = 5,
    ) -> ReviewPage:
        projection = extract_mongo_projection(info, "items", REVIEW_FIELD_MAP)
        return await service.get_reviews_by_movie(
            db_manager=get_db(info),
            settings=get_settings_from_info(info),
            movie_id=str(movie_id),
            page=page,
            limit=limit,
            projection=projection,
        )

    @strawberry.field
    async def reviews_by_user(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        user_id: strawberry.ID,
        min_rating: int = 1,
        limit: int = 10,
    ) -> list[UserReview]:
        return await service.get_reviews_by_user(
            db_manager=get_db(info),
            settings=get_settings_from_info(info),
            user_id=str(user_id),
            min_rating=min_rating,
            limit=limit,
        )

    @strawberry.field
    async def reviews_cursor(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        after_id: strawberry.ID | None = None,
        limit: int = 2000,
        only_rated: bool = True,
    ) -> ReviewCursorBatch:
        projection = extract_mongo_projection(info, "items", REVIEW_FIELD_MAP)
        return await service.get_reviews_cursor(
            db_manager=get_db(info),
            settings=get_settings_from_info(info),
            after_id=str(after_id) if after_id is not None else None,
            limit=limit,
            only_rated=only_rated,
            projection=projection,
        )

    @strawberry.field
    async def raw_reviews_batch(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        after_id: strawberry.ID | None = None,
        limit: int = 2000,
        filter: ExtendedJSON | None = None,
    ) -> RawDocumentBatch:
        return await service.get_raw_reviews_batch(
            db_manager=get_db(info),
            settings=get_settings_from_info(info),
            after_id=str(after_id) if after_id is not None else None,
            limit=limit,
            filter_doc=filter,
        )

    @strawberry.field
    async def users(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        q: str | None = None,
        limit: int = 50,
    ) -> UsersResult:
        return await service.list_users(
            db_manager=get_db(info),
            settings=get_settings_from_info(info),
            q=q,
            limit=limit,
        )

    @strawberry.field
    async def user(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        id: strawberry.ID,
    ) -> User | None:
        return await service.get_user_by_id(
            db_manager=get_db(info),
            user_id=str(id),
        )

    @strawberry.field
    async def review(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        user_id: strawberry.ID,
        movie_id: strawberry.ID,
    ) -> Review | None:
        return await service.get_review_by_user_and_movie(
            db_manager=get_db(info),
            user_id=str(user_id),
            movie_id=str(movie_id),
        )


@strawberry.type
class ReviewUserMutation:
    """Mutations GraphQL para el dominio de reseñas y usuarios."""

    @strawberry.mutation
    async def materialize_users(
        self,
        info: strawberry.Info[GraphQLContext, Any],
    ) -> MaterializeUsersResult:
        count = await service.materialize_users(get_db(info))
        return MaterializeUsersResult(materialized_count=count)

    @strawberry.mutation
    async def upsert_review(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        input: UpsertReviewInput,
    ) -> Review:
        return await service.upsert_review(
            db_manager=get_db(info),
            input_data=input,
        )

    @strawberry.mutation
    async def bulk_curate_reviews(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        patches: list[ReviewCurationPatchInput] | None = None,
        delete_ids: list[strawberry.ID] | None = None,
    ) -> BulkWriteResult:
        return await service.bulk_curate_reviews(
            db_manager=get_db(info),
            settings=get_settings_from_info(info),
            patches=patches,
            delete_ids=[str(item) for item in delete_ids] if delete_ids is not None else None,
        )
