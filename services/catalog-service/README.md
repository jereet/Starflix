<<<<<<< HEAD
# catalog-service

Servicio de lectura del catálogo: películas, reseñas y usuarios.

## Stack

Python 3.12 + FastAPI + Pydantic, sobre `services/shared`. Acceso a MongoDB mediante su propio módulo `repository`.

## Responsabilidad

- Listar películas con paginación y metadatos de página.
- Buscar por título y filtrar por género, de forma combinable.
- Devolver el detalle de una película por ID.
- Listar reseñas por película, paginadas y ordenadas por fecha descendente.
- Listar y buscar usuarios por identificador.

## Endpoints internos

| Método | Ruta |
|---|---|
| GET | `/internal/movies?page&limit&q&genre` |
| GET | `/internal/movies/{id}` |
| GET | `/internal/movies/{id}/reviews?page&limit` |
| GET | `/internal/users?q` |
| GET | `/health` |

## Datos

- Lee `movies`, `reviews` y `users`.
- No escribe colecciones: la curación y la ingesta pertenecen a otros servicios.

## Consumidores

- `api-gateway`.
- `interaction-service`, para verificar la existencia de película y usuario.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/catalog/spec.md`
- `openspec/changes/build-starflix-platform/specs/user-identity/spec.md`
=======
# catalog-service

Servicio de lectura del catálogo: películas, reseñas y usuarios.

## Stack

Lenguaje y framework a elección del desarrollador del servicio (empaquetado con su propio `Dockerfile`). Acceso a MongoDB mediante su propio módulo `repository`.

## Responsabilidad

- Listar películas con paginación y metadatos de página.
- Buscar por título y filtrar por género, de forma combinable.
- Devolver el detalle de una película por ID.
- Listar reseñas por película, paginadas y ordenadas por fecha descendente.
- Listar y buscar usuarios por identificador.

## Endpoints internos

| Método | Ruta |
|---|---|
| GET | `/internal/movies?page&limit&q&genre` |
| GET | `/internal/movies/{id}` |
| GET | `/internal/movies/{id}/reviews?page&limit` |
| GET | `/internal/users?q` |
| GET | `/health` |

## Datos

- Lee `movies`, `reviews` y `users`.
- No escribe colecciones: la curación y la ingesta pertenecen a otros servicios.

## Consumidores

- `api-gateway`.
- `interaction-service`, para verificar la existencia de película y usuario.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/catalog/spec.md`
- `openspec/changes/build-starflix-platform/specs/user-identity/spec.md`
>>>>>>> origin/main
