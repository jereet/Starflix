"""Cliente de `Repository MCP` (Streamable HTTP) para las etapas semánticas.

`cleaning-service` orquesta el flujo y llama a las herramientas con lotes acotados.
El LLM nunca recibe acceso directo a MCP: decide sobre lo que el orquestador le
muestra y las escrituras pasan por los guardrails y la auditoría de `repository`.
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Protocol

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult

from app.config import Settings


class McpToolError(Exception):
    """La herramienta MCP devolvió `isError` o una respuesta no interpretable."""


class ToolCaller(Protocol):
    async def call_tool(self, name: str, arguments: dict[str, Any]) -> CallToolResult: ...


def parse_tool_result(name: str, result: CallToolResult) -> dict[str, Any]:
    text = " ".join(
        getattr(block, "text", "") for block in result.content if getattr(block, "text", None)
    )
    if result.isError:
        raise McpToolError(f"La herramienta {name} falló: {text or 'sin detalle'}")
    if isinstance(result.structuredContent, dict):
        content = result.structuredContent
        # FastMCP envuelve en {"result": ...} los retornos que no son objetos.
        if set(content) == {"result"} and isinstance(content["result"], dict):
            return content["result"]
        return content
    try:
        parsed = json.loads(text)
    except ValueError as exc:
        raise McpToolError(f"La herramienta {name} devolvió una respuesta no JSON") from exc
    if not isinstance(parsed, dict):
        raise McpToolError(f"La herramienta {name} devolvió un JSON que no es objeto")
    return parsed


class McpSession:
    """Operaciones tipadas sobre una sesión MCP abierta."""

    def __init__(self, caller: ToolCaller) -> None:
        self._caller = caller

    async def call(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        result = await self._caller.call_tool(name, arguments or {})
        return parse_tool_result(name, result)

    async def get_curation_snapshot(self) -> dict[str, Any]:
        return await self.call("get_curation_snapshot")

    async def get_anomalous_movies_batch(self, after_id: str | None, limit: int) -> dict[str, Any]:
        return await self.call(
            "get_anomalous_movies_batch",
            {"focus": "field_violations", "limit": limit, "after_id": after_id},
        )

    async def apply_movie_curation_decisions(
        self, run_id: str, model: str, fixes: list[dict[str, Any]]
    ) -> dict[str, Any]:
        return await self.call(
            "apply_movie_curation_decisions",
            {"run_id": run_id, "model": model, "fixes": fixes},
        )

    async def get_unrated_reviews_batch(self, after_id: str | None, limit: int) -> dict[str, Any]:
        return await self.call(
            "get_unrated_reviews_batch", {"limit": limit, "after_id": after_id}
        )

    async def apply_review_inferences(
        self, run_id: str, model: str, decisions: list[dict[str, Any]]
    ) -> dict[str, Any]:
        return await self.call(
            "apply_review_inferences",
            {"run_id": run_id, "model": model, "decisions": decisions},
        )


class RepositoryMCPClient:
    def __init__(self, settings: Settings) -> None:
        self._url = settings.mcp_url
        self._timeout = settings.repository_timeout_ms / 1000.0

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[McpSession]:
        async with httpx.AsyncClient(timeout=self._timeout) as http_client:
            async with streamable_http_client(self._url, http_client=http_client) as (
                read_stream,
                write_stream,
                _,
            ):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    yield McpSession(session)
