import re

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

CODE_BAD_USER_INPUT = "BAD_USER_INPUT"
CODE_ROUTE_NOT_FOUND = "ROUTE_NOT_FOUND"
CODE_MOVIE_NOT_FOUND = "MOVIE_NOT_FOUND"
CODE_RECOMMENDATIONS_INDEXING = "RECOMMENDATIONS_INDEXING"
CODE_REPOSITORY_UNAVAILABLE = "REPOSITORY_UNAVAILABLE"
CODE_INTERNAL_ERROR = "INTERNAL_ERROR"

RECOMMENDATIONS_RETRY_AFTER_SECONDS = 10

_USER_ID_RE = re.compile(r"^usr_(\d{4})$")
_OBJECT_ID_RE = re.compile(r"^[0-9a-fA-F]{24}$")


class ApiError(Exception):
    """Excepción de dominio serializada con el sobre de error uniforme de Starflix."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = dict(headers) if headers else {}


def format_error_body(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


def bad_user_input(message: str) -> ApiError:
    return ApiError(400, CODE_BAD_USER_INPUT, message)


def movie_not_found(movie_id: str) -> ApiError:
    return ApiError(
        404, CODE_MOVIE_NOT_FOUND, f"No existe la película '{movie_id}' en el catálogo."
    )


def recommendations_locked(
    message: str = "El motor de recomendaciones aún se está inicializando.",
) -> ApiError:
    return ApiError(
        423,
        CODE_RECOMMENDATIONS_INDEXING,
        message,
        headers={"Retry-After": str(RECOMMENDATIONS_RETRY_AFTER_SECONDS)},
    )


def validate_optional_user_id(raw_user_id: str | None) -> str | None:
    """Valida que userId sea None o pertenezca estrictamente al rango usr_0001..usr_2000."""
    if raw_user_id is None:
        return None
    cleaned = raw_user_id.strip()
    if not cleaned:
        raise bad_user_input("El parámetro 'userId' no puede ser vacío.")
    match = _USER_ID_RE.match(cleaned)
    if not match:
        raise bad_user_input("El parámetro 'userId' debe tener formato usr_0001 a usr_2000.")
    num = int(match.group(1))
    if num < 1 or num > 2000:
        raise bad_user_input("El parámetro 'userId' debe estar entre usr_0001 y usr_2000.")
    return cleaned


def validate_object_id(raw_id: str, field_name: str = "id") -> str:
    """Valida que el identificador sea un ObjectId hexadecimal de 24 caracteres."""
    cleaned = raw_id.strip()
    if not _OBJECT_ID_RE.match(cleaned):
        raise bad_user_input(
            f"El parámetro '{field_name}' debe ser un ObjectId hexadecimal de 24 caracteres."
        )
    return cleaned.lower()


def validate_limit(raw_limit: int | None, default_limit: int, max_limit: int) -> int:
    if raw_limit is None:
        return default_limit
    if raw_limit < 1 or raw_limit > max_limit:
        raise bad_user_input(f"El parámetro 'limit' debe estar entre 1 y {max_limit}.")
    return raw_limit


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=format_error_body(exc.code, exc.message),
            headers=exc.headers or None,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details: list[str] = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "query")
            msg = str(err.get("msg", "valor inválido"))
            details.append(f"{loc}: {msg}" if loc else msg)
        summary = "; ".join(details) if details else "Parámetros de entrada inválidos."
        return JSONResponse(
            status_code=400,
            content=format_error_body(CODE_BAD_USER_INPUT, summary),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content=format_error_body(
                CODE_INTERNAL_ERROR,
                "Ocurrió un error interno inesperado en recommendation-service.",
            ),
        )
