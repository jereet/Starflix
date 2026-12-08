# Arquitectura de `interaction-service`

## 1. Rol

`interaction-service` recibe las valoraciones y reseñas de los usuarios, las valida y las publica en RabbitMQ para que `interaction-worker` las persista. También responde cuál es el voto vigente de un usuario sobre una película. No escribe datos: toda lectura pasa por `Repository` (`POST http://repository:8000/internal/graphql`) y nunca abre conexión a MongoDB.

El servicio expresa su propio estado operativo en sus respuestas: mientras la curación del catálogo no terminó responde `423 SYSTEM_NOT_READY`. Nadie le informa ese estado a otro servicio; el `api-gateway` solo retransmite la respuesta.

## 2. Componentes

| Paquete | Responsabilidad |
|---|---|
| `cmd/interaction-service` | Arranque, cableado de dependencias y apagado ordenado. |
| `internal/config` | Lectura y validación de variables de entorno. |
| `internal/httpapi` | Ruteo `net/http`, decodificación estricta, *gate* de readiness, mapeo de errores, `/health` y middlewares (request id, logging, recover). |
| `internal/interaction` | Casos de uso: `Submit` (valida, verifica usuario y película, publica) y `GetReview` (valida formato y consulta la reseña). Define las interfaces `ReferenceChecker`, `ReviewFinder` y `Publisher`. |
| `internal/repository` | Cliente GraphQL (`net/http`) hacia `Repository`: `user`/`movie` en una sola petición, `review(userId, movieId)` y `systemState { curation { status } }`. |
| `internal/readiness` | `Tracker` con un flag atómico `Ready()` que solo pasa de `false` a `true`. Interpreta `catalog.cleaned` y consulta `systemState` con backoff. |
| `internal/queue` | `Manager`: conexión AMQP de publicación con *publisher confirms* y reconexión. `CatalogListener`: suscripción a `catalog.cleaned` mediante una cola temporal, con su propia conexión y reconexión. |

## 3. Readiness

El servicio arranca **no listo** y se habilita, sin volver atrás, por cualquiera de estas dos vías:

1. **Evento `catalog.cleaned`** (arranque en frío). `CatalogListener` declara el exchange `starflix.events` (topic, durable) y una **cola temporal exclusiva**: nombre generado por el broker, no durable, `auto-delete` y `exclusive`, enlazada con la routing key `catalog.cleaned`. Habilita el servicio si recibe un sobre JSON `version: 1`, `type: "catalog.cleaned"` con `payload.status == "done"`; descarta cualquier otro mensaje. **No** consume la cola durable `catalog.cleaned`, que pertenece a `recommendation-service`.
2. **Fallback `systemState`** (arranque en caliente). Consulta `systemState { curation { status } }` en `Repository` y se habilita si el estado es `done`.

### Regla de orden

En cada conexión (y en cada reconexión) AMQP:

1. declarar el exchange y la cola temporal, enlazarla y **empezar a consumir**;
2. **después** leer `systemState`.

Así, un `catalog.cleaned` publicado entre ambos pasos queda en la cola temporal y no se pierde. Si `systemState` responde un estado distinto de `done` (`pending`, `running` o `degraded`), no se vuelve a consultar: el servicio espera el evento. Si la consulta falla, se reintenta con backoff exponencial (1 s a 30 s) mientras el servicio no esté listo y la conexión AMQP siga activa; tras una reconexión se vuelve a leer `systemState`.

Al quedar listo, `CatalogListener` cierra su suscripción: la cola temporal se elimina sola. La conexión de publicación (`Manager`) es independiente y usa la misma política de backoff.

Como la suscripción precede a la lectura de `systemState`, el servicio no se habilita mientras RabbitMQ no esté disponible; sin broker tampoco podría publicar interacciones.

## 4. Contrato HTTP

Errores con forma uniforme `{"error": {"code": "...", "message": "..."}}`. Toda respuesta incluye `X-Request-ID`.

### `POST /internal/interactions`

Request en snake_case con `Content-Type: application/json` (body máximo 1 MiB, JSON estricto sin campos desconocidos):

```json
{
  "user_id": "usr_0001",
  "movie_id": "507f1f77bcf86cd799439011",
  "rating": 4,
  "comment": "Muy buena película"
}
```

| Campo | Tipo | Regla |
|---|---|---|
| `user_id` | string | Obligatorio. Formato `usr_XXXX` (cuatro dígitos). Debe existir en `Repository` (`user(id)`). |
| `movie_id` | string | Obligatorio. ObjectId de 24 caracteres hexadecimales. Debe existir en `Repository` (`movie(id)`). |
| `rating` | entero | Obligatorio. Entre 1 y 5; se rechazan strings, decimales y booleanos. |
| `comment` | string \| null | Opcional. `trim`, máximo 2000 caracteres; vacío se normaliza a `null` en el evento. |

Respuesta `202 Accepted` (camelCase):

```json
{
  "interactionId": "int_01930b1e-...",
  "status": "queued",
  "movieId": "507f1f77bcf86cd799439011",
  "userId": "usr_0001",
  "rating": 4,
  "comment": "Muy buena película",
  "queuedAt": "2026-12-03T12:34:56Z"
}
```

`status` es siempre `queued`; `comment` es `""` si no se envió; `queuedAt` coincide con `occurredAt`/`created_at` del evento.

| HTTP | `code` | Cuándo |
|---|---|---|
| 423 | `SYSTEM_NOT_READY` | El servicio todavía no está listo. Incluye `Retry-After: 10`. Se evalúa antes que cualquier otra validación. |
| 400 | `INVALID_BODY` | JSON malformado, campos desconocidos, body excedido o `Content-Type` distinto de `application/json`. |
| 400 | `INVALID_USER_ID` | `user_id` ausente o con formato inválido. |
| 400 | `INVALID_MOVIE_ID` | `movie_id` ausente o con formato inválido. |
| 400 | `INVALID_RATING` | Rating ausente, no entero o fuera de 1–5. |
| 400 | `INVALID_COMMENT` | Comentario con tipo inválido o mayor a 2000 caracteres. |
| 400 | `USER_NOT_FOUND` | `user(id)` devuelve `null` (por ejemplo, `usr_0000` o `usr_2001`). |
| 404 | `MOVIE_NOT_FOUND` | `movie(id)` devuelve `null`. |
| 503 | `REPOSITORY_UNAVAILABLE` | `Repository` no responde, excede `REPOSITORY_TIMEOUT_MS`, devuelve HTTP no 2xx o errores GraphQL. |
| 503 | `QUEUE_UNAVAILABLE` | RabbitMQ no confirma la publicación o el mensaje es retornado. |

**Películas en cuarentena:** `movie(id)` de `Repository` solo lee la colección `movies`. La curación mueve los duplicados y demás películas en cuarentena a `movies_quarantine`, por lo que `movie(id)` devuelve `null` y el voto se rechaza con `404 MOVIE_NOT_FOUND`.

La existencia de usuario y película se verifica en una única petición GraphQL:

```graphql
query InteractionReferences($userId: ID!, $movieId: ID!) {
  user(id: $userId) { id }
  movie(id: $movieId) { id }
}
```

### `GET /internal/interactions?movieId=...&userId=...`

Devuelve el voto vigente del usuario sobre la película. Solo valida el **formato** de ambos identificadores (sin I/O); no verifica que la película o el usuario existan.

Respuesta `200 OK` con la reseña o `null`:

```json
{
  "review": {
    "id": "6650f1f77bcf86cd79943901",
    "movieId": "507f1f77bcf86cd799439011",
    "userId": "usr_0001",
    "userName": "Ana",
    "rating": 4,
    "comment": "Muy buena película",
    "date": "2026-12-03T12:34:56Z",
    "source": "user"
  }
}
```

```json
{ "review": null }
```

La forma de `review` coincide con la de las reseñas de `catalog-service` (`GET /internal/movies/{id}/reviews`) y con el tipo `Review` del frontend. `userName`, `rating`, `date` y `source` pueden ser `null`; `comment` es siempre string (`""` si no hay comentario). No se expone `userEmail`.

| HTTP | `code` | Cuándo |
|---|---|---|
| 423 | `SYSTEM_NOT_READY` | El servicio todavía no está listo. Incluye `Retry-After: 10`. |
| 400 | `INVALID_USER_ID` | `userId` ausente, distinto de `usr_XXXX` o fuera de `usr_0001..usr_2000` (el rango es parte del formato de identidad del contrato). |
| 400 | `INVALID_MOVIE_ID` | `movieId` ausente o distinto de un ObjectId de 24 caracteres hexadecimales. |
| 503 | `REPOSITORY_UNAVAILABLE` | Falla de `Repository`. |

Consulta usada:

```graphql
query InteractionReview($userId: ID!, $movieId: ID!) {
  review(userId: $userId, movieId: $movieId) {
    id movieId userId userName rating comment date source
  }
}
```

### `GET /health`

| Estado | Cuerpo |
|---|---|
| `200` | `{"status":"ok","rabbitmq":"ok","ready":true}` (o `"ready":false` mientras no esté listo) |
| `503` | `{"status":"degraded","rabbitmq":"disconnected","ready":false}` |

El código HTTP refleja solo la salud del proceso (conexión AMQP de publicación); `ready` informa la habilitación de interacciones sin degradar el `200`.

Cualquier otro método sobre `/internal/interactions` responde `405 METHOD_NOT_ALLOWED` con `Allow: GET, POST`.

## 5. Mensajería

- Publicación: exchange `starflix.events`, routing key `interaction.created`, mensajes persistentes, `mandatory`, *publisher confirms*, `messageId = interactionId`. El servicio solo declara el exchange; la cola durable `interactions` la declara `interaction-worker`. Mientras no exista, el mensaje es retornado y se responde `503 QUEUE_UNAVAILABLE`.
- Suscripción: cola temporal exclusiva enlazada a `catalog.cleaned` (ver sección 3), con `auto-ack`.

Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre el sobre JSON, los payloads y la topología de RabbitMQ.

## 6. Configuración

| Variable | Default | Variable en `.env` | Uso |
|---|---|---|---|
| `PORT` | `8000` | — (el compose la fija en `3003`) | Puerto HTTP interno. |
| `RABBITMQ_URL` | — (requerida) | `RABBITMQ_DEFAULT_USER`, `RABBITMQ_DEFAULT_PASS` (componen la URL) | URL AMQP, por ejemplo `amqp://starflix:starflix@rabbitmq:5672/`. |
| `REPOSITORY_URL` | — (requerida) | — (fija en el compose) | URL base de `Repository`, por ejemplo `http://repository:8000`; el cliente agrega `/internal/graphql`. |
| `REPOSITORY_TIMEOUT_MS` | `2000` | `INTERACTION_REPOSITORY_TIMEOUT_MS` | Timeout de cada consulta a `Repository`. |
| `PUBLISH_CONFIRM_TIMEOUT_MS` | `3000` | `INTERACTION_PUBLISH_CONFIRM_TIMEOUT_MS` | Timeout de espera del publisher confirm. |
| `SHUTDOWN_TIMEOUT_MS` | `10000` | `INTERACTION_SHUTDOWN_TIMEOUT_MS` | Tiempo máximo de apagado ordenado. |
| `LOG_LEVEL` | `info` | `INTERACTION_LOG_LEVEL` | `debug`, `info`, `warn` o `error`. |

El default de `PORT` (`8000`) aplica a la ejecución local; en `docker-compose.yml` el servicio escucha en `3003`.

Una configuración inválida impide el arranque. Una dependencia caída no detiene el servidor HTTP: las conexiones AMQP se reintentan en segundo plano y las fallas de `Repository` se informan con `503`.

## 7. Pruebas

```bash
cd services/interaction-service
gofmt -l .
go vet ./...
go test ./...
```

- `internal/readiness`: transición única, validación del evento, fallback `systemState` con reintentos y cancelación.
- `internal/repository`: cliente GraphQL contra `httptest` (consultas, variables, `null`, errores HTTP/GraphQL, timeout).
- `internal/httpapi`: `POST` y `GET` con `423` + `Retry-After`, errores `400`/`404`/`503` y `/health`.
- `internal/queue`: los tests de integración se omiten si `RABBITMQ_URL` no está definida. `TestCatalogListenerIntegration` verifica la regla de orden publicando `catalog.cleaned` desde la propia lectura de `systemState`.

```bash
RABBITMQ_URL=amqp://starflix:starflix@localhost:5672/ go test ./internal/queue -v
```
