# Arquitectura Interna de `api-gateway`

Microservicio de entrada única al backend de **Starflix**, implementado en **Go 1.26** con `chi/v5`, `net/http` y `amqp091-go`.

---

## 1. Rol y límites arquitectónicos

- **Punto único de entrada:** recibe el tráfico `/api/*` enviado por Nginx (`frontend`) a través de `frontend_net` (puerto `8000`) y lo deriva a los microservicios internos de `backend_net` bajo `/internal/*`.
- **Aislamiento de red:** pertenece únicamente a `frontend_net` y `backend_net`. Nunca se conecta a `data_net`, nunca resuelve `mongodb` ni consulta a `repository`.
- **Proxy puro y sin estado:** el Gateway no guarda ni deriva el estado del sistema. Cada microservicio expresa su propio estado en sus respuestas (`recommendation-service` e `interaction-service` responden `423` con `Retry-After` mientras no estén operativos) y el Gateway las retransmite sin interpretarlas.
- **Emisor de notificaciones:** traduce los eventos `catalog.cleaned` y `recommendations.ready` de RabbitMQ a eventos Server-Sent Events en `GET /api/events`, para que el frontend avise al usuario que recargue la página. No mantiene historial: un cliente conectado después del evento no lo recibe (en ese caso los servicios ya responden `200`).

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
│   ├── messaging/            # Parser de sobres v1 y suscriptor AMQP con colas temporales
│   ├── sse/                  # Hub en memoria, mapeo de eventos y handler de GET /api/events
│   └── httpapi/              # Router chi, middlewares, /health y rutas por dominio
├── docs/
├── Dockerfile
├── go.mod
└── README.md
```

El grafo de dependencias entre paquetes es acíclico:

```text
cmd/gateway → httpapi → proxy → config
                      → validation
            → messaging → config
            → sse → messaging
```

---

## 3. Decisiones de diseño

### Proxy HTTP y timeouts diferenciados (`internal/proxy`)
- Usa un único `*http.Client` con `*http.Transport` reutilizable (pool de conexiones) y sin seguimiento automático de redirecciones.
- Aplica `DEFAULT_UPSTREAM_TIMEOUT_MS` (`5s`) a catálogo, recomendaciones, interacciones y auditoría, y `AI_UPSTREAM_TIMEOUT_MS` (`30s`) a `ai-service`.
- Filtra headers de respuesta por *allowlist* (`Content-Type`, `Cache-Control`, `Retry-After`) y propaga `X-Request-Id` para trazabilidad. `Retry-After` acompaña a los `423` de `recommendation-service` e `interaction-service` y le indica al frontend cuándo reintentar.
- Ante timeouts, fallas de red o respuestas `5xx` no estructuradas (HTML/texto plano), devuelve `503 UPSTREAM_UNAVAILABLE` en el sobre JSON uniforme sin exponer hosts, puertos ni trazas internas.

### Suscripción a RabbitMQ con colas temporales (`internal/messaging`)
- Declara de forma idempotente el exchange durable `starflix.events` (`topic`). No declara ni consume colas durables: la cola durable `catalog.cleaned` pertenece a `recommendation-service` y `recommendations.ready` no tiene cola durable.
- Usa el mismo mecanismo para ambas routing keys (`catalog.cleaned` y `recommendations.ready`): por cada una declara una cola temporal con nombre generado por el broker (no durable, `auto-delete`, `exclusive`), la enlaza al exchange y la consume con `ack` manual. Así recibe su propia copia del evento sin competir con otros consumidores.
- Cada mensaje se valida (sobre v1, `type` igual a la routing key). Los válidos se entregan al hub SSE y se confirman con `Ack`; los inválidos se registran en el log y se descartan con `Nack` sin reencolar.
- Ante caída o arranque tardío de RabbitMQ reintenta cada `RABBITMQ_RECONNECT_MS`, redeclarando las colas temporales, y refleja la conectividad (`connected` | `reconnecting`) en `GET /health`. Los eventos publicados mientras el Gateway está desconectado no se recuperan; el frontend los compensa reintentando según `Retry-After`.

### Notificaciones SSE (`internal/sse`)
- **Hub en memoria:** cada cliente de `GET /api/events` se suscribe con un canal con buffer; `Broadcast` difunde sin bloquear (si el buffer de un cliente está lleno, el evento se descarta para ese cliente y se registra).
- **Mapeo:** `catalog.cleaned` → `interactions.available` y `recommendations.ready` → `recommendations.available`, con `data` `{"dataVersion": <versión del catálogo o null>}`.
- **Conexiones de larga duración:** el handler anula con `http.ResponseController` los deadlines de escritura y de lectura del servidor solo para su conexión (sin anular el de lectura, el lector en segundo plano de `net/http` cancelaría la request al vencer `ReadTimeout`). Los middlewares que envuelven el `ResponseWriter` exponen `Unwrap()`, por lo que `Flush` y los deadlines llegan a la conexión real. No hay middleware de timeout sobre las rutas.
- **Keep-alive y cierre:** envía un comentario `: ping` cada 25 s y hace `Flush` tras cada escritura. Termina al cerrarse la conexión del cliente o al apagarse el Gateway: `http.Server.RegisterOnShutdown` cierra el hub, lo que finaliza cada stream y permite que `Shutdown` complete.

---

## 4. Pruebas

### Tests unitarios y de contrato HTTP (sin Docker)
```bash
cd services/api-gateway
gofmt -l .
go vet ./...
go test -v ./...
```

Cubren el ruteo y la validación de borde de cada endpoint, la propagación de `423` con `Retry-After`, el hub SSE (difusión, baja de clientes, cierre), el handler SSE (headers, preámbulo, formato de eventos, desconexión, supervivencia a `ReadTimeout`/`WriteTimeout`, cierre en `Shutdown`) y el `Ack`/`Nack` de mensajes.

### Test de integración real contra RabbitMQ
Requiere un broker RabbitMQ accesible (por defecto `amqp://starflix:starflix@127.0.0.1:5672/`, configurable vía `TEST_RABBITMQ_URL`). Publica eventos en el exchange, por lo que conviene usar un broker descartable y no el del stack en uso:

```bash
cd services/api-gateway
go test -tags=integration -v ./internal/messaging/...
```

---

## 5. Referencias

- Ver [contrato-http.md](contrato-http.md) para detalles sobre endpoints, el contrato SSE, validaciones de borde, formato de errores y variables de entorno.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre los contratos globales REST y de mensajería de Starflix.
- Ver [api-gateway.md](../../../docs/specs/api-gateway.md) para detalles sobre los requerimientos verificables del API Gateway.
- Ver [ciclo-vida.md](../../../docs/specs/ciclo-vida.md) para detalles sobre el arranque en frío, arranque en caliente y disponibilidad progresiva.
