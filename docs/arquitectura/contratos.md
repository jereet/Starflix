# Contratos de Comunicación (REST y Eventos)

Contratos HTTP, de mensajería y de estado entre el frontend, el API Gateway y los microservicios del sistema.

---

## 1. Contratos REST (API Gateway)

Toda comunicación desde el frontend pasa por el `api-gateway` bajo el prefijo `/api` en formato JSON y se enruta al servicio interno correspondiente bajo `/internal/*`:

| Endpoint público (`api-gateway`) | Endpoint interno | Servicio destino |
|---|---|---|
| `GET /api/movies?page&limit&q&genre` | `GET /internal/movies?page&limit&q&genre` | `catalog-service` |
| `GET /api/movies/{id}` | `GET /internal/movies/{id}` | `catalog-service` |
| `GET /api/movies/{id}/reviews?page&limit` | `GET /internal/movies/{id}/reviews?page&limit` | `catalog-service` |
| `GET /api/users?q` | `GET /internal/users?q` | `catalog-service` |
| `GET /api/recommendations?userId` | `GET /internal/recommendations?userId` | `recommendation-service` |
| `GET /api/movies/{id}/similar` | `GET /internal/movies/{id}/similar` | `recommendation-service` |
| `POST /api/interactions` | `POST /internal/interactions` | `interaction-service` |
| `GET /api/system/status` | — *(resuelto por el gateway)* | `api-gateway` |
| `GET /api/audit/summary` | `GET /internal/audit/summary` | `cleaning-service` |
| `GET /api/audit/entries?type&page&limit` | `GET /internal/audit/entries?type&page&limit` | `cleaning-service` |
| `POST /api/ai/translate` | `POST /internal/ai/translate` | `ai-service` |
| `POST /api/ai/chat` | `POST /internal/ai/chat` | `ai-service` |

### Convenciones HTTP
- **Operaciones internas:** los microservicios exponen sus rutas internas bajo `/internal/*` y un endpoint `/health`; ninguna ruta interna se publica al host.
- **Formato uniforme de errores:**

```json
{
  "error": {
    "code": "...",
    "message": "..."
  }
}
```

- **Códigos de error estándar:** `400` (entrada inválida), `404` (recurso inexistente), `409` (conflicto), `423` (funcionalidad bloqueada por estado del sistema), `503` (servicio no disponible).

---

## 2. Contratos de Eventos (RabbitMQ)

Se utiliza el exchange **`starflix.events`** (tipo `topic`, durable) con colas durables:

| Cola | Origen / Trigger | Productor | Consumidor |
|---|---|---|---|
| `interactions` | Routing key `interaction.created` | `interaction-service` | `interaction-worker` |
| `catalog.cleaned` | Fin de curación del catálogo | `cleaning-service` | `recommendation-service`, `api-gateway` |
| `recommendations.ready` | Recomendador operativo | `recommendation-service` | `api-gateway` |

### Formato del mensaje
- Mensajes persistentes (`delivery_mode=2`) con `messageId` para idempotencia.
- Sobre JSON versionado:

```json
{
  "version": 1,
  "type": "...",
  "occurredAt": "ISO-8601",
  "payload": {}
}
```

---

## 3. Semántica de Ingesta Asincrónica

- `interaction-service` valida rango y formato de la valoración/reseña, verifica la existencia de película y usuario, publica en RabbitMQ con *publisher confirms* y responde `202 Accepted` con un `interactionId`.
- `interaction-worker` consume con `ack` manual y persiste la reseña mediante `upsert` por `(user_id, movie_id)` a través de `Repository` (garantizando idempotencia ante reentregas).

---

## 4. Estado del Sistema y Habilitación Progresiva

`api-gateway` actúa como intermediario sin acceso a `Repository`, y solo `cleaning-service` persiste su estado de curación en MongoDB (`system_state`):

- **Lecturas desacopladas del estado (`catalog-service` y `ai-service`):** entregan siempre los datos vigentes en MongoDB según su interfaz normal, tanto durante la curación en frío como una vez saneado el catálogo, sin consultar `system_state`.
- **Operaciones condicionadas (`recommendation-service` e `interaction-service`):** devuelven `423` mientras su condición operativa no esté cumplida (`recommendation-service` conserva su propio estado mediante los artefactos de su volumen `recommendation_data`; `interaction-service` habilita nuevos votos cuando la curación finaliza, enterándose por `catalog.cleaned` en RabbitMQ o consultando el estado HTTP de `cleaning-service` al iniciar).
- **Estado agregado en `api-gateway` (`GET /api/system/status`):** el Gateway mantiene el estado operativo en memoria para que el frontend habilite controles progresivamente sin recarga manual. En arranque en frío actualiza esa memoria al consumir `catalog.cleaned` y `recommendations.ready` en RabbitMQ; en arranque en caliente o tras un reinicio propio la inicializa consultando el estado HTTP de `cleaning-service` y `recommendation-service`.

---

## 5. Contrato Interno de Persistencia (Repository)

Los microservicios de `backend_net` que requieren leer o escribir datos (`catalog-service`, `interaction-service`, `interaction-worker`, `recommendation-service`, `cleaning-service`, `ai-service`) se comunican exclusivamente con `repository` (nunca directo a MongoDB) mediante:

- **`POST /internal/graphql`:** interfaz GraphQL centralizada para consultas tipadas, barridos por cursor, lecturas crudas en Extended JSON y mutaciones de curación, interacciones, estado, auditoría y caché de traducciones.
- **`POST /internal/mcp`:** servidor `Repository MCP` (Streamable HTTP) para que el agente LLM de `cleaning-service` diagnostique anomalías y ejecute curación semántica con guardrails y auditoría automática.
- **`GET /health`:** verificación de disponibilidad y conectividad con MongoDB (`200` / `503`).

Ver [contrato-graphql.md](../../services/repository/docs/contrato-graphql.md) para detalles sobre el schema SDL, queries, mutations y códigos de error, y [contrato-mcp.md](../../services/repository/docs/contrato-mcp.md) para detalles sobre las herramientas y guardrails de `Repository MCP`.

---

## Referencias

- Ver [componentes.md](componentes.md) para detalles sobre las responsabilidades de cada microservicio participante.
- Ver [api-gateway.md](../specs/api-gateway.md) para detalles sobre requerimientos verificables de ruteo, validación y notificaciones del Gateway.
- Ver [interacciones.md](../specs/interacciones.md) para detalles sobre requerimientos verificables de ingesta asincrónica en la cola `interactions`.
- Ver [ciclo-vida.md](../specs/ciclo-vida.md) para detalles sobre requerimientos verificables de arranque en frío, arranque en caliente y disponibilidad progresiva.
