# Frontend

SPA del catálogo Starflix, servida por Nginx. Es la única interfaz publicada al host y no tiene acceso directo a MongoDB ni a RabbitMQ.

## Stack

- React 19 + Vite + TypeScript
- React Router
- TanStack Query
- Tailwind CSS
- Nginx como servidor estático en el contenedor

## Responsabilidad

- Renderizar la home, la exploración y la ficha de película.
- Consumir exclusivamente el `api-gateway` bajo el prefijo `/api`.
- Mantener la identidad activa del usuario en `localStorage`.
- Mostrar el estado del sistema y habilitar funcionalidades de forma progresiva.

## Rutas

| Ruta | Vista |
|---|---|
| `/` | Home con hero, recomendaciones y tiles de género |
| `/movies` | Exploración con búsqueda, filtros y paginación |
| `/movies/:id` | Detalle, reseñas, formulario y similares |

## Dependencias

- `api-gateway` por la red `frontend_net`.
- Sin dependencia de `mongodb`, `rabbitmq` ni de los microservicios internos.

## Ejecución local

Todos los comandos de desarrollo y build del frontend se ejecutan desde este directorio (`frontend/`), nunca desde la raíz del repositorio:

```bash
cd frontend
npm ci
npm run dev
```

## Documentación relacionada

- `docs/frontend.md` — sistema de diseño, tokens y criterios de adaptación.
- `docs/requerimientos-y-flujo.md` — flujo funcional.
- `openspec/changes/build-starflix-platform/design.md` — decisiones D11.
