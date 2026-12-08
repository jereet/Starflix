"""Pruebas unitarias de configuración, logging y ciclo de vida (T1)."""

import json
import logging

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.logging_config import JsonFormatter
from app.main import create_app


def _clear_ai_env(monkeypatch: pytest.MonkeyPatch) -> None:
    keys = [
        "HOST",
        "PORT",
        "LOG_LEVEL",
        "REPOSITORY_MODE",
        "REPOSITORY_URL",
        "REPOSITORY_TIMEOUT_MS",
        "LLM_PROVIDER",
        "AI_LLM_PROVIDER",
        "GEMINI_URL",
        "GEMINI_API_KEY",
        "AI_LLM_MODEL",
        "LLM_MODEL",
        "AI_LLM_TIMEOUT_MS",
        "AI_LLM_MAX_ATTEMPTS",
        "AI_LLM_BACKOFF_CAP_S",
        "AI_LLM_MAX_BATCH_SIZE",
        "AI_MAX_TEXT_LENGTH",
        "AI_SUPPORTED_LANGUAGES",
    ]
    for key in keys:
        monkeypatch.delenv(key, raising=False)


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ai_env(monkeypatch)
    settings = Settings()

    assert settings.host == "0.0.0.0"
    assert settings.port == 3005
    assert settings.log_level == "info"
    assert settings.repository_mode == "graphql"
    assert settings.repository_url == "http://repository:8000"
    assert settings.graphql_url == "http://repository:8000/internal/graphql"
    assert settings.repository_health_url == "http://repository:8000/health"
    assert settings.repository_timeout_ms == 5000
    assert settings.llm_provider == "gemini"
    assert settings.gemini_url == "https://generativelanguage.googleapis.com/v1beta"
    assert settings.gemini_api_key_value == ""
    assert settings.ai_llm_model == "gemma-4-26b-a4b-it"
    assert settings.ai_llm_timeout_ms == 15000
    assert settings.ai_llm_max_attempts == 3
    assert settings.ai_llm_backoff_cap_s == 4.0
    assert settings.ai_llm_max_batch_size == 20
    assert settings.ai_max_text_length == 4000
    assert settings.supported_languages == ("es", "en", "pt", "fr", "de", "it")


def test_settings_env_overrides_and_aliases(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("PORT", "3015")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("REPOSITORY_MODE", "MOCK")
    monkeypatch.setenv("REPOSITORY_URL", "http://repo.local:8080/")
    monkeypatch.setenv("AI_LLM_PROVIDER", "mock")
    monkeypatch.setenv("AI_LLM_MODEL", "gemini-2.5-flash-lite")
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-key-123")
    monkeypatch.setenv("AI_SUPPORTED_LANGUAGES", " ES, en , pt, es ")

    settings = Settings()

    assert settings.port == 3015
    assert settings.log_level == "debug"
    assert settings.repository_mode == "mock"
    assert settings.repository_url == "http://repo.local:8080"
    assert settings.llm_provider == "mock"
    assert settings.ai_llm_model == "gemini-2.5-flash-lite"
    assert settings.gemini_api_key_value == "test-secret-key-123"
    assert settings.supported_languages == ("es", "en", "pt")
    # SecretStr nunca debe exponer la clave en repr ni str.
    assert "test-secret-key-123" not in repr(settings)
    assert "test-secret-key-123" not in str(settings.gemini_api_key)


def test_settings_accepts_llm_provider_and_model_fallback_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("LLM_MODEL", "gemma-4-31b-it")

    settings = Settings()

    assert settings.llm_provider == "mock"
    assert settings.ai_llm_model == "gemma-4-31b-it"


@pytest.mark.parametrize(
    ("env_key", "env_value"),
    [
        ("PORT", "0"),
        ("PORT", "70000"),
        ("REPOSITORY_URL", "mongodb://mongodb:27017"),
        ("GEMINI_URL", "ftp://invalid.example.com"),
        ("LLM_PROVIDER", "openai"),
        ("REPOSITORY_MODE", "mongo"),
        ("AI_LLM_MODEL", "   "),
        ("AI_LLM_TIMEOUT_MS", "100"),
        ("AI_LLM_MAX_ATTEMPTS", "0"),
        ("AI_LLM_MAX_BATCH_SIZE", "500"),
        ("AI_SUPPORTED_LANGUAGES", "   "),
        ("AI_SUPPORTED_LANGUAGES", "es,spanish_long"),
    ],
)
def test_settings_validation_rejects_invalid_values(
    monkeypatch: pytest.MonkeyPatch,
    env_key: str,
    env_value: str,
) -> None:
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv(env_key, env_value)

    with pytest.raises(ValidationError):
        Settings()


def test_json_formatter_outputs_valid_json() -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="evento de prueba",
        args=(),
        exc_info=None,
    )
    record.request_id = "req-123"

    raw = formatter.format(record)
    parsed = json.loads(raw)

    assert parsed["level"] == "info"
    assert parsed["logger"] == "app.test"
    assert parsed["message"] == "evento de prueba"
    assert parsed["request_id"] == "req-123"
    assert "timestamp" in parsed


async def test_app_lifespan_closes_registered_resources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_ai_env(monkeypatch)
    settings = Settings(repository_mode="mock", llm_provider="mock")
    application = create_app(settings)

    closed = False

    class DummyResource:
        async def close(self) -> None:
            nonlocal closed
            closed = True

    async with application.router.lifespan_context(application):
        assert application.state.settings is settings
        application.state.closeables.append(DummyResource())

    assert closed is True
