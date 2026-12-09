# Arquitectura de `interaction-worker`

Documento específico del microservicio.

Ver [README.md](../../../docs/README.md) para detalles sobre la visión general del sistema.

## Rol

`interaction-worker` es el consumidor independiente de la ingesta asincrónica de interacciones. Recibe mensajes `interaction.created` desde la cola durable `interactions` y persiste cada reseña a través de `Repository`. No publica eventos, no accede a MongoDB y no expone API de negocio.

## Stack

Go 1.23 con `net/http` (sin framework HTTP) y `github.com/rabbitmq/amqp091-go` como cliente AMQP. Se empaqueta con su propio `Dockerfile`.

## Componentes internos

| Paquete | Responsabilidad |
|---|---|
| `cmd/interaction-worker` | Carga de configuración, arranque del consumidor y del servidor HTTP, apagado ordenado. |
| `internal/config` | Lectura y validación de variables de entorno. |
| `internal/consumer` | Conexión AMQP, topología, pool de consumidores, `ack`/`nack` y backoff. |
| `internal/event` | Decodificación y validación del sobre versionado y su payload. |
| `internal/repository` | Cliente GraphQL sobre `net/http` para `upsertReview`. |
| `internal/httpapi` | Endpoint `GET /health`. |
| `internal/logging` | Logger estructurado JSON (`slog`). |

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

## Ciclo de consumo

1. `Manager.Run` mantiene una conexión AMQP con reconexión en segundo plano.
2. Al conectar declara exchange, cola y binding, configura `Qos` y comienza a consumir con `autoAck=false`.
3. `CONCURRENCY` goroutines leen entregas del mismo canal y procesan cada mensaje.
4. Cada mensaje se decodifica y valida con `event.Decode`.
5. Se invoca `repository.Client.UpsertReview`.
6. Según el resultado se confirma, se reencola tras el backoff o se descarta con log.
7. Ante pérdida de conexión, el canal se cierra; los mensajes no confirmados son reencolados por el broker y el ciclo de reconexión se reinicia.

## Clasificación de errores

El cliente de `Repository` distingue fallas transitorias de permanentes:

- **Transitorias:** error de red, timeout, HTTP `408`/`425`/`429`, HTTP `5xx`, `DATABASE_UNAVAILABLE`, `CONFLICT` y errores GraphQL sin código conocido.
- **Permanentes:** HTTP `4xx` restantes, `BAD_USER_INPUT` y `NOT_FOUND`.

Los mensajes con sobre/payload inválido también se consideran permanentes. Las fallas transitorias nunca se confirman: se duerme el backoff y se ejecuta `nack(requeue=true)`. Las permanentes se confirman para no bloquear la cola con un mensaje irrecuperable.

| Condición | Clasificación | Acción |
|---|---|---|
| Persistencia exitosa | — | `ack` |
| JSON inválido, sobre/payload inválido | Permanente | Log de error + `ack` |
| `BAD_USER_INPUT`, `NOT_FOUND` | Permanente | Log de error + `ack` |
| Error de red, timeout, HTTP 5xx, `408`, `429`, `425` | Transitoria | Backoff + `nack(requeue=true)` |
| `DATABASE_UNAVAILABLE`, `CONFLICT`, error GraphQL desconocido | Transitoria | Backoff + `nack(requeue=true)` |
| Cancelación por apagado | — | Sin `ack`; el broker reencola al cerrar el canal |

La cola no tiene *dead-letter exchange* ni cola de descarte: los mensajes con fallas transitorias se reencolan hasta persistirse, y los inválidos o rechazados de forma permanente se descartan con `ack` y un log de error para evitar un bucle de envenenamiento.

## Backoff

- Exponencial por `interaction_id`: `RETRY_INITIAL_MS`, duplicación sucesiva y tope en `RETRY_MAX_MS`.
- El contador se mantiene en memoria y se elimina al persistir o descartar el mensaje.
- Una reentrega tras un reinicio del Worker comienza nuevamente desde el backoff inicial.
- La reconexión AMQP usa su propio backoff fijo de 1 s a 30 s, independiente del backoff de mensajes.

## Idempotencia

La garantía proviene de `Repository`: `upsertReview` hace `find_one_and_update` con filtro `(user_id, movie_id)` y `upsert=true`. Reentregas, reintentos y votos sucesivos del mismo usuario sobre la misma película convergen en un único documento vigente. El índice único `(user_id, movie_id)` de la colección `reviews` respalda la garantía a nivel de base.

## Concurrencia y orden

- El pool procesa mensajes en paralelo; no se garantiza orden entre interacciones distintas.
- El orden no es relevante porque cada reseña se identifica por `(user_id, movie_id)` y la última escritura confirmada define el estado vigente.
- `Ack` y `Nack` de `amqp091-go` están serializados internamente por el canal, por lo que varios consumidores pueden confirmar de forma segura.

## Apagado ordenado

Ante `SIGINT`/`SIGTERM`:

1. Se apaga el servidor HTTP con el timeout configurado.
2. Se cancela el contexto del consumidor.
3. Se cierra el canal AMQP, lo que reencola los mensajes en vuelo.
4. Se espera a que finalicen las goroutines consumidoras.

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

## Observabilidad

- Logs JSON con `interaction_id`, `message_id`, `user_id`, `movie_id`, intento y demora de reintento.
- `/health` refleja únicamente el estado de la conexión AMQP; una caída de `Repository` mantiene el consumidor activo y los reintentos en curso.

## Redes y dependencias

- `backend_net`: habla con `rabbitmq` y `repository`.
- No pertenece a `data_net` y no abre conexión a MongoDB.

## Verificación

- Tests unitarios de configuración, decodificación/validación de eventos, clasificación del cliente GraphQL y lógica de `ack`/`nack` con dobles de prueba.
- Test de integración de topología contra RabbitMQ real, omitido si `RABBITMQ_URL` no está definida.

## Desarrollo local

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

## Referencias

- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre la topología RabbitMQ y el payload `interaction.created`.
- Ver [interacciones.md](../../../docs/specs/interacciones.md) para detalles sobre los requerimientos verificables de ingesta.
