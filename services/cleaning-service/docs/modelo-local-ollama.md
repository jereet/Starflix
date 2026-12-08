# Modelo local con Ollama

`cleaning-service` usa un LLM local servido por Ollama (D6). Ver [decisiones-de-diseno.md](decisiones-de-diseno.md) para detalles sobre por qué se descartó, por ahora, un proveedor en la nube.

## Puerto `LLMProvider`

`app/llm/base.py` define el puerto. `OllamaProvider` (`app/llm/ollama.py`) es la única implementación:

| Operación | Endpoint de Ollama | Comportamiento |
|---|---|---|
| `prefetch()` | `GET /api/tags`, `POST /api/pull` | Si el modelo no está descargado, inicia la descarga en segundo plano. El coordinador la dispara al comenzar una curación en frío, en paralelo a las fases determinísticas. |
| `ensure_ready(timeout)` | `GET /api/tags` | Consulta cada 5 s hasta que el modelo figure como descargado. Espera hasta `LLM_READY_TIMEOUT_S` (600 s por defecto) para no pasar a `degraded` mientras se descarga en el primer arranque. |
| `generate_json(system, user, schema)` | `POST /api/chat` | Inferencia con `format` = JSON Schema, `temperature: 0` y `keep_alive: 15m`. Una respuesta que no es JSON válido se reintenta hasta `LLM_MAX_RETRIES` veces; si persiste, se lanza `LLMResponseError`. |

Hay dos tipos de error:
- **`LLMUnavailableError`:** Ollama no responde, devuelve `5xx` o el modelo no se descargó dentro del plazo. Hace que la curación pase a `degraded`.
- **`LLMResponseError`:** el modelo respondió, pero no se pudo interpretar. Lo resuelve cada etapa semántica por ítem, sin degradar la curación completa.

## Elección del modelo

- **Por defecto:** `qwen2.5:1.5b`. En una CPU de gama media (referencia: Ryzen 5 5500U, sin GPU), el pipeline completo entra cómodo en el rango de 10 a 20 minutos.
- **`qwen2.5:3b`:** tiene mejor criterio semántico, pero en esa misma CPU queda en el borde superior de ese rango.
- Ambos siguen bien un JSON Schema forzado y clasifican sentimiento en inglés con poco consumo de memoria.

Para cambiar de modelo alcanza con definir `CLEANING_LLM_MODEL` en `.env` (por ejemplo, `qwen2.5:3b`). La próxima curación en frío lo descarga automáticamente.

## Variables de entorno

| Variable del contenedor | Default | Descripción |
|---|---|---|
| `OLLAMA_URL` | `http://ollama:11434` | URL base de Ollama. |
| `LLM_MODEL` | `qwen2.5:1.5b` | Modelo de Ollama a usar y descargar. |
| `LLM_READY_TIMEOUT_S` | `600` | Espera máxima a que el modelo esté listo antes de pasar a `degraded`. |
| `LLM_REQUEST_TIMEOUT_MS` | `180000` | Timeout de cada inferencia. |
| `LLM_BATCH_SIZE` | `10` | Ítems por prompt (micro-lote). |
| `LLM_MAX_RETRIES` | `2` | Reintentos ante respuestas inválidas. |

---

## Referencias

- Ver [integracion-mcp-llm.md](integracion-mcp-llm.md) para detalles sobre los prompts, los micro-lotes y el uso de `Repository MCP`.
