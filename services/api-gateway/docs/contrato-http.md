# Contrato HTTP de `api-gateway`

Punto único de entrada HTTP del frontend hacia el backend de **Starflix** (puerto `8000` en `frontend_net`, accedido desde Nginx bajo `/api/*`).

---

## 1. Tabla de ruteo

| Método | Ruta pública | Ruta interna | Servicio destino | Validación de borde (`400`) |
|---|---|---|---|---|
| `GET` | `/health` | — | `api-gateway` | — |
| `GET` | `/api/system/status` | — | `api-gateway` | — |
| `GET` | `/api/movies` | `GET /internal/movies` | `catalog-service` | `page >= 1`, `limit 1..100` |
| `GET` | `/api/movies/{id}` | `GET /internal/movies/{id}` | `catalog-service` | `id` ObjectId (24 hex) |
| `GET` | `/api/movies/{id}/reviews` | `GET /internal/movies/{id}/reviews` | `catalog-service` | `id` ObjectId, `page >= 1`, `limit 1..100` |
| `GET` | `/api/users` | `GET /internal/users` | `catalog-service` | `limit 1..100` |
| `GET` | `/api/recommendations` | `GET /internal/recommendations` | `recommendation-service` | `userId` opcional; si está presente, `usr_0001`–`usr_2000` |
| `GET` | `/api/movies/{id}/similar` | `GET /internal/movies/{id}/similar` | `recommendation-service` | `id` ObjectId (24 hex) |
| `POST` | `/api/interactions` | `POST /internal/interactions` | `interaction-service` | JSON válido (`movie_id`, `user_id` en `usr_0001`–`usr_2000`, `rating` entero `1..5`, `comment` ≤ 2000 chars) |
| `GET` | `/api/audit/summary` | `GET /internal/audit/summary` | `cleaning-service` | — |
| `GET` | `/api/audit/entries` | `GET /internal/audit/entries` | `cleaning-service` | `type` enum `AuditAnomalyType`, `page >= 1`, `limit 1..100` |
| `POST` | `/api/ai/translate` | `POST /internal/ai/translate` | `ai-service` | JSON válido con idioma destino (`targetLanguage`/`target_language`/`language`) y `text` o `texts` no vacíos |
| `POST` | `/api/ai/chat` | `POST /internal/ai/chat` | `ai-service` | JSON válido con `message` no vacío (≤ 4000 chars) y `userId` opcional en `usr_0001`–`usr_2000` |

---

## 2. Endpoints resueltos por el Gateway

### `GET /health`

Responde `200 OK` de forma independiente a la disponibilidad de los microservicios downstream:

```json
{
  "status": "ok",
  "service": "api-gateway",
  "rabbitmq": "connected"
}
```

Valores posibles de `rabbitmq`: `"connected"`, `"reconnecting"` o `"mock"`.

### `GET /api/system/status`

Incluye `Cache-Control: no-store` y expone el estado de habilitación progresiva alineado al frontend:

```json
{
  "state": "ready",
  "curation": {
    "status": "done",
    "startedAt": "2026-12-07T18:00:00Z",
    "finishedAt": "2026-12-07T18:00:30Z"
  },
  "recommendations": {
    "status": "ready",
    "indexedAt": "2026-12-07T18:01:00Z",
    "version": "rec-v1"
  },
  "features": {
    "catalog": true,
    "recommendations": true,
    "interactions": true
  },
  "dataVersion": "v1",
  "updatedAt": "2026-12-07T18:01:00Z"
}
```

---

## 3. Formato de errores y headers

Todas las respuestas de error generadas por el Gateway siguen el formato uniforme:

```json
{
  "error": {
    "code": "...",
    "message": "..."
  }
}
```

| HTTP | `error.code` | Cuándo ocurre |
|---|---|---|
| `400` | `BAD_USER_INPUT` | Validación de borde fallida (sin invocar al microservicio destino) |
| `404` | `ROUTE_NOT_FOUND` | Ruta HTTP no registrada |
| `405` | `METHOD_NOT_ALLOWED` | Método HTTP no permitido para la ruta |
| `423` | *(propagado)* | Microservicio indica que la curación o indexación está en curso |
| `503` | `UPSTREAM_UNAVAILABLE` | Upstream caído, timeout excedido o respuesta `5xx` no estructurada |
| `500` | `INTERNAL_ERROR` | Error interno inesperado (sin filtrar detalles técnicos) |

Todas las respuestas incluyen el header `X-Request-Id` (preservado si llega válido o generado automáticamente) y propagan `X-Catalog-Partial` y `X-Curation-Status` cuando los devuelve `catalog-service`.

---

## 4. Variables de entorno

| Variable | Default | Propósito |
|---|---|---|
| `HOST` | `0.0.0.0` | Interfaz de escucha |
| `PORT` | `8000` | Puerto HTTP (consumido por Nginx del frontend) |
| `LOG_LEVEL` | `info` | Nivel de logs JSON (`debug`, `info`, `warn`, `error`) |
| `SHUTDOWN_TIMEOUT_MS` | `10000` | Tiempo límite para apagado ordenado |
| `CATALOG_SERVICE_URL` | `http://catalog-service:3001` | Base URL de `catalog-service` |
| `RECOMMENDATION_SERVICE_URL` | `http://recommendation-service:3002` | Base URL de `recommendation-service` |
| `INTERACTION_SERVICE_URL` | `http://interaction-service:3003` | Base URL de `interaction-service` |
| `CLEANING_SERVICE_URL` | `http://cleaning-service:3004` | Base URL de `cleaning-service` |
| `AI_SERVICE_URL` | `http://ai-service:3005` | Base URL de `ai-service` |
| `DEFAULT_UPSTREAM_TIMEOUT_MS` | `5000` | Timeout para servicios estándar |
| `AI_UPSTREAM_TIMEOUT_MS` | `30000` | Timeout extendido para `ai-service` |
| `RABBITMQ_MODE` | `amqp` | Modo del consumidor (`amqp` o `mock`) |
| `RABBITMQ_URL` | `amqp://starflix:starflix@rabbitmq:5672/` | URI AMQP (validada en modo `amqp`) |
| `RABBITMQ_EXCHANGE` | `starflix.events` | Exchange topic durable |
| `RABBITMQ_RECONNECT_MS` | `3000` | Intervalo de reconexión ante fallas del broker |

---

## 5. Referencias

- Ver [arquitectura.md](arquitectura.md) para detalles sobre la arquitectura interna, decisiones de RabbitMQ y ejecución de tests.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre los contratos globales de la plataforma.
- Ver [identidad-usuario.md](../../../docs/specs/identidad-usuario.md) para detalles sobre el conjunto válido de usuarios `usr_0001`–`usr_2000`.
