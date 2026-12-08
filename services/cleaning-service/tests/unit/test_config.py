import pytest
from pydantic import ValidationError

from app.config import Settings


def test_defaults_apuntan_a_servicios_de_compose():
    settings = Settings()
    assert settings.port == 3004
    assert settings.graphql_url == "http://repository:8000/internal/graphql"
    assert settings.mcp_url == "http://repository:8000/internal/mcp"
    assert settings.llm_model == "gemma-4-26b-a4b-it"
    assert settings.gemini_url == "https://generativelanguage.googleapis.com/v1beta"
    assert settings.gemini_api_key == ""
    assert (settings.llm_batch_size, settings.llm_concurrency) == (25, 2)
    assert settings.degraded_retry_interval_s == 45


def test_normaliza_urls_sin_barra_final(monkeypatch):
    monkeypatch.setenv("REPOSITORY_URL", " http://repo:9000/ ")
    monkeypatch.setenv("GEMINI_URL", "https://example.test/v1beta/")
    settings = Settings()
    assert settings.repository_url == "http://repo:9000"
    assert settings.gemini_url == "https://example.test/v1beta"


def test_rechaza_url_sin_esquema(monkeypatch):
    monkeypatch.setenv("REPOSITORY_URL", "repository:8000")
    with pytest.raises(ValidationError):
        Settings()


def test_rechaza_modelo_vacio(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "   ")
    with pytest.raises(ValidationError):
        Settings()


def test_rechaza_lote_mcp_mayor_al_tope_de_repository(monkeypatch):
    monkeypatch.setenv("MCP_BATCH_SIZE", "101")
    with pytest.raises(ValidationError):
        Settings()
