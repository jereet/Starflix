# interaction-service

Recepción de valoraciones y reseñas de usuarios y consulta del voto vigente de un usuario sobre una película. No persiste datos: valida contra `Repository`, publica en RabbitMQ y responde `423 SYSTEM_NOT_READY` mientras la curación del catálogo no terminó.

## Stack

Go 1.23 con `net/http` (sin framework HTTP) y `github.com/rabbitmq/amqp091-go` como cliente AMQP. Se empaqueta con su propio `Dockerfile`.

## Responsabilidad

- `POST /internal/interactions`: valida rating, comentario e identificadores; verifica en `Repository` que existan el usuario y la película (una película en cuarentena no existe); publica `interaction.created` en `starflix.events` con publisher confirms y responde `202 Accepted`.
- `GET /internal/interactions?movieId&userId`: valida solo el formato de los identificadores y devuelve `{"review": <Review> | null}` leyendo `review(userId, movieId)` en `Repository`.
- Readiness propia: se habilita al recibir `catalog.cleaned` por una cola temporal exclusiva o, en arranque en caliente, al leer `systemState.curation.status == "done"` en `Repository`. Mientras no esté listo, ambos endpoints responden `423 SYSTEM_NOT_READY` con `Retry-After: 10`.
- `GET /health`: salud del proceso (conexión AMQP) más el flag `ready`.

## Configuración

| Variable | Default | Variable en `.env` |
|---|---|---|
| `PORT` | `8000` | — (el compose la fija en `3003`) |
| `RABBITMQ_URL` | — (requerida) | `RABBITMQ_DEFAULT_USER`, `RABBITMQ_DEFAULT_PASS` (componen la URL) |
| `REPOSITORY_URL` | — (requerida), por ejemplo `http://repository:8000` | — (fija en el compose) |
| `REPOSITORY_TIMEOUT_MS` | `2000` | `INTERACTION_REPOSITORY_TIMEOUT_MS` |
| `PUBLISH_CONFIRM_TIMEOUT_MS` | `3000` | `INTERACTION_PUBLISH_CONFIRM_TIMEOUT_MS` |
| `SHUTDOWN_TIMEOUT_MS` | `10000` | `INTERACTION_SHUTDOWN_TIMEOUT_MS` |
| `LOG_LEVEL` | `info` | `INTERACTION_LOG_LEVEL` |

El default de `PORT` (`8000`) aplica a la ejecución local; en `docker-compose.yml` el servicio escucha en `3003`.

## Desarrollo

```bash
cd services/interaction-service

gofmt -l .
go vet ./...
go test ./...

# Ejecución local
RABBITMQ_URL=amqp://starflix:starflix@localhost:5672/ \
REPOSITORY_URL=http://localhost:8000 \
go run ./cmd/interaction-service
```

Los tests de integración de RabbitMQ se omiten si `RABBITMQ_URL` no está definida.

## Redes y dependencias

- `backend_net`: habla con `api-gateway`, `repository` y `rabbitmq`.
- No pertenece a `data_net` y no abre conexión a MongoDB.

## Documentación

- Ver [docs/arquitectura.md](docs/arquitectura.md) para detalles sobre componentes, readiness (`catalog.cleaned` + fallback `systemState` y la regla de orden), contrato HTTP de `GET`/`POST`, mensajería, configuración y pruebas.
- Ver [contratos.md](../../docs/arquitectura/contratos.md) para detalles sobre el contrato de eventos, la topología de RabbitMQ y los payloads.
- Ver [interacciones.md](../../docs/specs/interacciones.md) para detalles sobre los requerimientos de ingesta de interacciones.
- Ver [componentes.md](../../docs/arquitectura/componentes.md) para detalles sobre el rol de `Interaction Service` e `Interaction Worker`.
- Ver [interaction-worker](../interaction-worker/README.md) para detalles sobre el consumidor de la cola.
