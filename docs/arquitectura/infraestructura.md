# Infraestructura

Orquestación del sistema con Docker Compose. Un único `docker compose up --build` debe dejar la plataforma operativa, sin pasos manuales.

## Contenido

| Archivo | Propósito |
|---|---|
| `../../docker-compose.yml` | Servicios, redes, volúmenes y healthchecks (raíz del repositorio) |
| `../../.env.example` | Variables de entorno de referencia |

## Servicios del compose

- `frontend` (Nginx, único puerto publicado al host)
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
- `ollama`

## Redes

| Red | Miembros |
|---|---|
| `frontend_net` | `frontend`, `api-gateway` |
| `backend_net` | `api-gateway`, microservicios (incluido `repository`), `rabbitmq` |
| `data_net` | `repository`, `mongodb`, `rabbitmq` |

`mongodb` solo pertenece a `data_net`; `frontend` solo a `frontend_net`. Así el frontend no resuelve ni alcanza MongoDB.

## Volúmenes

- `mongo_data`: datos de MongoDB.
- `rabbitmq_data`: datos de RabbitMQ.
- `recommendation_data`: artefactos del recomendador.
- `ollama_models`: modelos descargados por Ollama.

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
