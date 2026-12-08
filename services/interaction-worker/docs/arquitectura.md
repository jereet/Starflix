# Arquitectura de `interaction-worker`

Documento específico del microservicio. Para la visión general del sistema, ver [docs/README.md](../../../docs/README.md).

## Rol

`interaction-worker` es el consumidor independiente de la ingesta asincrónica de interacciones. Recibe mensajes `interaction.created` desde la cola durable `interactions` y persiste cada reseña a través de `Repository`. No publica eventos, no accede a MongoDB y no expone API de negocio.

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

## Observabilidad

- Logs JSON con `interaction_id`, `message_id`, `user_id`, `movie_id`, intento y demora de reintento.
- `/health` refleja únicamente el estado de la conexión AMQP; una caída de `Repository` mantiene el consumidor activo y los reintentos en curso.

## Verificación

- Tests unitarios de configuración, decodificación/validación de eventos, clasificación del cliente GraphQL y lógica de `ack`/`nack` con dobles de prueba.
- Test de integración de topología contra RabbitMQ real, omitido si `RABBITMQ_URL` no está definida.

## Referencias

- Ver [README.md](../README.md) para detalles sobre configuración, comandos y contrato operativo.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre la topología RabbitMQ y el payload `interaction.created`.
- Ver [interacciones.md](../../../docs/specs/interacciones.md) para detalles sobre los requerimientos verificables de ingesta.
