from typing import NoReturn

from graphql import GraphQLError
from pymongo.errors import PyMongoError


def bad_user_input(message: str) -> GraphQLError:
    return GraphQLError(message, extensions={"code": "BAD_USER_INPUT"})


def not_found(message: str) -> GraphQLError:
    return GraphQLError(message, extensions={"code": "NOT_FOUND"})


def conflict(message: str) -> GraphQLError:
    return GraphQLError(message, extensions={"code": "CONFLICT"})


def database_unavailable(
    message: str = "No hay conexión disponible con MongoDB.",
) -> GraphQLError:
    return GraphQLError(message, extensions={"code": "DATABASE_UNAVAILABLE"})


def raise_mongo_error(exc: Exception) -> NoReturn:
    """Re-lanza GraphQLError intacto y mapea errores de MongoDB a DATABASE_UNAVAILABLE."""
    if isinstance(exc, GraphQLError):
        raise exc
    if isinstance(exc, PyMongoError):
        raise database_unavailable(f"Error al operar con MongoDB: {exc}") from exc
    raise exc
