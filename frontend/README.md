# Frontend

SPA del catálogo Starflix, servida por Nginx. Es la única interfaz publicada al host y no tiene acceso directo a MongoDB ni a RabbitMQ.

## Stack

- React 19 + Vite + TypeScript
- React Router
- TanStack Query
- Tailwind CSS
- Nginx como servidor estático en el contenedor

## Responsabilidad

- Renderizar la home, la exploración, la ficha de película y la vista de auditoría.
- Consumir exclusivamente el `api-gateway` bajo el prefijo `/api`.
- Mantener la identidad activa del usuario en `localStorage`.
- Ocultar o deshabilitar las secciones cuyo endpoint responde `423` y mostrar avisos superiores (espera y disponible), alimentados por SSE (`/api/events`) y un detector silencioso.

## Rutas

| Ruta | Vista |
|---|---|
| `/` | Home con carrusel de 10 destacadas (mezcla por motivo), rieles “Recomendados para vos”, “Aclamadas por Starflix” y hasta tres “Porque te gustó…”, y acceso por género |
| `/movies` | Exploración con búsqueda, filtros y paginación |
| `/movies/:id` | Detalle por ObjectId de la película, similares, “Tu reseña”, formulario y reseñas de la comunidad |
| `/audit` | Auditoría de curación (fuera de la navegación pública) |

## Desarrollo y tests

- No requiere variables de entorno: por defecto consume `/api` en el mismo origen. `VITE_API_BASE_URL` es opcional y solo cambia ese prefijo.
- No hay datos simulados en la aplicación: siempre se usa el `api-gateway` real.
- Los tests simulan `fetch` y `EventSource` con un backend falso propio de `src/test/`.

```bash
npm ci
npm run lint
npm test
npm run build
```

## Dependencias

- `api-gateway` por la red `frontend_net`.
- Sin dependencia de `mongodb`, `rabbitmq` ni de los microservicios internos.

## Documentación relacionada

- Ver [integracion-api.md](docs/integracion-api.md) para detalles sobre el cliente HTTP, el manejo de `423`, los avisos, SSE y la estrategia de tests.
- Ver [sistema-de-diseno.md](docs/sistema-de-diseno.md) para detalles sobre tokens Tailwind, recetas de componentes TSX, checklist de aceptación y deuda técnica de `frontend/src`.
- Ver [frontend.md](../docs/arquitectura/frontend.md) para detalles sobre la arquitectura visual de alto nivel, rutas y accesibilidad de la SPA.
- Ver [requerimientos-y-flujo.md](../docs/arquitectura/requerimientos-y-flujo.md) para detalles sobre el flujo funcional del frontend.
- Ver [contratos.md](../docs/arquitectura/contratos.md) para detalles sobre los endpoints `/api/*` del API Gateway.
