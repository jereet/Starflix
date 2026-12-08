# Arquitectura Interna de `api-gateway`

Microservicio de entrada única al backend de **Starflix**, implementado en **Go 1.26** con `chi/v5`, `net/http` y `amqp091-go`.

---

## 1. Rol y límites arquitectónicos

- **Punto único de entrada:** recibe el tráfico `/api/*` enviado por Nginx (`frontend`) a través de `frontend_net` (puerto `8000`) y lo deriva a los microservicios internos de `backend_net` bajo `/internal/*`.
- **Aislamiento de red:** pertenece únicamente a `frontend_net` y `backend_net`. Nunca se conecta a `data_net`, nunca resuelve `mongodb` ni consulta a `repository`.
- **Sin estado de negocio autoritativo:** el Gateway no bloquea rutas por cuenta propia. Reenvía siempre las solicitudes válidas a cada microservicio y propaga fielmente respuestas parciales (`X-Catalog-Partial`, `X-Curation-Status`) o bloqueos `423 Locked`.

---

## 2. Estructura de paquetes

```text
services/api-gateway/
├── cmd/gateway/
│   ├── main.go               # Arranque, composición de dependencias y graceful shutdown
│   └── main_test.go
├── internal/
│   ├── config/               # Carga y validación fail-fast de variables de entorno
│   ├── logger/               # Logger estructurado JSON sobre log/slog
│   ├── validation/           # Validadores de borde (userId, ObjectId, paginación, JSON)
│   ├── proxy/                # Cliente HTTP reutilizable, timeouts diferenciados y normalización 503
│   ├── state/                # Almacén concurrente liviano (sync.RWMutex) para SystemStatus
│   ├── messaging/            # Parser de sobres v1, MockSubscriber y AMQPSubscriber (amqp091-go)
│   └── httpapi/              # Router chi, middlewares, /health, /api/system/status y rutas por dominio
├── docs/
├── Dockerfile
├── go.mod
└── README.md
```

El grafo de dependencias entre paquetes es estrictamente acíclico:

```text
cmd/gateway → httpapi → proxy → config
                     → validation
                     → state → proxy
            → messaging → state, config
```

---

## 3. Decisiones de diseño

### Proxy HTTP y timeouts diferenciados (`internal/proxy`)
- Usa un único `*http.Client` con `*http.Transport` reutilizable (pool de conexiones) y sin seguimiento automático de redirecciones.
- Aplica `DEFAULT_UPSTREAM_TIMEOUT_MS` (`5s`) a catálogo, recomendaciones, interacciones y auditoría, y `AI_UPSTREAM_TIMEOUT_MS` (`30s`) a `ai-service`.
- Filtra headers de respuesta por *allowlist* (`Content-Type`, `X-Catalog-Partial`, `X-Curation-Status`, `Cache-Control`, `Retry-After`) y propaga `X-Request-Id` para trazabilidad.
- Ante timeouts, fallas de red o respuestas `5xx` no estructuradas (HTML/texto plano), devuelve `503 UPSTREAM_UNAVAILABLE` en el sobre JSON uniforme sin exponer hosts, puertos ni trazas internas.

### Mensajería RabbitMQ sin competencia sobre `catalog.cleaned` (`internal/messaging`)
- Declara el exchange durable `starflix.events` (`topic`) y asegura la existencia de las colas durables `catalog.cleaned` y `recommendations.ready`.
- **`recommendations.ready`:** se consume directamente desde la cola durable con `ack` manual (`api-gateway` es su único consumidor).
- **`catalog.cleaned`:** como también es consumido por `recommendation-service`, el Gateway se suscribe mediante una cola exclusiva no durable ligada al mismo exchange y routing key `catalog.cleaned`. Así recibe su propia copia del evento sin competir por los mensajes ni introducir una cuarta cola durable.
- Ante caída o arranque tardío de RabbitMQ, reintenta automáticamente cada `RABBITMQ_RECONNECT_MS` y refleja el estado (`connected` | `reconnecting` | `mock`) en `GET /health`.
- Deduplica eventos por `messageId` y descarta mensajes malformados con `Nack(false, false)`.

### Consistencia tras reinicios (`internal/state`)
- `state.Store` mantiene las transiciones monótonas `curating` → `indexing` → `ready` (o `degraded`) derivadas de RabbitMQ.
- Además se registra como `proxy.ResponseObserver` pasivo: si el Gateway se reinicia en caliente cuando el sistema ya está operativo, al observar `X-Curation-Status: done` desde `catalog-service` o una respuesta `200` desde `recommendation-service` actualiza automáticamente su señal en memoria sin consultar a `repository`.

---

## 4. Pruebas

### Tests unitarios y de contrato HTTP (sin Docker)
```bash
cd services/api-gateway
gofmt -l .
go vet ./...
go test -v ./...
```

### Test de integración real contra RabbitMQ
Requiere un broker RabbitMQ accesible (por defecto `amqp://starflix:starflix@127.0.0.1:5672/`, configurable vía `TEST_RABBITMQ_URL`):

```bash
cd services/api-gateway
go test -tags=integration -v ./internal/messaging/...
```

---

## 5. Referencias

- Ver [contrato-http.md](contrato-http.md) para detalles sobre endpoints, validaciones de borde, formato de errores y variables de entorno.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre los contratos globales REST y de mensajería de Starflix.
- Ver [api-gateway.md](../../../docs/specs/api-gateway.md) para detalles sobre los requerimientos verificables del API Gateway.
- Ver [ciclo-vida.md](../../../docs/specs/ciclo-vida.md) para detalles sobre el arranque en frío, arranque en caliente y disponibilidad progresiva.
