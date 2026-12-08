# catalog-service

Microservicio de consulta de solo lectura del catálogo cinematográfico de Starflix: exploración paginada, búsqueda por título, filtrado por género, detalle completo de películas, reseñas históricas y listado/búsqueda de identidades de usuario. Consume persistencia exclusivamente a través del microservicio `repository` vía GraphQL (`POST /internal/graphql`).

## Stack

- **Runtime / Lenguaje:** Node.js 22 (`node:22-alpine`) + TypeScript (modo estricto)
- **Servidor HTTP:** Fastify 5
- **Validación:** Zod
- **Cliente de datos:** GraphQL sobre `fetch` nativo hacia `repository` (sin conexión directa a MongoDB)
- **Pruebas y calidad:** Vitest (`fastify.inject()`), ESLint, Prettier y `tsc --noEmit`

## Variables de entorno

| Variable | Default | Descripción |
|---|---|---|
| `PORT` | `3001` | Puerto de escucha HTTP interno |
| `HOST` | `0.0.0.0` | Interfaz de red de escucha |
| `LOG_LEVEL` | `info` | Nivel de log (`fatal`, `error`, `warn`, `info`, `debug`, `trace`, `silent`) |
| `REPOSITORY_MODE` | `graphql` | `graphql` (producción / integración) o `mock` (desarrollo offline) |
| `REPOSITORY_URL` | `http://repository:8000` | URL base del microservicio `repository` |
| `REPOSITORY_TIMEOUT_MS` | `5000` | Timeout en milisegundos hacia `repository` (`100..60000`) |

## Ejecución con Docker Compose

```bash
# Levantar MongoDB (con dataset semilla), Repository y Catalog Service
docker compose up --build -d --wait mongodb repository catalog-service

# Verificar salud desde el contenedor
docker compose exec -T catalog-service node -e "fetch('http://127.0.0.1:3001/health').then(r => r.text()).then(console.log)"
```

## Ejecución local y pruebas

```bash
cd services/catalog-service
npm ci

# Levantar en modo mock (sin Docker)
REPOSITORY_MODE=mock npm run dev

# Validación estática, compilación y pruebas unitarias + contrato HTTP
npm run typecheck
npm run lint
npm run format:check
npm run build
npm test

# Pruebas de integración contra una instancia real de repository
REPOSITORY_URL=http://127.0.0.1:8000 npm run test:integration
```

## Documentación

- Ver [docs/arquitectura.md](docs/arquitectura.md) para detalles sobre diseño interno, consultas combinadas GraphQL, respuesta parcial y estrategia de pruebas.
- Ver [docs/contrato-http.md](docs/contrato-http.md) para detalles sobre los endpoints internos, parámetros, ejemplos JSON y códigos de error.
- Ver [../../docs/README.md](../../docs/README.md) para detalles sobre la arquitectura general de Starflix.
