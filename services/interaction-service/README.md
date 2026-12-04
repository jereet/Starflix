# interaction-service

Recepción de valoraciones y reseñas de usuarios. No persiste datos: valida y publica en RabbitMQ.

## Stack

Go 1.23 con `net/http` (sin framework HTTP) y `github.com/rabbitmq/amqp091-go` como cliente AMQP. Se empaqueta con su propio `Dockerfile`.

## Responsabilidad

- Recibir `POST /internal/interactions`.
- Validar el rango del rating (1–5), el formato del comentario y los identificadores.
- Verificar la existencia de la película y del usuario contra `catalog-service`.
- Publicar en el exchange `starflix.events` con routing key `interaction.received` y publisher confirms.
- Responder `202 Accepted` con un `interactionId`.
- No escribir en MongoDB ni leer `system_state`: el bloqueo por estado (`423`) lo aplica el `api-gateway`.

## Endpoints internos

| Método | Ruta |
|---|---|
| POST | `/internal/interactions` |
| GET | `/health` |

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
| `userId` | string | Obligatorio. Formato `usr_XXXX`. |
| `movieId` | string | Obligatorio. ObjectId de 24 caracteres hexadecimales. |
| `rating` | entero | Obligatorio. Estrictamente entre 1 y 5; se rechazan strings, decimales y booleanos. |
| `comment` | string \| null | Opcional. Se aplica `trim`, máximo 2000 caracteres; vacío se normaliza a `null`. |

- Body máximo: 1 MiB.
- JSON estricto: se rechazan campos desconocidos y contenido extra.
- `createdAt`/`occurredAt` los genera el servicio; el cliente no los envía.

### Respuesta exitosa

`202 Accepted`:

```json
{ "interactionId": "int_01930b1e-..." }
```

### Errores

Forma uniforme: `{"error": {"code": "...", "message": "..."}}`.

| HTTP | `code` | Cuándo |
|---|---|---|
| 400 | `INVALID_BODY` | JSON malformado, campos desconocidos o body excedido. |
| 400 | `INVALID_RATING` | Rating ausente, no entero o fuera de 1–5. |
| 400 | `INVALID_COMMENT` | Comentario con formato inválido o mayor a 2000 caracteres. |
| 400 | `INVALID_USER_ID` | `userId` ausente o con formato inválido. |
| 400 | `INVALID_MOVIE_ID` | `movieId` ausente o con formato inválido. |
| 404 | `MOVIE_NOT_FOUND` | La película no existe en `catalog-service`. |
| 404 | `USER_NOT_FOUND` | El usuario no existe en `catalog-service`. |
| 503 | `CATALOG_UNAVAILABLE` | `catalog-service` no responde o devuelve error. |
| 503 | `QUEUE_UNAVAILABLE` | RabbitMQ no confirma la publicación o el mensaje es retornado. |

`423 SYSTEM_NOT_READY` no lo genera este servicio: lo devuelve el `api-gateway` cuando el catálogo aún no está curado.

## Validación contra catalog-service

- Película: `GET /internal/movies/{id}` → `200` si existe, `404` si no existe.
- Usuario: `GET /internal/users?q={userId}` y coincidencia exacta del identificador. El contrato actual del catálogo solo expone búsqueda; si se agrega `GET /internal/users/{id}`, se usa ese endpoint.
- Timeout o respuesta `5xx` del catálogo → `503 CATALOG_UNAVAILABLE`.

## Mensajería

- Exchange: `starflix.events` (topic, durable).
- Routing key: `interaction.received`.
- Cola: `interactions` (durable), consumida por `interaction-worker`.
- Mensajes persistentes (`delivery_mode=2`), publicación `mandatory` y publisher confirms.
- `messageId` = `interactionId`.
- Sobre JSON: `{version, type, occurredAt, payload}`.
- Si no se recibe confirmación o el mensaje es retornado, se responde `503 QUEUE_UNAVAILABLE` y no se devuelve `202`.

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

## Idempotencia

- Cada request genera un `interactionId` único que se usa como `messageId`.
- El `interaction-worker` hace `upsert` por `(user_id, movie_id)`, por lo que una reentrega del mensaje no duplica reseñas.
- La garantía de unicidad final depende del índice único `(user_id, movie_id)` en `reviews`.

## Configuración

| Variable | Default | Uso |
|---|---|---|
| `PORT` | `8000` | Puerto HTTP interno. |
| `RABBITMQ_URL` | — | URL AMQP, por ejemplo `amqp://starflix:starflix@rabbitmq:5672/`. |
| `CATALOG_SERVICE_URL` | — | Base URL de `catalog-service`, por ejemplo `http://catalog-service:8000`. |
| `CATALOG_TIMEOUT_MS` | `2000` | Timeout de las consultas al catálogo. |
| `PUBLISH_CONFIRM_TIMEOUT_MS` | `3000` | Timeout de espera del publisher confirm. |

## Salud

`GET /health`:

- `200`: `{"status":"ok","rabbitmq":"ok"}`
- `503`: `{"status":"degraded","rabbitmq":"disconnected"}`

El servidor HTTP arranca aunque RabbitMQ no esté disponible; la conexión AMQP se reintenta en segundo plano y `/health` refleja el estado.

## Redes y dependencias

- `backend_net`: habla con `api-gateway`, `catalog-service` y `rabbitmq`.
- No pertenece a `data_net` y no abre conexión a MongoDB.
- Depende de `catalog-service` para validar existencia y de `rabbitmq` para publicar.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/interaction-ingestion/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisiones D4 y D10.
- `docs/interactions.md` — contrato, topología y operación.
- `services/interaction-worker/README.md` — consumidor de la cola.
