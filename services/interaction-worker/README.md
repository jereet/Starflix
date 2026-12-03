<<<<<<< HEAD
# interaction-worker

Worker asincrónico que procesa las interacciones encoladas y las persiste como reseñas.

## Stack

Python 3.12 + `services/shared`. Sin servidor HTTP público; expone `/health` para el compose.

## Responsabilidad

- Consumir la cola `interactions` con ack manual.
- Hacer `upsert` de reseñas por `(user_id, movie_id)`.
- Reintentar fallos transitorios con backoff.
- Derivar a `interactions.dlq` los mensajes irrecuperables.
- Publicar `interaction.created` una vez persistida la interacción.

## Garantías

- El índice único `(user_id, movie_id)` evita duplicados ante reentregas.
- El consumo es idempotente: reprocesar un mensaje no crea reseñas duplicadas.

## Datos

- Escribe `reviews` en MongoDB.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/interaction-ingestion/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisión D10.
=======
# interaction-worker

Worker asincrónico que procesa las interacciones encoladas y las persiste como reseñas.

## Stack

Lenguaje y librerías a elección del desarrollador del servicio (empaquetado con su propio `Dockerfile`). Sin servidor HTTP público; expone `/health` para el compose.

## Responsabilidad

- Consumir la cola `interactions` con ack manual.
- Hacer `upsert` de reseñas por `(user_id, movie_id)`.
- Reintentar fallos transitorios con backoff.
- Derivar a `interactions.dlq` los mensajes irrecuperables.
- Publicar `interaction.created` una vez persistida la interacción.

## Garantías

- El índice único `(user_id, movie_id)` evita duplicados ante reentregas.
- El consumo es idempotente: reprocesar un mensaje no crea reseñas duplicadas.

## Datos

- Escribe `reviews` en MongoDB.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/interaction-ingestion/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisión D10.
>>>>>>> origin/main
