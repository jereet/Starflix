<<<<<<< HEAD
# Servicios

Microservicios backend de Starflix. Todos usan **Python 3.12 + FastAPI + Pydantic** y comparten la librería `services/shared`.

## Servicios

| Servicio | Responsabilidad | Persistencia |
|---|---|---|
| [`shared/`](shared/README.md) | Librería común: configuración, MongoDB, RabbitMQ, logging, errores y fechas | — |
| [`api-gateway/`](api-gateway/README.md) | Entrada única, ruteo `/api`, validación de borde y caché de estado | Lee `system_state` |
| [`catalog-service/`](catalog-service/README.md) | Catálogo, búsqueda, detalle, reseñas y usuarios | Lee `movies`, `reviews`, `users` |
| [`interaction-service/`](interaction-service/README.md) | Validación y publicación de interacciones | Sin escritura |
| [`interaction-worker/`](interaction-worker/README.md) | Consumo de la cola y persistencia de reseñas | Escribe `reviews` |
| [`recommendation-service/`](recommendation-service/README.md) | Recomendaciones híbridas precalculadas y similares | Lee `movies`, `reviews`; volumen `recommendation_data` |
| [`cleaning-service/`](cleaning-service/README.md) | Curación del dataset, inferencia de ratings y auditoría | Escribe `movies`, `reviews`, `audit_logs`, `system_state` |
| [`ai-service/`](ai-service/README.md) | Traducción y chat cinéfilo con LLM | Lee catálogo; escribe `translations` |

## Convenciones

- Cada servicio expone `/health` y sus operaciones internas bajo `/internal/*`; solo el gateway publica `/api/*`.
- Los errores usan la forma `{"error": {"code": "...", "message": "..."}}`.
- Los servicios con acceso a datos usan su propio módulo `repository` y solo escriben las colecciones de las que son dueños.
- La comunicación asincrónica usa el exchange `starflix.events` con mensajes persistentes y sobre `{version, type, occurredAt, payload}`.
- Cada servicio incluye su `Dockerfile` y se orquesta desde `infra/docker-compose.yml`.

## Estructura prevista por servicio

```text
services/<nombre>/
├── README.md
├── Dockerfile
├── app/            # código de la aplicación
└── tests/          # pruebas del servicio
```

La estructura se completa en las tareas de implementación correspondientes.
=======
# Servicios

Microservicios backend de Starflix. Cada servicio es independiente y su desarrollador decide el lenguaje y framework de implementación, respetando los contratos HTTP, de eventos y de datos del proyecto.

## Servicios

| Servicio | Responsabilidad | Persistencia |
|---|---|---|
| [`api-gateway/`](api-gateway/README.md) | Entrada única, ruteo `/api`, validación de borde y caché de estado | Lee `system_state` |
| [`catalog-service/`](catalog-service/README.md) | Catálogo, búsqueda, detalle, reseñas y usuarios | Lee `movies`, `reviews`, `users` |
| [`interaction-service/`](interaction-service/README.md) | Validación y publicación de interacciones | Sin escritura |
| [`interaction-worker/`](interaction-worker/README.md) | Consumo de la cola y persistencia de reseñas | Escribe `reviews` |
| [`recommendation-service/`](recommendation-service/README.md) | Recomendaciones híbridas precalculadas y similares | Lee `movies`, `reviews`; volumen `recommendation_data` |
| [`cleaning-service/`](cleaning-service/README.md) | Curación del dataset, inferencia de ratings y auditoría | Escribe `movies`, `reviews`, `audit_logs`, `system_state` |
| [`ai-service/`](ai-service/README.md) | Traducción y chat cinéfilo con LLM | Lee catálogo; escribe `translations` |

## Convenciones

- Cada servicio expone `/health` y sus operaciones internas bajo `/internal/*`; solo el gateway publica `/api/*`.
- Los errores usan la forma `{"error": {"code": "...", "message": "..."}}`.
- Los servicios con acceso a datos usan su propio módulo `repository` y solo escriben las colecciones de las que son dueños.
- La comunicación asincrónica usa el exchange `starflix.events` con mensajes persistentes y sobre `{version, type, occurredAt, payload}`.
- Cada servicio incluye su `Dockerfile` y se orquesta desde `docker-compose.yml` en la raíz del repositorio.

## Estructura sugerida por servicio

```text
services/<nombre>/
├── README.md
├── Dockerfile
├── src/            # código de la aplicación (estructura según el stack elegido)
└── tests/          # pruebas del servicio
```

Cada servicio gestiona sus propias dependencias y configuración sin compartir código con otros servicios. La estructura se completa en las tareas de implementación correspondientes.
>>>>>>> origin/main
