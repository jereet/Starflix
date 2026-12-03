<<<<<<< HEAD
# interaction-service

Recepción de valoraciones y reseñas de usuarios. No persiste datos: valida y publica en RabbitMQ.

## Stack

Python 3.12 + FastAPI + Pydantic, sobre `services/shared`.

## Responsabilidad

- Recibir `POST /internal/interactions`.
- Validar el rango del rating (1–5) y el formato del comentario.
- Verificar la existencia de la película y del usuario contra `catalog-service`.
- Publicar en la cola `interactions` con publisher confirms.
- Responder `202 Accepted` con un `interactionId`.

## Endpoints internos

| Método | Ruta |
|---|---|
| POST | `/internal/interactions` |
| GET | `/health` |

## Mensajería

- Publica en el exchange `starflix.events` con routing key `interaction.created`.
- Mensajes persistentes e idempotentes por `messageId`.

## Dependencias

- `catalog-service` para validar existencia.
- `rabbitmq` por la red `backend_net`.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/interaction-ingestion/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisión D10.
=======
# interaction-service

Recepción de valoraciones y reseñas de usuarios. No persiste datos: valida y publica en RabbitMQ.

## Stack

Lenguaje y framework a elección del desarrollador del servicio (empaquetado con su propio `Dockerfile`, respetando los contratos HTTP y de RabbitMQ).

## Responsabilidad

- Recibir `POST /internal/interactions`.
- Validar el rango del rating (1–5) y el formato del comentario.
- Verificar la existencia de la película y del usuario contra `catalog-service`.
- Publicar en la cola `interactions` con publisher confirms.
- Responder `202 Accepted` con un `interactionId`.

## Endpoints internos

| Método | Ruta |
|---|---|
| POST | `/internal/interactions` |
| GET | `/health` |

## Mensajería

- Publica en el exchange `starflix.events` con routing key `interaction.created`.
- Mensajes persistentes e idempotentes por `messageId`.

## Dependencias

- `catalog-service` para validar existencia.
- `rabbitmq` por la red `backend_net`.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/interaction-ingestion/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisión D10.
>>>>>>> origin/main
