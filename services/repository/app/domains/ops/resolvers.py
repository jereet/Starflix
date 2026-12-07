from typing import Any

import strawberry

from app.db import GraphQLContext, get_db, get_settings_from_info
from app.domains.ops import service
from app.domains.ops.types import (
    AuditAnomalyType,
    AuditEntryPage,
    AuditLogInput,
    AuditSummary,
    IndexSetupResult,
    SystemState,
    TranslationEntry,
    TranslationInput,
    UpdateCurationStateInput,
    UpdateRecommendationsStateInput,
)
from app.pagination import BulkWriteResult, RawDocumentPage


@strawberry.type
class OpsQuery:
    @strawberry.field
    async def system_state(
        self,
        info: strawberry.Info[GraphQLContext, Any],
    ) -> SystemState:
        return await service.get_system_state(get_db(info))

    @strawberry.field
    async def audit_summary(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        run_id: str | None = None,
    ) -> AuditSummary:
        return await service.get_audit_summary(get_db(info), run_id=run_id)

    @strawberry.field
    async def audit_entries(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        anomaly_type: AuditAnomalyType | None = None,
        run_id: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> AuditEntryPage:
        return await service.list_audit_entries(
            get_db(info),
            get_settings_from_info(info),
            anomaly_type=anomaly_type,
            run_id=run_id,
            page=page,
            limit=limit,
        )

    @strawberry.field
    async def quarantined_movies(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        page: int = 1,
        limit: int = 20,
    ) -> RawDocumentPage:
        return await service.list_quarantined_movies(
            get_db(info),
            get_settings_from_info(info),
            page=page,
            limit=limit,
        )

    @strawberry.field
    async def translations(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        ids: list[strawberry.ID],
    ) -> list[TranslationEntry]:
        return await service.get_translations(
            get_db(info),
            get_settings_from_info(info),
            ids=ids,
        )


@strawberry.type
class OpsMutation:
    @strawberry.mutation
    async def update_curation_state(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        input: UpdateCurationStateInput,
    ) -> SystemState:
        return await service.update_curation_state(get_db(info), data=input)

    @strawberry.mutation
    async def update_recommendations_state(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        input: UpdateRecommendationsStateInput,
    ) -> SystemState:
        return await service.update_recommendations_state(get_db(info), data=input)

    @strawberry.mutation
    async def insert_audit_logs(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        entries: list[AuditLogInput],
    ) -> BulkWriteResult:
        return await service.insert_audit_logs(
            get_db(info),
            get_settings_from_info(info),
            entries=entries,
        )

    @strawberry.mutation
    async def save_translations(
        self,
        info: strawberry.Info[GraphQLContext, Any],
        entries: list[TranslationInput],
    ) -> BulkWriteResult:
        return await service.save_translations(
            get_db(info),
            get_settings_from_info(info),
            entries=entries,
        )

    @strawberry.mutation
    async def ensure_post_curation_indexes(
        self,
        info: strawberry.Info[GraphQLContext, Any],
    ) -> IndexSetupResult:
        return await service.ensure_post_curation_indexes(get_db(info))
