# Contrato HTTP de `api-gateway`

Punto único de entrada HTTP del frontend hacia el backend de **Starflix** (puerto `8000` en `frontend_net`, accedido desde Nginx bajo `/api/*`).

---

## 1. Tabla de ruteo

| Método | Ruta pública | Ruta interna | Servicio destino | Validación de borde (`400`) |
|---|---|---|---|---|
| `GET` | `/health` | — | `api-gateway` | — |
| `GET` | `/api/events` | — *(stream SSE del gateway)* | `api-gateway` | — |
| `GET` | `/api/movies` | `GET /internal/movies` | `catalog-service` | `page >= 1`, `limit 1..100` |
| `GET` | `/api/movies/{id}` | `GET /internal/movies/{id}` | `catalog-service` | `id` ObjectId (24 hex) |
| `GET` | `/api/movies/{id}/reviews` | `GET /internal/movies/{id}/reviews` | `catalog-service` | `id` ObjectId, `page >= 1`, `limit 1..100` |
| `GET` | `/api/users` | `GET /internal/users` | `catalog-service` | `limit 1..100` |
| `GET` | `/api/users/{userId}/reviews` | `GET /internal/users/{userId}/reviews` | `catalog-service` | `userId` `usr_0001`–`usr_2000`, `minRating 1..5`, `limit 1..100` |
| `GET` | `/api/recommendations` | `GET /internal/recommendations` | `recommendation-service` | `userId` opcional; si está presente, `usr_0001`–`usr_2000`; `limit 1..100` (el servicio aplica su propio máximo, 50 por defecto) |
| `GET` | `/api/movies/{id}/similar` | `GET /internal/movies/{id}/similar` | `recommendation-service` | `id` ObjectId (24 hex) |
| `GET` | `/api/interactions` | `GET /internal/interactions?movieId&userId` | `interaction-service` | `movieId` obligatorio ObjectId (24 hex), `userId` obligatorio en `usr_0001`–`usr_2000` |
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

Valores posibles de `rabbitmq`: `"connected"` o `"reconnecting"`.

### `GET /api/events`

Stream [Server-Sent Events](https://html.spec.whatwg.org/multipage/server-sent-events.html) que notifica al frontend cuando una funcionalidad pasa a estar disponible, para que muestre el aviso de recargar la página. No reemplaza a los `423`: es solo una notificación, sin historial (un cliente que se conecta después del evento no lo recibe).

**Headers de respuesta:** `200 OK`, `Content-Type: text/event-stream; charset=utf-8`, `Cache-Control: no-cache`, `X-Accel-Buffering: no` (y `X-Request-Id`).

**Al conectar** se envía el tiempo de reconexión sugerido y un comentario inicial:

```text
retry: 5000
: conectado a las notificaciones de Starflix

```

**Eventos** (uno por mensaje recibido en RabbitMQ, difundido a todos los clientes conectados):

| Evento RabbitMQ | `event:` SSE | `data:` |
|---|---|---|
| `catalog.cleaned` | `interactions.available` | `{"dataVersion":"<payload.data_version>"}` |
| `recommendations.ready` | `recommendations.available` | `{"dataVersion":"<payload.dataVersion>"}` |

Si el payload no informa la versión, `dataVersion` es `null`. Ejemplo:

```text
event: interactions.available
data: {"dataVersion":"run_42"}

```

**Keep-alive:** un comentario `: ping` cada 25 segundos. Cada escritura se envía con `Flush` inmediato.

**Ciclo de vida:** la conexión no tiene timeout de escritura ni de lectura del lado del Gateway; se cierra cuando el cliente se desconecta o cuando el Gateway se apaga (el `EventSource` del navegador reconecta solo según `retry`). Nginx debe servir `/api/events` con `proxy_buffering off`.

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
| `423` | *(propagado)* | `recommendation-service` o `interaction-service` todavía no están operativos (se reenvía su `Retry-After`) |
| `503` | `UPSTREAM_UNAVAILABLE` | Upstream caído, timeout excedido o respuesta `5xx` no estructurada |
| `500` | `INTERNAL_ERROR` | Error interno inesperado (sin filtrar detalles técnicos) |

Todas las respuestas incluyen el header `X-Request-Id` (preservado si llega válido o generado automáticamente). De las respuestas upstream solo se reenvían `Content-Type`, `Cache-Control` y `Retry-After`.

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
| `RABBITMQ_URL` | `amqp://starflix:starflix@rabbitmq:5672/` | URI AMQP/AMQPS (validada al iniciar) |
| `RABBITMQ_EXCHANGE` | `starflix.events` | Exchange topic durable |
| `RABBITMQ_RECONNECT_MS` | `3000` | Intervalo de reconexión ante fallas del broker |

---

## 5. Referencias

- Ver [arquitectura.md](arquitectura.md) para detalles sobre la arquitectura interna, la suscripción a RabbitMQ, el hub SSE y la ejecución de tests.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre los contratos globales de la plataforma.
- Ver [identidad-usuario.md](../../../docs/specs/identidad-usuario.md) para detalles sobre el conjunto válido de usuarios `usr_0001`–`usr_2000`.
