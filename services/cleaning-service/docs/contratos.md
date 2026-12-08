# Contratos de `cleaning-service`

Interfaces que expone y consume `cleaning-service`. Los contratos generales del sistema están en [contratos.md](../../../docs/arquitectura/contratos.md); acá se detalla solo lo propio del servicio.

---

## 1. HTTP (`PORT=3004`, red `backend_net`)

Todas las respuestas incluyen `X-Request-Id` (se preserva el recibido desde `api-gateway` o se genera un UUID v4). Los errores usan el sobre uniforme `{"error": {"code", "message"}}`.

### `GET /health`

Liveness del proceso para el `healthcheck` de Docker Compose. Siempre responde `200` mientras el proceso HTTP esté sano, aunque la curación esté en curso o degradada. Además informa el estado de la curación (D9), igual que `recommendation-service` expone `indexStatus`:

```json
{
  "status": "ok",
  "service": "cleaning-service",
  "curationStatus": "running",
  "runId": "run_20261208T101500Z",
  "dataVersion": null,
  "phase": "fase 3: saneamiento de reseñas"
}
```

`curationStatus` vale `pending` hasta que el coordinador lee `system_state` por primera vez. `dataVersion` se completa al llegar a `done`.

### `GET /internal/audit/summary`

`api-gateway` la expone como `GET /api/audit/summary` y la reenvía sin query. La respuesta respeta `AuditSummary` de `frontend/src/types/audit.ts` (valores ilustrativos):

```json
{
  "runId": "run_20261208T101500Z",
  "curationStatus": "running",
  "totalRecords": 5321,
  "byType": {
    "duplicate_movie": 691, "invalid_year": 410, "invalid_runtime": 342,
    "invalid_genres": 378, "invalid_imdb_rating": 827, "title_whitespace": 120,
    "spam_review": 3402, "invalid_date": 910, "orphan_review": 1100,
    "duplicate_vote": 458, "llm_rating_inference": 0
  },
  "updatedAt": "2026-12-08T10:21:03Z"
}
```

- `byType` siempre trae las 11 claves de `AuditAnomalyType`, con `0` cuando no hay registros (la vista `/audit` muestra métricas en cero antes de la primera curación).
- `curationStatus` es el estado persistido en `system_state` (`pending`, `running`, `done` o `degraded`); durante la curación las métricas son parciales.

### `GET /internal/audit/entries?type&page&limit`

`api-gateway` valida `type` contra las 11 categorías, `page >= 1` y `limit` entre `1` y `100`, y reenvía solo esos parámetros. El servicio repite la validación de forma defensiva (`400 BAD_USER_INPUT`). Valores por defecto: `page=1`, `limit=20`.

```json
{
  "items": [
    {
      "id": "…", "runId": "run_…", "anomalyType": "llm_rating_inference",
      "collection": "reviews", "documentId": "573a…", "documentLabel": null,
      "field": "rating", "before": null, "after": 4,
      "reason": "Comentario elogioso sobre la actuación",
      "llm": { "model": "gemma-4-26b-a4b-it", "justification": "…", "confidence": 0.82, "sourceComment": "Great movie…" },
      "status": "inferred", "createdAt": "2026-12-08T10:20:00Z"
    }
  ],
  "page": 1, "limit": 20, "total": 845, "totalPages": 43,
  "hasNextPage": true, "hasPrevPage": false
}
```

Los registros se ordenan del más reciente al más antiguo.

### Errores

| Código HTTP | `code` | Causa |
|---|---|---|
| `400` | `BAD_USER_INPUT` | `type`, `page` o `limit` inválidos. |
| `404` | `ROUTE_NOT_FOUND` | Ruta inexistente. |
| `503` | `REPOSITORY_UNAVAILABLE` | `repository` no responde o MongoDB no está disponible. El sobre estructurado evita que el gateway lo convierta en `UPSTREAM_UNAVAILABLE`. |

Ambas rutas son lecturas livianas: el pipeline de curación corre en segundo plano sin bloquear el event loop, por lo que responden dentro del timeout de 5 s del gateway incluso durante la curación.

## 2. Evento `catalog.cleaned` (RabbitMQ)

- **Exchange:** `starflix.events` (`topic`, durable). **Routing key:** `catalog.cleaned`.
- **Topología:** antes de publicar, el servicio declara de forma idempotente la cola durable `catalog.cleaned` con su binding, igual que sus consumidores. Así el evento queda guardado aunque `recommendation-service` todavía no se haya conectado.
- **Entrega:** mensaje persistente (`delivery_mode=2`), `Content-Type: application/json`, `messageId: catalog.cleaned:<data_version>` y *publisher confirms*. Si RabbitMQ no está disponible, se reintenta cada `RABBITMQ_RECONNECT_MS` hasta lograrlo.
- **Cuándo:** una sola vez por curación, **después** de persistir `done` en `system_state`. Nunca se publica en `degraded` ni en el arranque en caliente.

```json
{
  "version": 1,
  "type": "catalog.cleaned",
  "occurredAt": "2026-12-08T10:30:01Z",
  "payload": {
    "status": "done",
    "data_version": "run_20261208T101500Z",
    "run_id": "run_20261208T101500Z",
    "started_at": "2026-12-08T10:15:00Z",
    "finished_at": "2026-12-08T10:30:00Z",
    "metrics": { "...": "totales por fase" }
  }
}
```

`api-gateway` (`envelope.go`) y `recommendation-service` leen `data_version` y `status` del payload.

## 3. Operaciones consumidas de `repository`

| Canal | Operaciones |
|---|---|
| GraphQL | `systemState`, `updateCurationState`, `rawMoviesBatch`, `rawReviewsBatch`, `bulkCurateMovies`, `quarantineMovies`, `bulkCurateReviews`, `insertAuditLogs`, `ensurePostCurationIndexes`, `materializeUsers`, `auditSummary`, `auditEntries` |
| MCP | `get_curation_snapshot`, `get_anomalous_movies_batch`, `apply_movie_curation_decisions`, `get_unrated_reviews_batch`, `apply_review_inferences` |

Los valores `before`/`after` de `insertAuditLogs` se envían como texto Extended JSON: el escalar `ExtendedJSON` de `repository` interpreta los strings como JSON, por lo que un valor crudo como `"1994"` viaja como `'"1994"'`.

## 4. Variables de entorno

| Variable del contenedor | Variable en `.env` | Default | Descripción |
|---|---|---|---|
| `PORT` | — | `3004` | Puerto HTTP interno. |
| `LOG_LEVEL` | `CLEANING_LOG_LEVEL` | `info` | Nivel de logging. |
| `REPOSITORY_URL` | — | `http://repository:8000` | Base de GraphQL (`/internal/graphql`) y MCP (`/internal/mcp`). |
| `REPOSITORY_TIMEOUT_MS` | `CLEANING_REPOSITORY_TIMEOUT_MS` | `60000` | Timeout de cada llamada a `repository`. |
| `REPOSITORY_READ_BATCH_SIZE` / `REPOSITORY_WRITE_BATCH_SIZE` | — | `5000` / `1000` | Tamaño de los barridos y de las escrituras en lote. |
| `MCP_BATCH_SIZE` | — | `100` | Ítems por página de las herramientas MCP (tope de `repository`). |
| `RABBITMQ_URL`, `RABBITMQ_EXCHANGE`, `RABBITMQ_RECONNECT_MS` | compartidas | — | Conexión y reintentos de publicación. |
| `GEMINI_API_KEY`, `LLM_*` | `GEMINI_API_KEY`, `CLEANING_LLM_*` | — | Ver [proveedor-llm.md](proveedor-llm.md) para detalles sobre el proveedor de LLM. |
| `DEGRADED_RETRY_INTERVAL_S` | `CLEANING_DEGRADED_RETRY_INTERVAL_S` | `45` | Intervalo de reintento en `degraded`. |

---

## Referencias

- Ver [contrato-graphql.md](../../repository/docs/contrato-graphql.md) para detalles sobre `auditSummary` y `auditEntries` en `repository`.
- Ver [auditoria.md](../../../docs/specs/auditoria.md) para detalles sobre los requerimientos de la vista `/audit`.
