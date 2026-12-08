"""Servidor FastMCP de Repository MCP para curación asistida por LLM."""

from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from app.config import Settings
from app.db import DatabaseManager
from app.mcp.context import MCPContext
from app.mcp.schemas import (
    AnomalousMoviesBatchOutput,
    AnomalousValueTarget,
    ApplyMovieCurationOutput,
    ApplyReviewInferencesOutput,
    CurationSnapshotOutput,
    DiscoverAnomalousValuesOutput,
    MovieFixItem,
    MovieQuarantineItem,
    PurgeExactCommentRule,
    ReviewInferenceDecision,
    SearchCatalogMoviesOutput,
    SuspiciousReviewsBatchOutput,
    UnratedReviewsBatchOutput,
)
from app.mcp.tools import diagnostics, movies_curation, reviews_curation


def create_mcp_server(db: DatabaseManager, settings: Settings) -> FastMCP:
    """Crea y configura la instancia FastMCP con las 8 tools de curación."""
    ctx = MCPContext(db=db, settings=settings)

    mcp = FastMCP(
        name="starflix-repository-mcp",
        stateless_http=True,
        json_response=True,
        streamable_http_path="/internal/mcp",
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=list(settings.mcp_allowed_hosts),
        ),
    )

    @mcp.tool(
        description=(
            "Return current curation status and counts of contract violations in movies and reviews "
            "(missing/invalid types, out-of-range values, duplicate groups, orphan reviews, suspicious "
            "comments, and unrated reviews)."
        )
    )
    async def get_curation_snapshot() -> CurationSnapshotOutput:
        return await diagnostics.get_curation_snapshot(ctx)

    @mcp.tool(
        description=(
            "Group distinct anomalous values (with counts and sample IDs) for a target field or "
            "statistically suspicious/repeated seed comments, enabling batch resolution of unknown patterns."
        )
    )
    async def discover_anomalous_values(
        target: AnomalousValueTarget,
        limit: int = 40,
    ) -> DiscoverAnomalousValuesOutput:
        return await diagnostics.discover_anomalous_values(ctx, target=target, limit=limit)

    @mcp.tool(
        description=(
            "Fetch a paginated batch of anomalous movies violating field contracts (focus='field_violations') "
            "or potential duplicate groups by normalized title and year (focus='duplicate_groups')."
        )
    )
    async def get_anomalous_movies_batch(
        focus: Literal["field_violations", "duplicate_groups"] = "field_violations",
        limit: int = 25,
        after_id: str | None = None,
    ) -> AnomalousMoviesBatchOutput:
        return await movies_curation.get_anomalous_movies_batch(
            ctx,
            focus=focus,
            limit=limit,
            after_id=after_id,
        )

    @mcp.tool(
        description=(
            "Fetch a cursor-paginated batch of seed reviews with suspicious/short comments "
            "(focus='suspicious_comments') or non-Date timestamps (focus='invalid_dates')."
        )
    )
    async def get_suspicious_reviews_batch(
        focus: Literal["suspicious_comments", "invalid_dates"] = "suspicious_comments",
        limit: int = 30,
        after_id: str | None = None,
    ) -> SuspiciousReviewsBatchOutput:
        return await reviews_curation.get_suspicious_reviews_batch(
            ctx,
            focus=focus,
            limit=limit,
            after_id=after_id,
        )

    @mcp.tool(
        description=(
            "Fetch a cursor-paginated batch of reviews with null rating, enriched with movie_title "
            "for semantic rating inference (1..5) or removal."
        )
    )
    async def get_unrated_reviews_batch(
        limit: int = 25,
        after_id: str | None = None,
    ) -> UnratedReviewsBatchOutput:
        return await reviews_curation.get_unrated_reviews_batch(
            ctx,
            limit=limit,
            after_id=after_id,
        )

    @mcp.tool(
        description="Search catalog movies by title fragment returning compact summaries for context grounding."
    )
    async def search_catalog_movies(
        query: str,
        limit: int = 5,
    ) -> SearchCatalogMoviesOutput:
        return await diagnostics.search_catalog_movies(ctx, query=query, limit=limit)

    @mcp.tool(
        description=(
            "Apply a batch of review curation decisions (infer integer rating 1..5 on unrated reviews, "
            "remove unrateable/spam reviews, or purge exact repeated seed spam comments). Server validates "
            "ranges, protects existing valid ratings, captures real 'before' values, and writes audit_logs."
        )
    )
    async def apply_review_inferences(
        run_id: str,
        model: str,
        decisions: list[ReviewInferenceDecision],
        purge_exact_comments: list[PurgeExactCommentRule] | None = None,
    ) -> ApplyReviewInferencesOutput:
        return await reviews_curation.apply_review_inferences(
            ctx,
            run_id=run_id,
            model=model,
            decisions=decisions,
            purge_exact_comments=purge_exact_comments,
        )

    @mcp.tool(
        description=(
            "Apply a batch of validated movie field fixes and/or duplicate quarantines. Server validates "
            "domain ranges and canonical movie existence, captures real 'before' values, and writes audit_logs."
        )
    )
    async def apply_movie_curation_decisions(
        run_id: str,
        model: str | None = None,
        fixes: list[MovieFixItem] | None = None,
        quarantine: list[MovieQuarantineItem] | None = None,
    ) -> ApplyMovieCurationOutput:
        return await movies_curation.apply_movie_curation_decisions(
            ctx,
            run_id=run_id,
            model=model,
            fixes=fixes,
            quarantine=quarantine,
        )

    return mcp
