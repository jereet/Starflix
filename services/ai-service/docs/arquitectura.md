# Arquitectura Interna — `ai-service`

Microservicio encargado de las capacidades de IA orientadas al usuario en Starflix: la **traducción dinámica multilingüe** de sinopsis y reseñas con caché persistida en `repository` y Gemini 3.5 Flash-Lite vía la API de Gemini.

**Fuera de alcance de la entrega:** el asistente conversacional (chat). El servicio no expone `POST /internal/ai/chat` y `api-gateway` no publica `POST /api/ai/chat`.

---

## 1. Stack y límites arquitectónicos

- **Lenguaje y runtime:** Python 3.12+ con FastAPI y Uvicorn (`uvicorn[standard]`).
- **Validación y configuración:** Pydantic v2 y `pydantic-settings`.
- **Cliente HTTP asincrónico:** `httpx.AsyncClient` con pools reutilizables y cierre limpio en el `lifespan` de FastAPI.
- **Calidad y pruebas:** `pytest`, `pytest-asyncio` y `ruff`.
- **Red y aislamiento:** vive exclusivamente en `backend_net` (puerto interno `3005`, sin publicación al host, sin acceso a `data_net` ni a `mongodb`, y sin conexión a RabbitMQ).
- **Independencia del ciclo de curación:** no consulta `system_state` ni bloquea solicitudes con `423`; sirve traducciones en cualquier estado del catálogo.
- **Sin modos simulados en runtime:** `create_app()` construye siempre `GraphqlTranslationCacheClient` (repository real) y `GeminiTranslationProvider` (LLM real). Los dobles en memoria (`MockTranslationCacheClient`, `MockTranslationProvider`) viven en `tests/doubles.py` y se inyectan por parámetro en `create_app()` solo desde los tests.

---

## 2. Estructura de módulos (`app/`)

```text
services/ai-service/
├── app/
│   ├── config.py                  # Settings validados por entorno (SecretStr para API keys)
│   ├── errors.py                  # Excepciones de dominio y handlers JSON uniformes
│   ├── logging_config.py          # Logging estructurado en JSON
│   ├── main.py                    # Factory create_app(), middleware X-Request-Id y lifespan
│   ├── api/
│   │   ├── health.py              # GET /health (repository + estado de configuración LLM)
│   │   └── translate.py           # POST /internal/ai/translate
│   ├── schemas/
│   │   └── translate.py           # TranslateRequest y respuestas single/batch en camelCase
│   ├── clients/
│   │   └── repository_cache.py    # Puerto TranslationCacheClient y cliente GraphQL
│   ├── llm/
│   │   ├── base.py                # Puerto TranslationProvider y TranslationOptions
│   │   ├── prompts.py             # Prompts estructurados y parseo estricto 1:1
│   │   └── gemini.py              # Adaptador API nativa de Gemini
│   └── services/
│       └── translation_service.py # Orquestación: hashing, caché parcial y degradación
├── docs/
│   ├── arquitectura.md
│   └── contrato-http.md
├── tests/                         # Suites pytest y doubles.py (dobles en memoria)
├── Dockerfile
├── .dockerignore
├── pyproject.toml
└── README.md
```

---

## 3. Flujo de traducción y caché persistida

Toda lectura y escritura en la colección `translations` de MongoDB se realiza únicamente a través de `repository` (`POST http://repository:8000/internal/graphql`, operaciones `translations(ids)` y `saveTranslations(entries)`).

1. **Validación de borde y dominio:** normalización de idioma (`es-AR` → `es`), verificación contra `AI_SUPPORTED_LANGUAGES`, límite de longitud por texto (`AI_MAX_TEXT_LENGTH`) y tamaño máximo de lote (`AI_LLM_MAX_BATCH_SIZE`).
2. **Cortocircuito por mismo idioma:** si `sourceLanguage == targetLanguage`, devuelve los textos sin cambios sin consultar caché ni invocar al LLM.
3. **Claves determinísticas:**
   - `sourceHash`: SHA-256 del texto fuente normalizado.
   - `_id`: SHA-256 de `v1 | sourceHash | targetLanguage | model | contentType | preserveTitle | movieTitle`.
4. **Deduplicación intra-lote y consulta en lote:** un lote con textos repetidos se deduplica antes de consultar `repository` y se reconstruye respetando el orden 1:1 original.
5. **Reutilización sin invocar al LLM:** si todos los textos están en caché, `ai-service` responde inmediatamente con `cached: true` y cero llamadas al proveedor LLM. En hits parciales de un lote, envía al LLM únicamente los *misses* y persiste solo los resultados nuevos.
6. **Degradación controlada:**
   - Si `repository` falla en lectura o escritura de caché, se registra un *warning* estructurado y se continúa devolviendo la traducción generada.
   - Si el proveedor LLM falla o no está configurado, se devuelve `503 LLM_UNAVAILABLE` en formato uniforme con `Retry-After: 10`, sin afectar `GET /health` ni el resto de la plataforma.

---

## 4. Proveedor LLM (Gemini 3.5 Flash-Lite vía API de Gemini)

El dominio depende únicamente del protocolo `TranslationProvider`. El adaptador `GeminiTranslationProvider` se integra con la API nativa de Gemini (`POST /models/{AI_LLM_MODEL}:generateContent` con header `x-goog-api-key`):

- **Calidad cinematográfica:** instruye explícitamente a conservar nombres propios (actores, personajes, directores, lugares) y el título original (`movieTitle` / `preserveTitle`), y a dejar sin cambios textos que ya estén en el idioma destino.
- **Control de latencia y salida:** usa `temperature: 0.1`, `responseMimeType: "application/json"` y `thinkingConfig: {"thinkingLevel": "minimal"}`, descartando partes `thought: true` y validando correspondencia 1:1 por `id`.
- **Presupuesto interactivo:** reintenta solo ante errores transitorios (`429`, `5xx`, timeouts de red o JSON desalineado) hasta `AI_LLM_MAX_ATTEMPTS` (default `3`) con backoff exponencial `0,5 s · 2^n` acotado por `AI_LLM_BACKOFF_CAP_S` más jitter, dentro de un presupuesto total de `24 s`, por debajo del timeout de `api-gateway` (`AI_UPSTREAM_TIMEOUT_MS=30000`). Cualquier otro estado (p. ej. `400`/`401`/`403`) o la falta de `GEMINI_API_KEY` falla de inmediato sin reintentos. Al agotar los intentos responde `503 LLM_UNAVAILABLE` con `Retry-After: 10`.
- **Modelo y cuota:** usa `gemini-3.5-flash-lite` (15 solicitudes y 250.000 tokens por minuto), con la misma `GEMINI_API_KEY` que `cleaning-service` pero con cuota independiente de Gemma 4, así que la traducción no compite con la curación. Se eligió por latencia: sobre 10 reseñas reales tarda ~1,7 s contra ~9,8 s de Gemma 4. Cada lote de reseñas cuenta como una sola solicitud (hasta `AI_LLM_MAX_BATCH_SIZE=50`) y los aciertos de caché no consumen cuota.
- **Si vence el timeout del Gateway:** si la respuesta no llega en 30 s, `api-gateway` corta la llamada y responde `503 UPSTREAM_UNAVAILABLE`; la traducción que termine después igualmente se persiste en caché y la siguiente solicitud la obtiene con `cached: true`. Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre los timeouts y errores del Gateway.

---

## 5. Variables de entorno

| Variable | Default | Descripción |
|---|---|---|
| `HOST` / `PORT` | `0.0.0.0` / `3005` | Dirección y puerto interno del servidor HTTP. |
| `LOG_LEVEL` | `info` | Nivel de logging JSON (`debug`, `info`, `warn` o `warning`, `error`). |
| `REPOSITORY_URL` | `http://repository:8000` | URL base interna del microservicio `repository`. |
| `REPOSITORY_TIMEOUT_MS` | `5000` | Timeout HTTP hacia `repository`. |
| `GEMINI_URL` | `https://generativelanguage.googleapis.com/v1beta` | Endpoint base de la API nativa de Gemini (no se define en `docker-compose.yml`; solo se sobreescribe en pruebas). |
| `GEMINI_API_KEY` | *(vacío)* | Clave de API compartida con `cleaning-service` (cargada como `SecretStr`, nunca registrada en logs). |
| `AI_LLM_MODEL` | `gemini-3.5-flash-lite` | Identificador del modelo en Gemini. |
| `AI_LLM_TIMEOUT_MS` | `15000` | Timeout por intento hacia el proveedor LLM. |
| `AI_LLM_MAX_ATTEMPTS` | `3` | Máximo de intentos ante fallas transitorias del proveedor LLM. |
| `AI_LLM_BACKOFF_CAP_S` | `4.0` | Tope de espera por reintento (en segundos). |
| `AI_LLM_MAX_BATCH_SIZE` | `50` | Máximo de textos por solicitud en modo lote (`texts`). |
| `AI_MAX_TEXT_LENGTH` | `4000` | Longitud máxima en caracteres por texto individual. |
| `AI_SUPPORTED_LANGUAGES` | `es,en,pt,fr,de,it` | Suite de códigos ISO 639-1 habilitados. |

---

## 6. Pruebas

### Suite unitaria y de contrato (sin red; dobles de `tests/doubles.py`)
```bash
cd services/ai-service
pytest -m "not integration" -v
ruff check .
ruff format --check .
```

### Suite de integración real (contra `repository`, `mongodb` y `api-gateway` en `backend_net`)
Con el stack levantado mediante `docker compose up --build -d --wait mongodb repository rabbitmq api-gateway ai-service`:

```bash
docker run --rm --network backend_net \
  -v "$(pwd)/services/ai-service:/work" -w /work \
  -e AI_IT_REPOSITORY_URL=http://repository:8000 \
  -e AI_IT_GATEWAY_URL=http://api-gateway:8000 \
  python:3.12-slim bash -c "pip install -q '.[dev]' && pytest -m integration -v"
```

---

## Referencias

- Ver [contrato-http.md](contrato-http.md) para detalles sobre endpoints, payloads y códigos de error.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre el enrutamiento desde `api-gateway` y el formato uniforme de errores.
- Ver [ia.md](../../../docs/specs/ia.md) para detalles sobre los requerimientos funcionales y escenarios verificables de traducción.
- Ver [contrato-graphql.md](../../repository/docs/contrato-graphql.md) para detalles sobre las operaciones `translations` y `saveTranslations` de `repository`.
