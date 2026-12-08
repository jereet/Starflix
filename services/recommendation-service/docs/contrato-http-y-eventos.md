# Contrato HTTP, Eventos RabbitMQ y Configuración

Especificación de las interfaces expuestas y consumidas por `recommendation-service`, alineadas con `api-gateway`, `repository` y `frontend`.

---

## 1. Endpoints HTTP (`PORT=3002`, red `backend_net`)

Todas las respuestas incluyen el header `X-Request-Id` (preservando el enviado por `api-gateway` o generando un UUID v4 cuando se consulta internamente).

### `GET /health`
Verifica la salud del contenedor para el `healthcheck` de Docker Compose (siempre `200 OK` mientras el proceso HTTP esté sano, informando por separado el estado del índice):

```json
{
  "status": "ok",
  "service": "recommendation-service",
  "indexStatus": "ready",
  "version": "rec-v1-1796731200",
  "dataVersion": "v1",
  "indexedAt": "2026-12-08T12:00:00Z",
  "rabbitmq": "connected"
}
```

### `GET /internal/recommendations`
- **Query params:**
  - `userId` *(opcional)*: `usr_0001` a `usr_2000`. (`api-gateway` valida este rango en el borde y reenvía únicamente `userId`).
  - `limit` *(opcional, uso interno)*: entero `1..50` (default `12`).
- **Respuestas:**
  - `200 OK`:
    ```json
    {
      "items": [
        {
          "id": "573a13a4f29313caabd10527",
          "title": "Blade Runner",
          "year": 1982,
          "runtime": 117,
          "genres": ["Sci-Fi", "Thriller"],
          "directors": ["Ridley Scott"],
          "cast": ["Harrison Ford", "Rutger Hauer"],
          "plot": "...",
          "fullplot": "...",
          "poster": "https://...",
          "imdb": { "rating": 8.1, "votes": 412000 },
          "released": "1982-06-25T00:00:00Z",
          "rated": "R"
        }
      ],
      "strategy": "personalized",
      "userId": "usr_0001"
    }
    ```
    *(`strategy` toma `"personalized"` cuando el usuario tiene `≥ 3` valoraciones válidas, o `"popular"` cuando `userId` está ausente o no supera el umbral mínimo).*
  - `400 Bad Request` (`BAD_USER_INPUT`): `userId` o `limit` fuera de formato/rango.
  - `423 Locked` (`RECOMMENDATIONS_INDEXING`): el índice aún no está operativo.

### `GET /internal/movies/{id}/similar`
- **Path params:** `id` (ObjectId hexadecimal de 24 caracteres).
- **Query params:** `limit` *(opcional, uso interno)*: entero `1..50` (default `10`).
- **Respuestas:**
  - `200 OK`:
    ```json
    {
      "items": [ /* MovieSummary[] excluyendo {id} */ ],
      "movieId": "573a13a4f29313caabd10527"
    }
    ```
  - `400 Bad Request` (`BAD_USER_INPUT`): `id` malformado.
  - `404 Not Found` (`MOVIE_NOT_FOUND`): `id` inexistente en el catálogo curado.
  - `423 Locked` (`RECOMMENDATIONS_INDEXING`): el índice aún no está operativo.

### Formato uniforme de errores
```json
{
  "error": {
    "code": "RECOMMENDATIONS_INDEXING",
    "message": "El motor de recomendaciones aún se está inicializando."
  }
}
```

---

## 2. Integración con RabbitMQ (`starflix.events`)

- **Exchange:** `starflix.events` (`topic`, `durable=true`).
- **Consumo de `catalog.cleaned`:**
  - Consume directamente de la **cola durable `catalog.cleaned`** (con `ack` manual y `prefetch_count=1`). `api-gateway` utiliza una cola efímera exclusiva para su propia escucha de `catalog.cleaned`, por lo que no existe competencia por los mensajes de la cola durable.
  - Deduplica entregas repetidas por `message_id`.
  - Mensajes con JSON corrupto o `version != 1` se descartan con `reject(requeue=False)`; fallas transitorias de red al consultar `Repository` hacen `nack(requeue=True)` tras una breve espera para preservar la entrega.
- **Publicación de `recommendations.ready`:**
  - Publica en `starflix.events` con routing key `recommendations.ready`, `delivery_mode=2` (persistente), `publisher_confirms=True` y `message_id` único (`rec-ready-<uuid4>`).
  - Si la carga en *warm start* concluye antes de establecerse el canal AMQP, el evento queda retenido en memoria y se despacha automáticamente apenas se confirma la conexión:
    ```json
    {
      "version": 1,
      "type": "recommendations.ready",
      "occurredAt": "2026-12-08T12:00:00Z",
      "payload": {
        "version": "rec-v1-1796731200",
        "dataVersion": "v1"
      }
    }
    ```

---

## 3. Variables de entorno

| Variable | Default | Descripción |
|---|---|---|
| `HOST` | `0.0.0.0` | Interfaz HTTP de escucha |
| `PORT` | `3002` | Puerto interno en `backend_net` |
| `LOG_LEVEL` | `info` | Nivel de logging (`debug`, `info`, `warn`, `error`) |
| `DATA_DIR` | `/data` | Ruta del volumen `recommendation_data` |
| `REPOSITORY_MODE` | `graphql` | Modo del cliente de datos (`graphql` o `mock`) |
| `REPOSITORY_URL` | `http://repository:8000` | URL base de `repository` |
| `REPOSITORY_TIMEOUT_MS` | `15000` | Timeout HTTP por petición GraphQL |
| `REPOSITORY_MOVIES_BATCH_SIZE` | `2000` | Tamaño de lote para `moviesCursor` (`≤ 5000`) |
| `REPOSITORY_REVIEWS_BATCH_SIZE` | `4000` | Tamaño de lote para `reviewsCursor` (`≤ 5000`) |
| `RABBITMQ_MODE` | `amqp` | Modo del bus de eventos (`amqp` o `mock`) |
| `RABBITMQ_URL` | `amqp://starflix:starflix@rabbitmq:5672/` | URI AMQP del broker |
| `RABBITMQ_EXCHANGE` | `starflix.events` | Exchange `topic` durable |
| `RABBITMQ_RECONNECT_MS` | `3000` | Espera entre reintentos de conexión AMQP |
| `DEFAULT_RECOMMENDATIONS_LIMIT` | `12` | Cantidad por defecto en `/internal/recommendations` |
| `DEFAULT_SIMILAR_LIMIT` | `10` | Cantidad por defecto en `/internal/movies/{id}/similar` |
| `MIN_USER_REVIEWS_FOR_PERSONALIZED` | `3` | Mínimo de votos válidos para activar estrategia personalizada |
| `MMR_LAMBDA` | `0.85` | Balance relevancia vs. diversidad en post-ranking (`0..1`) |
| `MAX_PER_DIRECTOR` | `2` | Tope suave por director principal en un mismo riel |
| `MAX_PER_FRANCHISE` | `2` | Tope suave por franquicia/saga en un mismo riel |

---

## 4. Referencias

- Ver [arquitectura.md](arquitectura.md) para detalles sobre la estructura de paquetes y límites de red.
- Ver [ciclo-de-vida-y-persistencia.md](ciclo-de-vida-y-persistencia.md) para detalles sobre transiciones de estado y artefactos.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre los contratos globales de Starflix.
