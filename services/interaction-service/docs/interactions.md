# Flujo de interacciones

> Documento de contrato y operación. La implementación se desarrolla en las tareas T20–T27 de `openspec/changes/build-starflix-platform/tasks.md`.

## Propósito

Describir el camino completo de una valoración con reseña: desde el formulario del frontend hasta la persistencia en MongoDB y el refresco incremental de recomendaciones. El diseño separa la recepción rápida (`interaction-service`) de la persistencia desacoplada (`interaction-worker`) para absorber ráfagas sin bloquear al usuario.

## Componentes

| Componente | Rol en el flujo |
|---|---|
| `frontend` | Envía rating y comentario en una sola acción a `POST /api/interactions`. |
| `api-gateway` | Valida el borde, aplica `423` si el catálogo no está curado y reenvía a `interaction-service`. |
| `interaction-service` | Valida, verifica la película en catálogo, valida el usuario localmente y publica `interaction.received`. No persiste. |
| `catalog-service` | Responde si la película existe. |
| `rabbitmq` | Exchange `starflix.events`, cola `interactions` y cola `recommendation.refresh`. |
| `interaction-worker` | Consume `interaction.received`, hace `upsert` en `reviews` y publica `interaction.created`. |
| `recommendation-service` | Consume `interaction.created` y refresca en segundo plano los usuarios y la película afectados. |
| `mongodb` | Colección `reviews`, escrita únicamente por `interaction-worker`. |

## Diagrama de flujo

```text
Frontend
  │  POST /api/interactions  (camelCase)
  ▼
API Gateway ── 423 SYSTEM_NOT_READY si el catálogo no está curado
  │  POST /internal/interactions
  ▼
Interaction Service
  ├─ valida userId localmente (usr_0001–usr_2000)
  ├─ GET /internal/movies/{id} ─────────► Catalog Service
  │
  │  publish interaction.received (publisher confirms)
  ▼
RabbitMQ · starflix.events
  └─ cola interactions
       │
       ▼
Interaction Worker
  ├─ upsert reviews por (user_id, movie_id) ──► MongoDB
  └─ publish interaction.created
       │
       ▼
RabbitMQ · starflix.events
  └─ cola recommendation.refresh
       │
       ▼
Recommendation Service (refresco incremental)
```

## Contrato HTTP

### Request

`POST /internal/interactions` con `Content-Type: application/json`:

```json
{
  "userId": "usr_0001",
  "movieId": "507f1f77bcf86cd799439011",
  "rating": 4,
  "comment": "Muy buena película"
}
```

| Campo | Tipo | Regla |
|---|---|---|
| `userId` | string | Obligatorio. Formato `usr_XXXX` con cuatro dígitos. Debe estar entre `usr_0001` y `usr_2000`. |
| `movieId` | string | Obligatorio. ObjectId de 24 caracteres hexadecimales. |
| `rating` | entero | Obligatorio. Estrictamente entre 1 y 5; se rechazan strings, decimales y booleanos. |
| `comment` | string \| null | Opcional. `trim`, máximo 2000 caracteres; vacío se normaliza a `null`. |

- Body máximo: 1 MiB.
- JSON estricto: se rechazan campos desconocidos y contenido extra.
- `Content-Type` debe ser `application/json`.
- `createdAt`/`occurredAt` los genera el servicio; el cliente no los envía.
- El comentario es opcional: se acepta una interacción solo con rating.
- La existencia del usuario se valida localmente mientras `catalog-service` no exponga un contrato estable de consulta.

### Respuesta exitosa

`202 Accepted`:

```json
{ "interactionId": "int_01930b1e-..." }
```

La confirmación indica que el mensaje fue aceptado por RabbitMQ, no que la reseña ya esté persistida. La reseña aparecerá en el catálogo cuando el worker complete el `upsert`.

### Errores

Forma uniforme: `{"error": {"code": "...", "message": "..."}}`.

| HTTP | `code` | Cuándo |
|---|---|---|
| 400 | `INVALID_BODY` | JSON malformado, campos desconocidos, body excedido o `Content-Type` inválido. |
| 400 | `INVALID_RATING` | Rating ausente, no entero o fuera de 1–5. |
| 400 | `INVALID_COMMENT` | Comentario con tipo inválido o mayor a 2000 caracteres. |
| 400 | `INVALID_USER_ID` | `userId` ausente o con formato inválido. |
| 400 | `INVALID_MOVIE_ID` | `movieId` ausente o con formato inválido. |
| 404 | `MOVIE_NOT_FOUND` | La película no existe en `catalog-service`. |
| 404 | `USER_NOT_FOUND` | El usuario tiene formato válido pero está fuera de `usr_0001`–`usr_2000`. |
| 423 | `SYSTEM_NOT_READY` | El catálogo aún no está curado; lo devuelve el gateway. |
| 503 | `CATALOG_UNAVAILABLE` | `catalog-service` no responde o devuelve error. |
| 503 | `QUEUE_UNAVAILABLE` | RabbitMQ no confirma la publicación o el mensaje es retornado. |

## Topología RabbitMQ

Exchange `starflix.events` (topic, durable) y colas durables:

| Exchange | Routing key | Cola | Publica | Consume | Uso |
|---|---|---|---|---|---|
| `starflix.events` | `interaction.received` | `interactions` | `interaction-service` | `interaction-worker` | Ingesta de una interacción validada. |
| `starflix.events` | `interaction.created` | `recommendation.refresh` | `interaction-worker` | `recommendation-service` | Refresco incremental tras persistir. |
| DLX de `interactions` | — | `interactions.dlq` | RabbitMQ | Operación | Mensajes que agotaron reintentos. |

El `type` del sobre coincide con la routing key de cada evento. `catalog.cleaned`, `recommendations.ready` y `state.changed` pertenecen al ciclo de vida y no forman parte de este flujo.

## Mensajes

### Propiedades

- Persistente: `delivery_mode=2`.
- `messageId` = `interaction_id` para idempotencia.
- `Content-Type: application/json`.
- Publicación `mandatory` y publisher confirms.
- Sobre: `{version, type, occurredAt, payload}`.

### `interaction.received`

```json
{
  "version": 1,
  "type": "interaction.received",
  "occurredAt": "2026-12-03T12:34:56Z",
  "payload": {
    "interaction_id": "int_01930b1e-...",
    "user_id": "usr_0001",
    "movie_id": "507f1f77bcf86cd799439011",
    "rating": 4,
    "comment": "Muy buena película",
    "created_at": "2026-12-03T12:34:56Z"
  }
}
```

### `interaction.created`

Lo emite `interaction-worker` una sola vez por interacción persistida. Payload mínimo esperado:

```json
{
  "version": 1,
  "type": "interaction.created",
  "occurredAt": "2026-12-03T12:34:57Z",
  "payload": {
    "interaction_id": "int_01930b1e-...",
    "review_id": "<ObjectId>",
    "user_id": "usr_0001",
    "movie_id": "507f1f77bcf86cd799439011",
    "rating": 4,
    "persisted_at": "2026-12-03T12:34:57Z"
  }
}
```

El contrato definitivo de este evento se fija en la tarea T23.

## Idempotencia y duplicados

- Cada request genera un `interactionId` único que se usa como `messageId`.
- El worker hace `upsert` por `(user_id, movie_id)`: si el usuario vuelve a calificar la misma película, actualiza el voto existente en lugar de crear otro.
- El índice único `(user_id, movie_id)` en `reviews` garantiza la unicidad ante reentregas.
- Reprocesar un mensaje ya persistido no cambia el resultado final ni genera duplicados.
- Los fallos transitorios se reintentan con backoff; al agotar intentos el mensaje pasa a `interactions.dlq` y el resto de la cola sigue procesándose.

## Estado del sistema

- Mientras la curación no terminó, el `api-gateway` responde `423 SYSTEM_NOT_READY` y no reenvía la interacción.
- `interaction-service` no lee `system_state` ni accede a MongoDB; el bloqueo por estado es responsabilidad del gateway.
- Al pasar a `ready`, el frontend habilita el formulario sin recargar la página.

## Configuración

| Variable | Default | Servicio | Uso |
|---|---|---|---|
| `PORT` | `8000` | `interaction-service` | Puerto HTTP interno. |
| `RABBITMQ_URL` | — | `interaction-service`, `interaction-worker` | URL AMQP. |
| `CATALOG_SERVICE_URL` | — | `interaction-service` | Base URL de `catalog-service`. |
| `CATALOG_TIMEOUT_MS` | `2000` | `interaction-service` | Timeout de consultas al catálogo. |
| `PUBLISH_CONFIRM_TIMEOUT_MS` | `3000` | `interaction-service` | Timeout del publisher confirm. |

## Operación e inspección

```bash
# Logs del flujo
docker compose logs -f interaction-service interaction-worker

# Colas y cantidad de mensajes
docker compose exec rabbitmq rabbitmqctl list_queues name messages messages_ready messages_unacknowledged consumers

# Bindings del exchange
docker compose exec rabbitmq rabbitmqctl list_bindings source_name destination_name routing_key

# Exchange declarado
docker compose exec rabbitmq rabbitmqctl list_exchanges name type durable
```

Prueba a través del gateway (el puerto es el publicado por el frontend):

```bash
curl -i -X POST "http://localhost:<PUERTO_FRONTEND>/api/interactions" \
  -H "Content-Type: application/json" \
  -d '{"userId":"usr_0001","movieId":"<OBJECT_ID>","rating":4,"comment":"Muy buena"}'
```

Prueba directa al servicio interno, sin publicar puertos:

```bash
docker run --rm --network backend_net curlimages/curl \
  -i -X POST http://interaction-service:8000/internal/interactions \
  -H "Content-Type: application/json" \
  -d '{"userId":"usr_0001","movieId":"<OBJECT_ID>","rating":4,"comment":"Muy buena"}'
```

## Fallas y comportamiento esperado

| Situación | Respuesta |
|---|---|
| Rating fuera de 1–5 | `400 INVALID_RATING`, sin publicar. |
| Película inexistente | `404 MOVIE_NOT_FOUND`, sin publicar. |
| Usuario fuera de `usr_0001`–`usr_2000` | `404 USER_NOT_FOUND`, sin publicar. |
| Catálogo caído o timeout | `503 CATALOG_UNAVAILABLE`, sin publicar. |
| RabbitMQ caído o sin confirmación | `503 QUEUE_UNAVAILABLE`, sin `202`. |
| Worker no puede escribir en MongoDB | Reintentos con backoff; luego `interactions.dlq`. |
| Sistema no curado | `423 SYSTEM_NOT_READY` en el gateway. |

## Coordinación pendiente

- **catalog-service**: definir la consulta de usuarios. Mientras tanto, `interaction-service` valida `usr_0001`–`usr_2000` con un directorio local detrás de una interfaz; cuando exista `GET /internal/users/{id}` se reemplaza solo esa implementación.
- **interaction-worker**: confirmar el payload definitivo de `interaction.created` en T23.
- **api-gateway**: mantener el `423` y reenviar el body camelCase sin transformarlo.

## Referencias

- `services/interaction-service/README.md`
- `services/interaction-worker/README.md`
- `openspec/changes/build-starflix-platform/specs/interaction-ingestion/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisiones D4 y D10.
- `openspec/changes/build-starflix-platform/tasks.md` — tareas T20–T27.
