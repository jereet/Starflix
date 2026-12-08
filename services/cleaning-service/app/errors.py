from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

CODE_BAD_USER_INPUT = "BAD_USER_INPUT"
CODE_ROUTE_NOT_FOUND = "ROUTE_NOT_FOUND"
CODE_REPOSITORY_UNAVAILABLE = "REPOSITORY_UNAVAILABLE"
CODE_INTERNAL_ERROR = "INTERNAL_ERROR"


class ApiError(Exception):
    """Excepción de dominio serializada con el sobre de error uniforme de Starflix."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def format_error_body(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


def bad_user_input(message: str) -> ApiError:
    return ApiError(400, CODE_BAD_USER_INPUT, message)


def repository_unavailable(
    message: str = "No se pudo consultar la auditoría en repository.",
) -> ApiError:
    return ApiError(503, CODE_REPOSITORY_UNAVAILABLE, message)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=format_error_body(exc.code, exc.message),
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

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return JSONResponse(
                status_code=404,
                content=format_error_body(CODE_ROUTE_NOT_FOUND, "Ruta inexistente."),
            )
        return JSONResponse(
            status_code=exc.status_code,
            content=format_error_body(CODE_INTERNAL_ERROR, str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content=format_error_body(
                CODE_INTERNAL_ERROR,
                "Ocurrió un error interno inesperado en cleaning-service.",
            ),
        )
