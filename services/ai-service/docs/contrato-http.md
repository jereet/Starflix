# Contrato HTTP Interno — `ai-service`

Rutas expuestas por `ai-service` en `backend_net` (puerto `3005`, sin publicación al host) y consumidas exclusivamente por `api-gateway`.

---

## 1. Endpoints

| Método y Ruta interna | Ruta pública (`api-gateway`) | Descripción |
|---|---|---|
| `GET /health` | — *(solo interno)* | Salud del servicio, conectividad con `repository` y estado de configuración del LLM. |
| `POST /internal/ai/translate` | `POST /api/ai/translate` | Traducción dinámica individual (`text`) o por lote (`texts`) con caché persistida. El frontend usa siempre el modo lote, para la sinopsis y para las reseñas. |

El asistente conversacional (chat) está fuera del alcance de la entrega: no existe `POST /internal/ai/chat` (responde `404 ROUTE_NOT_FOUND`).

Todas las respuestas propagan el header `X-Request-Id` recibido desde `api-gateway` (o generan uno nuevo si no fue enviado).

---

## 2. `GET /health`

Verifica `repository` (`GET /health`) y reporta si el proveedor LLM está configurado sin consumir tokens de inferencia.

**Respuesta `200 OK`:**
```json
{
  "status": "ok",
  "service": "ai-service",
  "repository": "connected",
  "llm": {
    "provider": "gemini",
    "model": "gemini-3.5-flash-lite",
    "status": "configured"
  }
}
```

- `repository`: siempre `"connected"` en respuestas `200`.
- `llm.status`: `"configured"` | `"unconfigured"` (sin `GEMINI_API_KEY`; el servicio sigue sano pero `translate` responde `503 LLM_UNAVAILABLE`).
- Si `repository` no responde, devuelve **`503 REPOSITORY_UNAVAILABLE`** en formato uniforme.

---

## 3. `POST /internal/ai/translate`

### Request JSON

Acepta exactamente **uno** de `text` (traducción individual) o `texts` (lote, por ejemplo comentarios de reseñas de una película).

| Campo | Tipo | Obligatorio | Regla |
|---|---|---|---|
| `text` | `string` | Sí *(si no se envía `texts`)* | No vacío tras `trim`; máximo `AI_MAX_TEXT_LENGTH` caracteres (default `4000`). |
| `texts` | `string[]` | Sí *(si no se envía `text`)* | Entre `1` y `AI_LLM_MAX_BATCH_SIZE` (default `50`) cadenas no vacías. |
| `targetLanguage` | `string` | Sí | Acepta también los aliases `target_language` y `language`. Normaliza códigos regionales (`es-AR` → `es`) y valida contra `AI_SUPPORTED_LANGUAGES` (`es`, `en`, `pt`, `fr`, `de`, `it`). |
| `sourceLanguage` | `string` | No | Alias `source_language`. Si coincide con `targetLanguage`, devuelve el texto sin cambios sin llamar al LLM. |
| `contentType` | `string` | No | Alias `content_type`. Valores: `"synopsis"`, `"review"` o `"generic"` (default). |
| `movieTitle` | `string` | No | Alias `movie_title`. Título original de referencia para conservar sin traducir. |
| `preserveTitle` | `boolean` | No | Alias `preserve_title`. Default `true`. |

### Ejemplo — Modo individual

**Request:**
```json
{
  "text": "Dom Cobb is a skilled thief in Inception who steals secrets from the subconscious.",
  "targetLanguage": "es",
  "contentType": "synopsis",
  "movieTitle": "Inception",
  "preserveTitle": true
}
```

**Response `200 OK`:**
```json
{
  "translatedText": "Dom Cobb es un hábil ladrón en Inception que roba secretos del subconsciente.",
  "targetLanguage": "es",
  "cached": false,
  "model": "gemini-3.5-flash-lite"
}
```

Una segunda solicitud equivalente devuelve `cached: true` desde `repository` sin invocar al LLM.

### Ejemplo — Modo lote (reseñas)

**Request:**
```json
{
  "texts": [
    "Masterpiece directed by Christopher Nolan!",
    "Great soundtrack, a bit long."
  ],
  "targetLanguage": "pt",
  "contentType": "review"
}
```

**Response `200 OK`:**
```json
{
  "translations": [
    {
      "translatedText": "Obra-prima dirigida por Christopher Nolan!",
      "cached": false
    },
    {
      "translatedText": "Ótima trilha sonora, um pouco longa.",
      "cached": false
    }
  ],
  "targetLanguage": "pt",
  "cachedCount": 0,
  "model": "gemini-3.5-flash-lite"
}
```

El arreglo `translations` mantiene estrictamente el mismo orden 1:1 que `texts` para que el cliente reemplace únicamente el texto del comentario sin alterar calificaciones ni datos de autor.

---

## 4. Formato uniforme de errores

Todos los errores respetan el contrato general de Starflix:

```json
{
  "error": {
    "code": "LLM_UNAVAILABLE",
    "message": "El servicio de traducción no está disponible temporalmente. Intentá nuevamente más tarde."
  }
}
```

| HTTP | Código (`error.code`) | Cuándo ocurre |
|---|---|---|
| `400` | `BAD_USER_INPUT` | JSON inválido, campos faltantes, `text` y `texts` enviados a la vez, idioma no soportado, texto o lote que excede los límites configurados. |
| `404` | `ROUTE_NOT_FOUND` | Ruta inexistente en `ai-service`. |
| `405` | `METHOD_NOT_ALLOWED` | Método HTTP no permitido para la ruta. |
| `503` | `LLM_UNAVAILABLE` | Falta `GEMINI_API_KEY`, el proveedor LLM rechaza la solicitud, no responde, excede timeout o devuelve respuestas inválidas tras los reintentos configurados. Incluye `Retry-After: 10`. |
| `503` | `REPOSITORY_UNAVAILABLE` | `repository` no está disponible durante `GET /health`. |
| `500` | `INTERNAL_ERROR` | Error interno inesperado (sin exponer detalles técnicos ni stack traces). |

---

## Referencias

- Ver [arquitectura.md](arquitectura.md) para detalles sobre diseño interno, caché en `repository`, adaptador Gemini y pruebas.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre el mapeo `/api/ai/*` → `/internal/ai/*` en `api-gateway`.
- Ver [ia.md](../../../docs/specs/ia.md) para detalles sobre los escenarios verificables de traducción y degradación controlada.
