# interaction-worker

Worker asincrónico en Go que consume las interacciones de la cola durable `interactions` (exchange `starflix.events`, routing key `interaction.created`) y persiste cada reseña de forma idempotente con la mutation `upsertReview` de `Repository`, sin acceder a MongoDB. Confirma con `ack` manual solo al persistir, reintenta con backoff las fallas transitorias y expone `GET /health` con el estado de la conexión AMQP.

## Comandos

```bash
cd services/interaction-worker
gofmt -l . && go vet ./... && go test ./...
```

## Documentación

- Ver [docs/arquitectura.md](docs/arquitectura.md) para detalles sobre la arquitectura interna, el mensaje consumido, el manejo de errores, la configuración y los comandos de desarrollo.
- Ver [contratos.md](../../docs/arquitectura/contratos.md) para detalles sobre el contrato de eventos, la topología de RabbitMQ y la semántica de ingesta asincrónica.
- Ver [interacciones.md](../../docs/specs/interacciones.md) para detalles sobre los requerimientos verificables de ingesta.
- Ver [interaction-service](../interaction-service/README.md) para detalles sobre el productor de la cola.
