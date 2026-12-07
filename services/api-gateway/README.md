# api-gateway

Punto único de acceso del frontend hacia los microservicios del backend de **Starflix**, implementado en **Go 1.26** (`chi/v5` + `net/http` + `amqp091-go`).

Enruta solicitudes `/api/*` → `/internal/*`, aplica validación de borde (`400 BAD_USER_INPUT`), normaliza fallas de servicios internos (`503 UPSTREAM_UNAVAILABLE`) y escucha los eventos `catalog.cleaned` y `recommendations.ready` en RabbitMQ para exponer `GET /api/system/status` sin consultar nunca a `Repository` ni a MongoDB.

## Comandos rápidos

```bash
# Tests unitarios y de contrato HTTP (sin Docker)
cd services/api-gateway
go test -v ./...

# Ejecución local en modo mock (sin RabbitMQ)
RABBITMQ_MODE=mock go run ./cmd/gateway

# Levantar junto a RabbitMQ con Docker Compose (desde la raíz del repo)
docker compose up --build -d --wait rabbitmq api-gateway
```

## Documentación

- Ver [docs/arquitectura.md](docs/arquitectura.md) para detalles sobre el diseño interno, topología RabbitMQ, observación pasiva y pruebas.
- Ver [docs/contrato-http.md](docs/contrato-http.md) para detalles sobre la tabla de ruteo, validaciones de borde, códigos de error y variables de entorno.
- Ver [docs/README.md](../../docs/README.md) para detalles sobre la arquitectura general y los contratos globales de Starflix.
