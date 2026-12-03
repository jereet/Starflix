<<<<<<< HEAD
# api-gateway

Punto único de entrada al backend. Recibe el tráfico del frontend y lo enruta a los servicios internos.

## Stack

Python 3.12 + FastAPI + Pydantic, sobre `services/shared`.

## Responsabilidad

- Exponer el prefijo público `/api` y enrutar a cada servicio interno.
- Validar en el borde y devolver errores uniformes.
- Mantener una caché en memoria de `system_state`.
- Bloquear con `423 Locked` las operaciones que requieren el sistema listo.
- Exponer `GET /health` y `GET /api/system/status`.

## Endpoints públicos

| Método | Ruta |
|---|---|
| GET | `/api/movies` |
| GET | `/api/movies/{id}` |
| GET | `/api/movies/{id}/reviews` |
| GET | `/api/movies/{id}/similar` |
| GET | `/api/users` |
| GET | `/api/recommendations` |
| POST | `/api/interactions` |
| GET | `/api/system/status` |
| GET | `/api/audit/summary` |
| GET | `/api/audit/entries` |
| POST | `/api/ai/translate` |
| POST | `/api/ai/chat` |

## Estado y eventos

- Lee `system_state` al arrancar y lo relee cada 5 s como respaldo.
- Consume `state.changed` y `recommendations.ready`.
- Deriva `features: {catalog, recommendations, interactions}` para el frontend.

## Redes

- `frontend_net`: recibe al `frontend`.
- `backend_net`: habla con los microservicios y RabbitMQ.
- `data_net`: lee `system_state` en MongoDB.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/api-gateway/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisiones D4 y D9.
=======
# api-gateway

Punto único de entrada al backend. Recibe el tráfico del frontend y lo enruta a los servicios internos.

## Stack

Lenguaje y framework a elección del desarrollador del servicio (empaquetado con su propio `Dockerfile`, respetando los contratos HTTP, de eventos y de datos).

## Responsabilidad

- Exponer el prefijo público `/api` y enrutar a cada servicio interno.
- Validar en el borde y devolver errores uniformes.
- Mantener una caché en memoria de `system_state`.
- Bloquear con `423 Locked` las operaciones que requieren el sistema listo.
- Exponer `GET /health` y `GET /api/system/status`.

## Endpoints públicos

| Método | Ruta |
|---|---|
| GET | `/api/movies` |
| GET | `/api/movies/{id}` |
| GET | `/api/movies/{id}/reviews` |
| GET | `/api/movies/{id}/similar` |
| GET | `/api/users` |
| GET | `/api/recommendations` |
| POST | `/api/interactions` |
| GET | `/api/system/status` |
| GET | `/api/audit/summary` |
| GET | `/api/audit/entries` |
| POST | `/api/ai/translate` |
| POST | `/api/ai/chat` |

## Estado y eventos

- Lee `system_state` al arrancar y lo relee cada 5 s como respaldo.
- Consume `state.changed` y `recommendations.ready`.
- Deriva `features: {catalog, recommendations, interactions}` para el frontend.

## Redes

- `frontend_net`: recibe al `frontend`.
- `backend_net`: habla con los microservicios y RabbitMQ.
- `data_net`: lee `system_state` en MongoDB.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/api-gateway/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisiones D4 y D9.
>>>>>>> origin/main
