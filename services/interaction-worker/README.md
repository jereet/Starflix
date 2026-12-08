# interaction-worker

Worker asincrónico que consume interacciones desde RabbitMQ y las persiste de forma idempotente a través de `Repository`.

## Stack

Go 1.23 con `net/http` (sin framework HTTP) y `github.com/rabbitmq/amqp091-go` como cliente AMQP. Se empaqueta con su propio `Dockerfile`.

## Responsabilidad

- Consumir la cola durable `interactions` del exchange `starflix.events` con routing key `interaction.created`.
- Validar el sobre versionado y el payload de cada mensaje.
- Persistir la reseña mediante la mutation `upsertReview` de `Repository`, sin acceder nunca a MongoDB.
- Confirmar el procesamiento con `ack` manual únicamente cuando la persistencia finaliza.
- Reintentar con backoff ante fallas transitorias, sin perder el mensaje.
- Exponer `GET /health` con el estado de la conexión AMQP.

## Flujo

```text
interaction-service
        │  publish interaction.created
        ▼
starflix.events (topic) ──► interactions (durable)
                                    │
                                    ▼
                            interaction-worker
                                    │  POST /internal/graphql (upsertReview)
                                    ▼
                                repository ──► MongoDB (reviews)
```

La cola no tiene *dead-letter exchange* ni cola de descarte: los mensajes transitoriamente fallidos se reencolan hasta persistirse. Los mensajes inválidos o rechazados de forma permanente se descartan con `ack` y un log de error para evitar un bucle infinito de envenenamiento.

## Topología RabbitMQ

El Worker declara la topología completa de forma idempotente al conectar:

| Recurso | Valor | Parámetros |
|---|---|---|
| Exchange | `starflix.events` | `topic`, durable |
| Cola | `interactions` | durable, no exclusiva, sin auto-delete |
| Binding | `interaction.created` | entre `starflix.events` e `interactions` |

El `interaction-service` publica con `mandatory` y publisher confirms; el Worker es el único responsable de declarar y enlazar la cola.

### Mensaje consumido

```json
{
  "version": 1,
  "type": "interaction.created",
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

Validaciones aplicadas antes de persistir:

- `version` debe ser `1` y `type` debe ser `interaction.created`.
- `occurredAt` y `created_at` deben ser ISO-8601 (`RFC 3339`).
- `interaction_id` no vacío.
- `user_id` con formato `usr_XXXX` y sufijo numérico entre `0001` y `2000`.
- `movie_id` con formato ObjectId de 24 caracteres hexadecimales.
- `rating` entero entre 1 y 5.
- `comment` opcional, con `trim`, máximo 2000 caracteres.
- Cuerpo máximo de 1 MiB.

## Persistencia en Repository

El Worker envía `POST /internal/graphql` con la mutation:

```graphql
mutation PersistInteraction($input: UpsertReviewInput!) {
  upsertReview(input: $input) {
    id
    movieId
    userId
    rating
    comment
  }
}
```

El input se construye con `movieId`, `userId`, `rating` y `comment`. `userName` y `userEmail` se omiten para que `Repository` los resuelva desde la colección `users`.

### Idempotencia

- `Repository` resuelve la escritura con `upsert` por `(user_id, movie_id)`.
- Una reentrega del mismo mensaje actualiza la reseña vigente en lugar de duplicarla.
- El Worker no mantiene estado de deduplicación propio: el último mensaje procesado define la reseña vigente.

## Manejo de errores y reintentos

| Condición | Clasificación | Acción |
|---|---|---|
| Persistencia exitosa | — | `ack` |
| JSON inválido, sobre/payload inválido | Permanente | Log de error + `ack` |
| `BAD_USER_INPUT`, `NOT_FOUND` | Permanente | Log de error + `ack` |
| Error de red, timeout, HTTP 5xx, `408`, `429`, `425` | Transitoria | Backoff + `nack(requeue=true)` |
| `DATABASE_UNAVAILABLE`, `CONFLICT`, error GraphQL desconocido | Transitoria | Backoff + `nack(requeue=true)` |
| Cancelación por apagado | — | Sin `ack`; el broker reencola al cerrar el canal |

El backoff es exponencial por interacción: parte en `RETRY_INITIAL_MS`, duplica en cada entrega fallida y se limita a `RETRY_MAX_MS`. El contador vive en memoria y se reinicia cuando la persistencia tiene éxito o el mensaje se descarta.

## Concurrencia

- `CONCURRENCY` goroutines consumen desde el mismo canal AMQP.
- `PREFETCH` limita los mensajes no confirmados entregados por el broker.
- Cada mensaje se confirma individualmente con `ack` manual o se reencola con `nack`.
- Al recibir `SIGINT`/`SIGTERM` se cancelan los procesamientos en curso y se cierra el canal; los mensajes no confirmados vuelven a la cola.

## Endpoints

| Método | Ruta | Respuesta |
|---|---|---|
| GET | `/health` | `200 {"status":"ok","rabbitmq":"ok"}` si el consumidor está activo |
| GET | `/health` | `503 {"status":"degraded","rabbitmq":"disconnected"}` si no hay conexión AMQP |

## Configuración

| Variable | Default | Variable en `.env` | Uso |
|---|---|---|---|
| `PORT` | `8000` | — (el compose la fija en `8000`) | Puerto HTTP interno para `/health`. |
| `RABBITMQ_URL` | — | `RABBITMQ_DEFAULT_USER`, `RABBITMQ_DEFAULT_PASS` (componen la URL) | URL AMQP, por ejemplo `amqp://starflix:starflix@rabbitmq:5672/`. Obligatoria. |
| `REPOSITORY_URL` | — | — (fija en el compose) | Base URL de `Repository`, por ejemplo `http://repository:8000`. Obligatoria. |
| `REPOSITORY_TIMEOUT_MS` | `5000` | `INTERACTION_WORKER_REPOSITORY_TIMEOUT_MS` | Timeout de cada llamada GraphQL. |
| `CONCURRENCY` | `4` | `INTERACTION_WORKER_CONCURRENCY` | Goroutines consumidoras (1–64). |
| `PREFETCH` | `CONCURRENCY` | `INTERACTION_WORKER_PREFETCH` | Mensajes no confirmados por canal (1–1000). |
| `RETRY_INITIAL_MS` | `1000` | `INTERACTION_WORKER_RETRY_INITIAL_MS` | Backoff inicial ante fallas transitorias. |
| `RETRY_MAX_MS` | `30000` | `INTERACTION_WORKER_RETRY_MAX_MS` | Backoff máximo. |
| `SHUTDOWN_TIMEOUT_MS` | `10000` | `INTERACTION_WORKER_SHUTDOWN_TIMEOUT_MS` | Tiempo máximo de apagado ordenado del servidor HTTP. |
| `LOG_LEVEL` | `info` | `INTERACTION_WORKER_LOG_LEVEL` | Nivel de logging: `debug`, `info`, `warn` o `error`. |

Una configuración inválida impide el arranque. Una dependencia caída deja el Worker degradado y reintentando en segundo plano, sin finalizar el proceso.

## Desarrollo

### Estructura

```text
interaction-worker/
├── cmd/interaction-worker/main.go
├── internal/
│   ├── config/
│   ├── consumer/
│   ├── event/
│   ├── httpapi/
│   ├── logging/
│   └── repository/
├── docs/
├── Dockerfile
├── go.mod
└── go.sum
```

### Comandos

```bash
cd services/interaction-worker

gofmt -l .
go vet ./...
go test ./...

# Ejecución local
RABBITMQ_URL=amqp://starflix:starflix@localhost:5672/ \
REPOSITORY_URL=http://localhost:8000 \
go run ./cmd/interaction-worker
```

El test de integración de topología se omite si `RABBITMQ_URL` no está definida. Para ejecutarlo:

```bash
RABBITMQ_URL=amqp://starflix:starflix@localhost:5672/ go test ./internal/consumer -run TestTopologyIntegration -v
```

### Docker

```bash
docker build -t interaction-worker:test services/interaction-worker
docker compose up -d rabbitmq repository interaction-worker
```

## Redes y dependencias

- `backend_net`: habla con `rabbitmq` y `repository`.
- No pertenece a `data_net` y no abre conexión a MongoDB.

## Documentación relacionada

- Ver [arquitectura.md](docs/arquitectura.md) para detalles sobre la arquitectura interna, el ciclo de consumo y las decisiones de resiliencia.
- Ver [contratos.md](../../docs/arquitectura/contratos.md) para detalles sobre el contrato de eventos, la topología de RabbitMQ y la semántica de ingesta asincrónica.
- Ver [interacciones.md](../../docs/specs/interacciones.md) para detalles sobre los requerimientos verificables de ingesta.
- Ver [interaction-service](../interaction-service/README.md) para detalles sobre el productor de la cola.
