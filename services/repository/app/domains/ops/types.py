from enum import Enum

import strawberry

from app.scalars import ExtendedJSON


@strawberry.enum
class AuditAnomalyType(str, Enum):
    duplicate_movie = "duplicate_movie"
    invalid_year = "invalid_year"
    invalid_runtime = "invalid_runtime"
    invalid_genres = "invalid_genres"
    invalid_imdb_rating = "invalid_imdb_rating"
    title_whitespace = "title_whitespace"
    spam_review = "spam_review"
    invalid_date = "invalid_date"
    orphan_review = "orphan_review"
    duplicate_vote = "duplicate_vote"
    llm_rating_inference = "llm_rating_inference"


@strawberry.enum
class CurationStatus(str, Enum):
    pending = "pending"
    running = "running"
    done = "done"
    degraded = "degraded"


@strawberry.enum
class RecommendationsStatus(str, Enum):
    pending = "pending"
    indexing = "indexing"
    ready = "ready"
    degraded = "degraded"


@strawberry.enum
class AuditEntryStatus(str, Enum):
    fixed = "fixed"
    quarantined = "quarantined"
    removed = "removed"
    inferred = "inferred"
    pending = "pending"


@strawberry.enum
class AuditCollection(str, Enum):
    movies = "movies"
    reviews = "reviews"


@strawberry.type
class SystemCurationState:
    status: CurationStatus
    started_at: str | None = None
    finished_at: str | None = None
    metrics: ExtendedJSON | None = None


@strawberry.type
class SystemRecommendationsState:
    status: RecommendationsStatus
    indexed_at: str | None = None
    version: str | None = None


@strawberry.type
class SystemState:
    curation: SystemCurationState
    recommendations: SystemRecommendationsState
    data_version: str | None = None
    updated_at: str | None = None


@strawberry.input
class UpdateCurationStateInput:
    status: CurationStatus
    started_at: str | None = strawberry.UNSET
    finished_at: str | None = strawberry.UNSET
    metrics: ExtendedJSON | None = strawberry.UNSET
    data_version: str | None = strawberry.UNSET


@strawberry.input
class UpdateRecommendationsStateInput:
    status: RecommendationsStatus
    indexed_at: str | None = strawberry.UNSET
    version: str | None = strawberry.UNSET


@strawberry.type
class AuditLlmDetails:
    model: str
    justification: str
    confidence: float | None = None
    source_comment: str | None = None


@strawberry.input
class AuditLlmDetailsInput:
    model: str
    justification: str
    confidence: float | None = None
    source_comment: str | None = None


@strawberry.type
class AuditEntry:
    id: strawberry.ID
    run_id: str
    anomaly_type: AuditAnomalyType
    collection: AuditCollection
    document_id: str
    document_label: str | None
    field: str
    before: ExtendedJSON | None
    after: ExtendedJSON | None
    reason: str
    llm: AuditLlmDetails | None
    status: AuditEntryStatus
    created_at: str


@strawberry.type
class AuditEntryPage:
    items: list[AuditEntry]
    page: int
    limit: int
    total: int
    total_pages: int
    has_next_page: bool
    has_prev_page: bool


@strawberry.type
class AuditAnomalyCount:
    anomaly_type: AuditAnomalyType
    count: int


@strawberry.type
class AuditSummary:
    run_id: str | None
    curation_status: CurationStatus
    total_records: int
    counts: list[AuditAnomalyCount]
    by_type: ExtendedJSON
    updated_at: str | None


@strawberry.input
class AuditLogInput:
    run_id: str
    anomaly_type: AuditAnomalyType
    collection: AuditCollection
    document_id: str
    field: str
    reason: str
    status: AuditEntryStatus
    idempotency_key: str | None = None
    document_label: str | None = None
    before: ExtendedJSON | None = None
    after: ExtendedJSON | None = None
    llm: AuditLlmDetailsInput | None = None
    created_at: str | None = None


@strawberry.type
class TranslationEntry:
    id: strawberry.ID
    source_hash: str
    language: str
    translated: str
    model: str
    created_at: str


@strawberry.input
class TranslationInput:
    id: strawberry.ID
    source_hash: str
    language: str
    translated: str
    model: str


@strawberry.type
class IndexSetupResult:
    created_indexes: list[str]
