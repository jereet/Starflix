import pytest
from pydantic import ValidationError

from app.config import Settings


def test_defaults_apuntan_a_servicios_de_compose():
    settings = Settings()
    assert settings.port == 3004
    assert settings.graphql_url == "http://repository:8000/internal/graphql"
    assert settings.mcp_url == "http://repository:8000/internal/mcp"
    assert settings.llm_model == "qwen2.5:1.5b"
    assert settings.llm_ready_timeout_s == 600
    assert settings.degraded_retry_interval_s == 45


def test_normaliza_urls_sin_barra_final(monkeypatch):
    monkeypatch.setenv("REPOSITORY_URL", " http://repo:9000/ ")
    monkeypatch.setenv("OLLAMA_URL", "http://ollama:11434/")
    settings = Settings()
    assert settings.repository_url == "http://repo:9000"
    assert settings.ollama_url == "http://ollama:11434"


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
