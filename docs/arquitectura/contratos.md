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

`api-gateway` actúa como intermediario sin estado de negocio y **no** consulta a `Repository`:

- **Respuestas parciales desde los microservicios:** cada microservicio conoce su propio estado operativo. Cuando puede entregar información completa lo hace normalmente; mientras la curación o el armado de recomendaciones siguen en curso, devuelve respuestas parciales indicando explícitamente que lo son (o bloquea operaciones no disponibles con `423`).
- **Notificación de habilitación vía RabbitMQ:** `api-gateway` escucha las colas `catalog.cleaned` y `recommendations.ready` para enterarse de cuándo se habilitan esas funcionalidades por primera vez y exponer ese aviso al frontend (vía `GET /api/system/status`) para que pueda refrescar o habilitar controles sin intervención manual.

---

## 5. Contrato Interno de Persistencia (Repository)

Los microservicios de `backend_net` que requieren leer o escribir datos (`catalog-service`, `interaction-service`, `interaction-worker`, `recommendation-service`, `cleaning-service`, `ai-service`) se comunican exclusivamente con `repository` (nunca directo a MongoDB) mediante:

- **`POST /internal/graphql`:** interfaz GraphQL centralizada para consultas tipadas, barridos por cursor, lecturas crudas en Extended JSON y mutaciones de curación, interacciones, estado, auditoría y caché de traducciones.
- **`GET /health`:** verificación de disponibilidad y conectividad con MongoDB (`200` / `503`).

Ver [contrato-graphql.md](../../services/repository/docs/contrato-graphql.md) para detalles sobre el schema SDL, queries, mutations y códigos de error.

---

## Referencias

- Ver [componentes.md](componentes.md) para detalles sobre las responsabilidades de cada microservicio participante.
- Ver [api-gateway.md](../specs/api-gateway.md) para detalles sobre requerimientos verificables de ruteo, validación y notificaciones del Gateway.
- Ver [interacciones.md](../specs/interacciones.md) para detalles sobre requerimientos verificables de ingesta asincrónica en la cola `interactions`.
- Ver [ciclo-vida.md](../specs/ciclo-vida.md) para detalles sobre requerimientos verificables de arranque en frío, arranque en caliente y disponibilidad progresiva.
