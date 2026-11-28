# Infraestructura

Orquestación del sistema con Docker Compose. Un único `docker compose up --build` debe dejar la plataforma operativa, sin pasos manuales.

## Contenido

| Archivo | Propósito |
|---|---|
| `docker-compose.yml` | Servicios, redes, volúmenes y healthchecks |
| `.env.example` | Variables de entorno de referencia |
| `nginx/` | Configuración de Nginx si no vive en `frontend/` |

## Servicios del compose

- `frontend` (Nginx, único puerto publicado al host)
- `api-gateway`
- `catalog-service`
- `interaction-service`
- `interaction-worker`
- `recommendation-service`
- `cleaning-service`
- `ai-service`
- `mongodb` (imagen oficial)
- `rabbitmq` (imagen oficial)
- `ollama` (imagen oficial)

## Redes

| Red | Miembros |
|---|---|
| `frontend_net` | `frontend`, `api-gateway` |
| `backend_net` | `api-gateway`, microservicios, `rabbitmq` |
| `data_net` | servicios con datos, `mongodb`, `rabbitmq` |

`mongodb` solo pertenece a `data_net`; `frontend` solo a `frontend_net`. Así el frontend no resuelve ni alcanza MongoDB.

## Volúmenes

- `mongo_data`: datos de MongoDB.
- `rabbitmq_data`: datos de RabbitMQ.
- `recommendation_data`: artefactos del recomendador.
- `ollama_models`: modelos descargados por Ollama.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/design.md` — decisión D3.
- `openspec/changes/build-starflix-platform/specs/platform-deployment/spec.md`
