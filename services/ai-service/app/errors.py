"""Excepciones de dominio y manejadores de errores uniformes para ai-service."""

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ServiceError(Exception):
    """Error controlado serializable al formato uniforme de Starflix."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers


class BadUserInputError(ServiceError):
    def __init__(self, message: str) -> None:
        super().__init__(status.HTTP_400_BAD_REQUEST, "BAD_USER_INPUT", message)


# Sugerencia de espera ante 503 LLM_UNAVAILABLE: deja pasar la ventana de cuota por minuto
# de la API de Gemini (15 RPM para Gemini 3.5 Flash-Lite) antes de que el cliente vuelva a intentar.
LLM_RETRY_AFTER_SECONDS = 10


class LLMUnavailableError(ServiceError):
    def __init__(
        self,
        message: str = "El servicio de traducción no está disponible temporalmente.",
    ) -> None:
        super().__init__(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "LLM_UNAVAILABLE",
            message,
            headers={"Retry-After": str(LLM_RETRY_AFTER_SECONDS)},
        )


class RepositoryUnavailableError(ServiceError):
    def __init__(
        self,
        message: str = "El servicio de persistencia no está disponible temporalmente.",
    ) -> None:
        super().__init__(status.HTTP_503_SERVICE_UNAVAILABLE, "REPOSITORY_UNAVAILABLE", message)


def error_payload(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


def _extract_validation_message(exc: RequestValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "La solicitud contiene parámetros inválidos."

    first: dict[str, Any] = errors[0]
    err_type = str(first.get("type", ""))
    if err_type == "json_invalid":
        return "El cuerpo de la solicitud no contiene JSON válido."

    raw_msg = str(first.get("msg", "")).strip()
    if raw_msg.startswith("Value error, "):
        return raw_msg.removeprefix("Value error, ").strip()

    loc = [str(part) for part in first.get("loc", ()) if part != "body"]
    field_label = ".".join(loc)
    if err_type == "missing" and field_label:
        return f"El campo '{field_label}' es obligatorio."
    if field_label and raw_msg:
        return f"Campo inválido '{field_label}': {raw_msg}"
    return raw_msg or "La solicitud contiene parámetros inválidos."


def register_exception_handlers(app: FastAPI) -> None:
    """Registra handlers globales para garantizar respuestas de error uniformes."""

    @app.exception_handler(ServiceError)
    async def handle_service_error(request: Request, exc: ServiceError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc.code, exc.message),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=error_payload("BAD_USER_INPUT", _extract_validation_message(exc)),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        if exc.status_code == status.HTTP_404_NOT_FOUND:
            code = "ROUTE_NOT_FOUND"
            message = "La ruta solicitada no existe en ai-service."
        elif exc.status_code == status.HTTP_405_METHOD_NOT_ALLOWED:
            code = "METHOD_NOT_ALLOWED"
            message = "El método HTTP no está permitido para esta ruta."
        elif exc.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
            code = "INTERNAL_ERROR"
            message = "Ocurrió un error interno procesando la solicitud."
        else:
            code = "BAD_USER_INPUT"
            message = str(exc.detail) if exc.detail else "Solicitud inválida."
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(code, message),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.exception(
            "Error inesperado en ai-service",
            extra={"request_id": request_id, "path": request.url.path},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_payload(
                "INTERNAL_ERROR",
                "Ocurrió un error interno inesperado en el servicio de IA.",
            ),
        )
