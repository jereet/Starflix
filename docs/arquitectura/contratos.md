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

### Contrato de `POST /api/interactions`

El `api-gateway` valida y normaliza el cuerpo en el borde y lo reenvía sin cambios a `POST /internal/interactions`. El request usa snake_case:

```json
{
  "movie_id": "507f1f77bcf86cd799439011",
  "user_id": "usr_0001",
  "rating": 4,
  "comment": "Muy buena película"
}
```

| Campo | Tipo | Regla |
|---|---|---|
| `movie_id` | string | Obligatorio. ObjectId de 24 caracteres hexadecimales. |
| `user_id` | string | Obligatorio. Identidad `usr_XXXX` entre `usr_0001` y `usr_2000`. |
| `rating` | entero | Obligatorio. Entre 1 y 5. |
| `comment` | string | Opcional. Se aplica `trim`; máximo 2000 caracteres. |

La respuesta `202 Accepted` usa camelCase, conservando el contrato que consume el frontend:

```json
{
  "interactionId": "int_01930b1e-...",
  "status": "queued",
  "movieId": "507f1f77bcf86cd799439011",
  "userId": "usr_0001",
  "rating": 4,
  "comment": "Muy buena película",
  "queuedAt": "2026-12-03T12:34:56Z"
}
```

`status` es siempre `queued`; los campos `movieId`, `userId`, `rating` y `comment` reflejan la interacción normalizada (`comment` es `""` cuando no se envió); `queuedAt` es el instante UTC de recepción con precisión de segundos y coincide con `occurredAt` del evento.

---

## 2. Contratos de Eventos (RabbitMQ)

Se utiliza el exchange **`starflix.events`** (tipo `topic`, durable) con exactamente tres colas durables:

| Cola | Routing key | Productor | Consumidor | Uso |
|---|---|---|---|---|
| `interactions` | `interaction.created` | `interaction-service` | `interaction-worker` | Ingesta de una interacción validada. |
| `catalog.cleaned` | `catalog.cleaned` | `cleaning-service` | `recommendation-service`, `api-gateway` | Fin de la curación del catálogo. |
| `recommendations.ready` | `recommendations.ready` | `recommendation-service` | `api-gateway` | Recomendador operativo. |

**Topología:** el `interaction-service` declara únicamente el exchange; `interaction-worker` declara y enlaza la cola `interactions` con la routing key `interaction.created`. Mientras la cola no exista o no esté enlazada (arranque en frío), la publicación `mandatory` es retornada por el broker y el servicio responde `503 QUEUE_UNAVAILABLE` hasta completar la topología.

### Formato del mensaje
- Mensajes persistentes (`delivery_mode=2`), `Content-Type: application/json` y `messageId` para idempotencia.
- Sobre JSON versionado; `type` coincide con la routing key del evento y `version` es `1`:

```json
{
  "version": 1,
  "type": "...",
  "occurredAt": "ISO-8601",
  "payload": {}
}
```

### Payloads y `messageId` por evento

#### `interaction.created`
- `messageId`: `interaction_id`.
- `payload`:

| Campo | Tipo | Descripción |
|---|---|---|
| `interaction_id` | string | Identificador `int_<uuid>` generado por el servicio. |
| `user_id` | string | Identidad `usr_XXXX`. |
| `movie_id` | string | ObjectId de la película. |
| `rating` | entero | Calificación de 1 a 5. |
| `comment` | string \| null | Reseña opcional (`trim`, máximo 2000 caracteres). |
| `created_at` | string ISO-8601 | Momento de recepción. |

#### `catalog.cleaned`
- `messageId`: `catalog.cleaned:<data_version>` (la versión es el `runId` de la curación, por lo que una republicación del mismo resultado es deduplicable).
- Se publica una única vez por curación, al alcanzar el estado `done`; nunca en `degraded`.
- `payload`:

| Campo | Tipo | Descripción |
|---|---|---|
| `status` | string | Siempre `"done"`. |
| `data_version` | string | Versión del catálogo saneado (igual a `run_id`). |
| `run_id` | string | Identificador de la corrida de curación registrada en `audit_logs`. |
| `started_at` | string ISO-8601 \| null | Inicio de la curación. |
| `finished_at` | string ISO-8601 | Momento en que finalizó la curación. |
| `metrics` | object | Totales por fase (correcciones, bajas, cuarentena, inferencias). |

#### `recommendations.ready`
Completar al implementar el recomendador.
<!--
- `messageId`: `recommendations.ready:<recommendation_version>`.
- `payload`:

| Campo | Tipo | Descripción |
|---|---|---|
| `data_version` | string | Versión del catálogo sobre la que se indexó. |
| `recommendation_version` | string | Versión del índice de recomendaciones. |
| `indexed_at` | string ISO-8601 | Momento en que finalizó la indexación inicial. |
-->

---

## 3. Semántica de Ingesta Asincrónica

- `interaction-service` valida rango y formato de la valoración/reseña, valida que `user_id` pertenezca al conjunto fijo `usr_0001`–`usr_2000` (validación local) y que la película exista en `catalog-service`; publica en RabbitMQ con *publisher confirms* y responde `202 Accepted` con el comprobante de la interacción encolada (`interactionId`, `status`, `movieId`, `userId`, `rating`, `comment`, `queuedAt`). Cualquier identidad inválida —malformada o fuera del conjunto— se rechaza con `400`.
- Mientras el catálogo no esté curado, el `interaction-service` responde `423 SYSTEM_NOT_READY`; el `api-gateway` solo retransmite esa respuesta.
- `interaction-worker` consume con `ack` manual y persiste la reseña mediante `upsert` por `(user_id, movie_id)` a través de `Repository` (garantizando idempotencia ante reentregas).
- Ante fallas transitorias, el Worker reintenta con backoff (`nack` con `requeue`) sin confirmar el mensaje. La cola `interactions` no usa *dead-letter exchange* ni cola de descarte.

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
