# Arquitectura Interna de `catalog-service`

Diseño e implementación del microservicio **`catalog-service`**, encargado de las consultas de solo lectura del catálogo cinematográfico (películas, reseñas históricas e identidades de usuarios) en `backend_net`.

---

## 1. Estructura del servicio

```text
services/catalog-service/
├── Dockerfile                     # Imagen multi-stage sobre node:22-alpine (usuario no-root)
├── package.json                   # Scripts de build, lint, formato, typecheck y pruebas
├── src/
│   ├── config/env.ts              # Carga y validación estricta de variables de entorno con Zod
│   ├── errors/httpErrors.ts       # Clase AppError y formateo uniforme de errores HTTP
│   ├── schemas/
│   │   ├── contracts.ts           # Contratos JSON de respuesta
│   │   ├── movies.ts              # Validación de query params y ObjectId para películas/reseñas
│   │   └── users.ts               # Validación de query params para listado/búsqueda de usuarios
│   ├── clients/
│   │   ├── repositoryClient.ts    # Interfaz RepositoryClient desacoplada del transporte
│   │   ├── graphqlRepositoryClient.ts # Cliente HTTP/GraphQL contra repository (fetch nativo)
│   │   └── index.ts               # Reexportaciones del cliente y sus tipos
│   ├── services/
│   │   └── catalogService.ts      # Casos de uso de catálogo, reseñas y usuarios
│   ├── routes/
│   │   ├── health.ts              # GET /health
│   │   ├── movies.ts              # GET /internal/movies, /:id y /:id/reviews
│   │   └── users.ts               # GET /internal/users y /internal/users/:userId/reviews
│   ├── app.ts                     # Factory buildApp (Fastify, error handlers y registro de rutas)
│   └── server.ts                  # Entrypoint HTTP y cierre ordenado (SIGINT/SIGTERM)
└── tests/
    ├── *.test.ts                  # Tests unitarios, de rutas y de contrato HTTP (offline)
    ├── support/mockRepositoryClient.ts # Doble de prueba en memoria de RepositoryClient (solo tests)
    └── integration/               # Suite de integración real contra repository + MongoDB
```

---

## 2. Decisiones clave de diseño

### 2.1 Acceso centralizado vía `repository` (sin conexión directa a MongoDB)
Respetando la arquitectura de persistencia centralizada de Starflix, `catalog-service` **no** incluye driver de MongoDB ni pertenece a `data_net`. Vive únicamente en `backend_net` y consume `POST http://repository:8000/internal/graphql` y `GET http://repository:8000/health` usando el `fetch` nativo de Node.js 22 con timeouts controlados (`AbortSignal.timeout`).

### 2.2 Consultas combinadas en un solo round-trip y proyección mínima
- **Existencia de película al consultar reseñas:** `GET /internal/movies/:id/reviews` pide `movie(id) { id }` y `reviewsByMovie(...)` juntos para diferenciar en una sola llamada una película inexistente (`404 MOVIE_NOT_FOUND`) de una película existente sin reseñas (`200 []`).
- **Proyección automática:** `GET /internal/movies` solicita únicamente los campos de resumen necesarios para las grillas del frontend, aprovechando la proyección dinámica de MongoDB en `repository`, mientras que `GET /internal/movies/:id` solicita la ficha completa.

- **Reseñas de un usuario con título:** `GET /internal/users/:userId/reviews` usa la query `reviewsByUser` de `repository`, que filtra, ordena, limita y resuelve `movieTitle` en una sola agregación; el servicio no hace una llamada extra por película.

### 2.3 Agnóstico del estado del sistema
`catalog-service` no consulta `systemState` ni conoce el avance de la curación: sirve siempre los datos vigentes que devuelve `repository`, tanto durante la curación en frío como una vez saneado el catálogo. Sus respuestas no incluyen headers ni campos sobre la curación; quien necesite ese estado lo obtiene del servicio que lo expresa (`cleaning-service`).

### 2.4 Traducción uniforme de errores
El `setErrorHandler` global de Fastify y el cliente GraphQL traducen todas las fallas al envoltorio uniforme `{"error": {"code": "...", "message": "..."}}`:
- Validación de parámetros (`ZodError`) o `BAD_USER_INPUT` de GraphQL → `400 BAD_USER_INPUT`.
- Película inexistente → `404 MOVIE_NOT_FOUND`; ruta inexistente → `404 ROUTE_NOT_FOUND`.
- `DATABASE_UNAVAILABLE`, error HTTP 5xx, fallo de red o timeout hacia `repository` → `503 REPOSITORY_UNAVAILABLE`.
- Errores inesperados → `500 INTERNAL_ERROR` sin exponer detalles internos.

### 2.5 Desacoplamiento y dobles de prueba
En runtime el servicio usa siempre `GraphqlRepositoryClient` contra `repository`; no existe un modo de ejecución alternativo seleccionable por configuración. La interfaz `RepositoryClient` permite que los tests inyecten el doble en memoria `tests/support/mockRepositoryClient.ts` (también para simular la indisponibilidad de `repository`) sin requerir Docker.

---

## 3. Verificación y pruebas

- **Unitarias y de contrato HTTP (`npm test`):** ejecutadas con Vitest + `fastify.inject()` sin abrir puertos ni depender de Docker. Cubren configuración, `/health`, traducción de errores, cliente GraphQL (con `fetch` stubbeado), todos los endpoints internos y validación estricta de contratos contra los tipos del frontend.
- **Integración real (`npm run test:integration`):** ejecutada contra una instancia real de `repository` + `mongodb` con el dataset semilla completo (`19.842` películas, `61.488` reseñas y `2.000` usuarios materializados).
- **Calidad estática:** `npm run typecheck` (`tsc --noEmit`), `npm run lint` (ESLint) y `npm run format:check` (Prettier).

---

## 4. Referencias

- Ver [contrato-http.md](contrato-http.md) para detalles sobre endpoints internos, parámetros, ejemplos JSON y códigos de error.
- Ver [contrato-graphql.md](../../repository/docs/contrato-graphql.md) para detalles sobre las consultas GraphQL consumidas desde `repository`.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre el mapeo `/api/*` → `/internal/*` y las convenciones HTTP del sistema.
- Ver [catalogo.md](../../../docs/specs/catalogo.md) para detalles sobre los requerimientos verificables del catálogo.
- Ver [infraestructura.md](../../../docs/arquitectura/infraestructura.md) para detalles sobre redes y orquestación en Docker Compose.
