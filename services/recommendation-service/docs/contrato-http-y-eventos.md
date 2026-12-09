# Contrato HTTP, Eventos RabbitMQ y Configuración

Especificación de las interfaces expuestas y consumidas por `recommendation-service`, consumidas por `api-gateway` y alineadas con `repository`.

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
  - `userId` *(opcional)*: `usr_0001` a `usr_2000`. (`api-gateway` valida este rango en el borde y reenvía `userId` y `limit`).
  - `limit` *(opcional)*: entero `1..50` (default `12`). El `api-gateway` lo reenvía desde `GET /api/recommendations?limit`; la home pide 30 populares para sortear el carrusel.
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
  - `423 Locked` (`RECOMMENDATIONS_INDEXING`): el índice aún no está operativo. Incluye el header `Retry-After: 10`.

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
  - `423 Locked` (`RECOMMENDATIONS_INDEXING`): el índice aún no está operativo. Incluye el header `Retry-After: 10`.

### Formato uniforme de errores
Los `423 RECOMMENDATIONS_INDEXING` se envían con el header `Retry-After: 10` (segundos sugeridos antes de reintentar).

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
  - Declara y consume la **cola durable `catalog.cleaned`** (binding `catalog.cleaned`, con `ack` manual y `prefetch_count=1`). Es la única cola que declara este servicio.
  - Deduplica entregas repetidas por `message_id`.
  - Mensajes con JSON corrupto o `version != 1` se descartan con `reject(requeue=False)`; fallas transitorias de red al consultar `Repository` hacen `nack(requeue=True)` tras una breve espera para preservar la entrega.
- **Publicación de `recommendations.ready`:**
  - Solo publica en el exchange `starflix.events` con routing key `recommendations.ready`; **no** declara ni bindea una cola durable para este evento (quien quiera escucharlo declara su propia cola).
  - Se publica únicamente al construir y activar un índice nuevo. No se publica en arranque en caliente (carga de artefactos previos) ni ante un `catalog.cleaned` con el mismo `dataVersion` del índice activo.
  - Propiedades AMQP: `delivery_mode=2` (persistente), canal con `publisher_confirms=True`, `content_type=application/json` y `message_id` único `rec-ready-<uuid4>` (un id nuevo por publicación).
  - Si la publicación ocurre antes de establecerse el canal AMQP (o falla), el último evento queda retenido en memoria y se despacha apenas se confirma la conexión.
  - Sobre JSON (v1):

    | Campo | Tipo | Descripción |
    |---|---|---|
    | `version` | entero | Versión del sobre; siempre `1`. |
    | `type` | string | Siempre `"recommendations.ready"`. |
    | `occurredAt` | string ISO-8601 UTC (`Z`) | Momento de publicación. |
    | `payload.version` | string | Versión del índice activado (`rec-<dataVersion>-<epoch_segundos>`). |
    | `payload.dataVersion` | string | Versión del catálogo curado sobre la que se indexó (la `dataVersion` de `catalog.cleaned`). |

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

| Variable | Default | Variable en `.env` | Descripción |
|---|---|---|---|
| `HOST` | `0.0.0.0` | — (fija en el compose) | Interfaz HTTP de escucha |
| `PORT` | `3002` | — (fija en el compose) | Puerto interno en `backend_net` |
| `LOG_LEVEL` | `info` | `RECOMMENDATION_LOG_LEVEL` | Nivel de logging (`debug`, `info`, `warn`, `error`) |
| `DATA_DIR` | `/data` | — (fija en el compose) | Ruta del volumen `recommendation_data` |
| `REPOSITORY_URL` | `http://repository:8000` | — (fija en el compose) | URL base de `repository` |
| `REPOSITORY_TIMEOUT_MS` | `15000` | `RECOMMENDATION_REPOSITORY_TIMEOUT_MS` | Timeout HTTP por petición GraphQL |
| `REPOSITORY_MOVIES_BATCH_SIZE` | `2000` | — (no se expone en el compose) | Tamaño de lote para `moviesCursor` (`≤ 5000`) |
| `REPOSITORY_REVIEWS_BATCH_SIZE` | `4000` | — (no se expone en el compose) | Tamaño de lote para `reviewsCursor` (`≤ 5000`) |
| `RABBITMQ_URL` | `amqp://starflix:starflix@rabbitmq:5672/` | `RABBITMQ_DEFAULT_USER`, `RABBITMQ_DEFAULT_PASS` (componen la URL) | URI AMQP del broker |
| `RABBITMQ_EXCHANGE` | `starflix.events` | `RABBITMQ_EXCHANGE` (compartida) | Exchange `topic` durable |
| `RABBITMQ_RECONNECT_MS` | `3000` | `RABBITMQ_RECONNECT_MS` (compartida) | Espera entre reintentos de conexión AMQP |
| `DEFAULT_RECOMMENDATIONS_LIMIT` | `12` | — (no se expone en el compose) | Cantidad por defecto en `/internal/recommendations` |
| `DEFAULT_SIMILAR_LIMIT` | `10` | — (no se expone en el compose) | Cantidad por defecto en `/internal/movies/{id}/similar` |
| `MAX_LIMIT` | `50` | — (no se expone en el compose) | Tope del parámetro `limit` en ambos endpoints; también dimensiona el pool de populares (`max(150, 3 × MAX_LIMIT)`) |
| `PRECOMPUTED_USER_TOP_K` | `24` | — (no se expone en el compose) | Recomendaciones precalculadas por usuario en el índice |
| `PRECOMPUTED_SIMILAR_TOP_K` | `20` | — (no se expone en el compose) | Películas similares precalculadas por película en el índice |
| `TFIDF_MAX_FEATURES` | `25000` | — (no se expone en el compose) | Vocabulario máximo del TF-IDF sobre la *Metadata Soup* |
| `LSA_COMPONENTS` | `128` | — (no se expone en el compose) | Dimensiones de la reducción LSA (`TruncatedSVD`) del contenido |
| `SVD_COMPONENTS` | `48` | — (no se expone en el compose) | Factores latentes del SVD colaborativo sobre la matriz usuario-película |
| `MIN_USER_REVIEWS_FOR_PERSONALIZED` | `3` | — (no se expone en el compose) | Mínimo de votos válidos para activar estrategia personalizada |
| `MMR_LAMBDA` | `0.85` | — (no se expone en el compose) | Balance relevancia vs. diversidad en post-ranking (`0..1`) |
| `MAX_PER_DIRECTOR` | `2` | — (no se expone en el compose) | Tope suave por director principal en un mismo riel |
| `MAX_PER_FRANCHISE` | `2` | — (no se expone en el compose) | Tope suave por franquicia/saga en un mismo riel |

Las variables sin equivalente en `.env` toman el valor fijado en `docker-compose.yml` o su default.

---

## 4. Referencias

- Ver [arquitectura.md](arquitectura.md) para detalles sobre la estructura de paquetes y límites de red.
- Ver [ciclo-de-vida-y-persistencia.md](ciclo-de-vida-y-persistencia.md) para detalles sobre transiciones de estado y artefactos.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre los contratos globales de Starflix.
