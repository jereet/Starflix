import json

import pytest
from mcp.types import CallToolResult, TextContent

from app.clients.repository_mcp import McpSession, McpToolError, parse_tool_result


def _result(structured=None, text=None, is_error=False) -> CallToolResult:
    content = [TextContent(type="text", text=text)] if text is not None else []
    return CallToolResult(content=content, structuredContent=structured, isError=is_error)


def test_prioriza_contenido_estructurado():
    assert parse_tool_result("t", _result({"items": [1]}, "{}")) == {"items": [1]}


def test_desenvuelve_resultado_de_fastmcp():
    assert parse_tool_result("t", _result({"result": {"a": 1}})) == {"a": 1}


def test_usa_texto_json_si_no_hay_estructura():
    assert parse_tool_result("t", _result(text=json.dumps({"a": 1}))) == {"a": 1}


def test_error_de_herramienta_se_propaga():
    with pytest.raises(McpToolError, match="lote demasiado grande"):
        parse_tool_result("t", _result(text="lote demasiado grande", is_error=True))


def test_texto_no_json_es_error():
    with pytest.raises(McpToolError):
        parse_tool_result("t", _result(text="hola"))


class _Caller:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return _result({"ok": True})


async def test_sesion_envia_argumentos_de_cada_herramienta():
    caller = _Caller()
    session = McpSession(caller)
    await session.get_unrated_reviews_batch("abc", 25)
    await session.apply_review_inferences("run_1", "gemma-4-26b-a4b-it", [{"review_id": "x"}])
    await session.get_anomalous_movies_batch(None, 25)
    assert caller.calls == [
        ("get_unrated_reviews_batch", {"limit": 25, "after_id": "abc"}),
        (
            "apply_review_inferences",
            {"run_id": "run_1", "model": "gemma-4-26b-a4b-it", "decisions": [{"review_id": "x"}]},
        ),
        ("get_anomalous_movies_batch", {"focus": "field_violations", "limit": 25, "after_id": None}),
    ]
