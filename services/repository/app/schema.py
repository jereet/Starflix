import strawberry
from strawberry.extensions import QueryDepthLimiter

from app.domains.movies import MovieMutation, MovieQuery
from app.domains.ops import OpsMutation, OpsQuery
from app.domains.reviews_users import ReviewUserMutation, ReviewUserQuery


@strawberry.type
class Query(MovieQuery, ReviewUserQuery, OpsQuery):
    """Raíz de consultas GraphQL del microservicio Repository."""


@strawberry.type
class Mutation(MovieMutation, ReviewUserMutation, OpsMutation):
    """Raíz de mutaciones GraphQL del microservicio Repository."""


schema = strawberry.Schema(
    query=Query,
    mutation=Mutation,
    extensions=[lambda: QueryDepthLimiter(max_depth=6)],
)
