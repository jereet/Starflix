# api-gateway

Punto único de acceso del frontend hacia los microservicios del backend de **Starflix**, implementado en **Go 1.26** (`chi/v5` + `net/http` + `amqp091-go`).

Es un proxy puro y sin estado: enruta solicitudes `/api/*` → `/internal/*`, aplica validación de borde (`400 BAD_USER_INPUT`), normaliza fallas de servicios internos (`503 UPSTREAM_UNAVAILABLE`) y retransmite tal cual los `423` (con `Retry-After`) de los servicios condicionados. Además escucha `catalog.cleaned` y `recommendations.ready` en RabbitMQ y los difunde al navegador como notificaciones Server-Sent Events en `GET /api/events`. Nunca consulta a `Repository` ni a MongoDB.

## Comandos rápidos

```bash
# Tests unitarios y de contrato HTTP (sin Docker ni RabbitMQ)
cd services/api-gateway
go test -v ./...

# Levantar junto a RabbitMQ con Docker Compose (desde la raíz del repo)
docker compose up --build -d --wait rabbitmq api-gateway
```

## Documentación

- Ver [docs/arquitectura.md](docs/arquitectura.md) para detalles sobre el diseño interno, la suscripción a RabbitMQ, el hub SSE y las pruebas.
- Ver [docs/contrato-http.md](docs/contrato-http.md) para detalles sobre la tabla de ruteo, el contrato de `GET /api/events`, las validaciones de borde, los códigos de error y las variables de entorno.
- Ver [docs/README.md](../../docs/README.md) para detalles sobre la arquitectura general y los contratos globales de Starflix.
