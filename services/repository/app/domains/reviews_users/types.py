import strawberry


@strawberry.type
class Review:
    """Representación tipada de una reseña de película."""

    id: strawberry.ID
    movie_id: strawberry.ID
    user_id: str
    user_name: str | None
    user_email: str | None
    rating: int | None
    comment: str
    date: str | None
    source: str | None


@strawberry.type
class UserReview(Review):
    """Reseña de un usuario con el título de la película reseñada."""

    movie_title: str


@strawberry.type
class ReviewPage:
    """Página de reseñas con metadatos de paginación por offset."""

    items: list[Review]
    page: int
    limit: int
    total: int
    total_pages: int
    has_next_page: bool
    has_prev_page: bool


@strawberry.type
class ReviewCursorBatch:
    """Lote de reseñas paginado por cursor ascendente de _id."""

    items: list[Review]
    next_cursor: strawberry.ID | None
    has_more: bool


@strawberry.type
class User:
    """Identidad de usuario materializada desde reseñas válidas."""

    id: strawberry.ID
    display_name: str
    email: str | None


@strawberry.type
class UsersResult:
    """Resultado paginado/limitado de búsqueda de usuarios."""

    items: list[User]
    total: int


@strawberry.type
class MaterializeUsersResult:
    """Cantidad de identidades de usuario materializadas."""

    materialized_count: int


@strawberry.input
class UpsertReviewInput:
    """Entrada para crear o actualizar una reseña por (user_id, movie_id)."""

    movie_id: strawberry.ID
    user_id: str
    rating: int
    comment: str = ""
    user_name: str | None = None
    user_email: str | None = None


@strawberry.input
class ReviewCurationPatchInput:
    """Parche parcial de curación sobre una reseña existente."""

    id: strawberry.ID
    movie_id: strawberry.ID | None = strawberry.UNSET
    rating: int | None = strawberry.UNSET
    comment: str | None = strawberry.UNSET
    date_iso: str | None = strawberry.UNSET
    user_name: str | None = strawberry.UNSET
    user_email: str | None = strawberry.UNSET
