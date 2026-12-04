# interaction-worker

Worker asincrónico que procesa las interacciones encoladas y las persiste como reseñas.

## Stack

Lenguaje y librerías a elección del desarrollador del servicio (empaquetado con su propio `Dockerfile`). Sin servidor HTTP público; expone `/health` para el compose.

## Responsabilidad

- Consumir la cola `interactions` con ack manual; la cola recibe la routing key `interaction.received`.
- Hacer `upsert` de reseñas por `(user_id, movie_id)`.
- Reintentar fallos transitorios con backoff.
- Derivar a `interactions.dlq` los mensajes irrecuperables.
- Publicar `interaction.created` en el exchange `starflix.events` una vez persistida la interacción.

## Eventos

### Consume `interaction.received`

- Exchange: `starflix.events`.
- Routing key: `interaction.received`.
- Cola: `interactions` (durable).
- Sobre: `{version, type, occurredAt, payload}`.
- `payload`: `interaction_id`, `user_id`, `movie_id`, `rating`, `comment`, `created_at`.
- `messageId` = `interaction_id`.

### Publica `interaction.created`

- Exchange: `starflix.events`.
- Routing key: `interaction.created`.
- Cola: `recommendation.refresh` (durable), consumida por `recommendation-service`.
- Se emite una sola vez por interacción persistida, después del `upsert`.
- Payload mínimo esperado: `interaction_id`, `review_id`, `user_id`, `movie_id`, `rating`, `persisted_at`. El contrato definitivo se fija en la tarea T23.

## Garantías

- El índice único `(user_id, movie_id)` evita duplicados ante reentregas.
- El consumo es idempotente: reprocesar un mensaje no crea reseñas duplicadas.
- Los fallos transitorios se reintentan con backoff; al agotar intentos el mensaje pasa a `interactions.dlq` sin detener el resto de la cola.

## Datos

- Escribe `reviews` en MongoDB.
- Mapea la interacción a una reseña con `source: "user"` y `status: "valid"`.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/interaction-ingestion/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisiones D4 y D10.
- `docs/interactions.md` — contrato, topología y operación.
- `services/interaction-service/README.md` — publicador de la cola.
