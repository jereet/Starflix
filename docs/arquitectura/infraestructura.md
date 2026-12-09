# Infraestructura

Orquestación del sistema con Docker Compose. Un único `docker compose up --build` debe dejar la plataforma operativa, sin pasos manuales.

## Contenido

| Archivo | Propósito |
|---|---|
| `../../docker-compose.yml` | Servicios, redes, volúmenes y healthchecks (raíz del repositorio) |
| `../../.env.example` | Variables de entorno de referencia |

## Servicios del compose

- `frontend` (Nginx, único puerto publicado al host: `${FRONTEND_PORT:-80}`)
- `api-gateway`
- `catalog-service`
- `interaction-service`
- `interaction-worker`
- `recommendation-service`
- `cleaning-service`
- `ai-service`
- `repository`
- `mongodb`
- `rabbitmq`

## Redes

| Red | Miembros |
|---|---|
| `frontend_net` | `frontend`, `api-gateway` |
| `backend_net` | `api-gateway`, microservicios (incluido `repository`), `rabbitmq` |
| `data_net` | `repository`, `mongodb` |

`mongodb` solo pertenece a `data_net`; `frontend` solo a `frontend_net`. Así el frontend no resuelve ni alcanza MongoDB.

## Volúmenes

- `mongo_data`: datos de MongoDB.
- `rabbitmq_data`: datos de RabbitMQ.
- `recommendation_data`: artefactos del recomendador.

## Variables de entorno

`docker compose` lee el archivo `.env` de la raíz. `.env.example` es la plantilla con todas las variables que usa `docker-compose.yml` y sus valores por defecto; `GEMINI_API_KEY` se entrega por separado, nunca se commitea y la comparten `cleaning-service` y `ai-service`. Las variables de cada servicio llevan su prefijo (`CATALOG_`, `CLEANING_`, `AI_`, etc.); no hay variables para elegir modos simulados: los servicios usan siempre `Repository` y el LLM reales. `FRONTEND_PORT` define el puerto del host donde se publica el frontend (por defecto `80`).

## Verificación de aislamiento de red

Desde el contenedor del frontend, la resolución DNS hacia MongoDB debe fallar:

```bash
docker compose exec frontend getent hosts mongodb
```

## Referencias

- Ver [deploy.md](../specs/deploy.md) para detalles sobre requerimientos y escenarios de despliegue y persistencia.
- Ver [inicializacion-mongodb.md](../datos/inicializacion-mongodb.md) para detalles sobre el montaje del dataset semilla y los modos de arranque de MongoDB.
- Ver [contratos.md](contratos.md) para detalles sobre contratos REST, eventos RabbitMQ y estado del sistema.
- Ver [componentes.md](componentes.md) para detalles sobre responsabilidades de cada servicio orquestado.
