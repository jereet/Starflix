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
| `GET /api/users?q&limit` | `GET /internal/users?q&limit` | `catalog-service` |
| `GET /api/users/{userId}/reviews?minRating&limit` | `GET /internal/users/{userId}/reviews?minRating&limit` | `catalog-service` |
| `GET /api/recommendations?userId&limit` | `GET /internal/recommendations?userId&limit` | `recommendation-service` |
| `GET /api/movies/{id}/similar` | `GET /internal/movies/{id}/similar` | `recommendation-service` |
| `GET /api/interactions?movieId&userId` | `GET /internal/interactions?movieId&userId` | `interaction-service` |
| `POST /api/interactions` | `POST /internal/interactions` | `interaction-service` |
| `GET /api/events` | — *(SSE emitido por el gateway)* | `api-gateway` |
| `GET /api/audit/summary` | `GET /internal/audit/summary` | `cleaning-service` |
| `GET /api/audit/entries?type&page&limit` | `GET /internal/audit/entries?type&page&limit` | `cleaning-service` |
| `POST /api/ai/translate` | `POST /internal/ai/translate` | `ai-service` |

El asistente conversacional (chat) está fuera del alcance de la entrega: no existe `POST /api/ai/chat` (el `api-gateway` responde `404 ROUTE_NOT_FOUND`).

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
- **`423` con `Retry-After`:** toda respuesta `423` incluye el header `Retry-After: 10` (segundos). El `api-gateway` lo retransmite sin cambios.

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

### Contrato de `GET /api/interactions?movieId&userId`

Devuelve la reseña vigente del usuario sobre la película. Solo se valida el formato de ambos identificadores, no la existencia de la película.

- `200 {"review": Review | null}`: `null` si el usuario todavía no reseñó la película. `Review` tiene la misma forma que los elementos de `GET /api/movies/{id}/reviews`.
- `423 SYSTEM_NOT_READY` + `Retry-After: 10` mientras la curación no finalizó.
- `400 BAD_USER_INPUT` ante `movieId` o `userId` malformados: el `api-gateway` los rechaza en el borde sin reenviar la solicitud. La API interna de `interaction-service` responde `400 INVALID_USER_ID` / `INVALID_MOVIE_ID` en el mismo caso.

### Contrato de `GET /api/users/{userId}/reviews?minRating&limit`

Reseñas de un usuario con calificación mínima, pensadas para los rieles “Porque te gustó…” de la home. `catalog-service` las lee de `Repository` (query `reviewsByUser`) y es agnóstico del estado del sistema: nunca responde `423`.

| Parámetro | Regla | Default |
|---|---|---|
| `userId` (path) | `usr_0001`–`usr_2000` | — |
| `minRating` | Entero entre 1 y 5; solo reseñas con `rating >= minRating` | `1` |
| `limit` | Entero entre 1 y 100 | `10` |

- `200 {"items": UserReview[]}`: `UserReview` tiene la misma forma que los elementos de `GET /api/movies/{id}/reviews` más `movieTitle` (string). Orden: `rating` descendente, luego fecha descendente. Se omiten reseñas cuya película ya no existe en el catálogo. Un usuario sin reseñas que cumplan el filtro devuelve `{"items": []}`.
- `400 BAD_USER_INPUT` ante `userId`, `minRating` o `limit` inválidos (el `api-gateway` los rechaza en el borde).

### Parámetro `limit` de `GET /api/recommendations`

`limit` es opcional (entero 1..100 validado en el `api-gateway`); `recommendation-service` aplica su propio máximo (`max_limit`, 50 por defecto) y su default (12). La home pide `limit=30` populares para elegir al azar las 10 del carrusel.

### Contrato de `GET /api/events` (Server-Sent Events)

Canal `text/event-stream` que el `api-gateway` mantiene abierto con cada navegador para avisar hitos del ciclo de vida. El frontend no habilita secciones al recibirlos: solo muestra un aviso para recargar la página.

| Evento SSE | Origen en RabbitMQ | `data` |
|---|---|---|
| `interactions.available` | `catalog.cleaned` | `{"dataVersion": string \| null}` |
| `recommendations.available` | `recommendations.ready` | `{"dataVersion": string \| null}` |

- Al conectar se envía `retry: 5000`; cada 25 s se envía el comentario `: ping` como keep-alive.
- Los eventos no se reproducen: un navegador que se conecta después de un hito no lo recibe. Por eso el frontend complementa el SSE reintentando en segundo plano, según `Retry-After`, los endpoints que respondieron `423`.

### Contrato de `POST /api/ai/translate`

Acepta `text` (modo individual) o `texts` (modo lote). El frontend usa siempre el modo lote, tanto para la sinopsis (corta y extendida, `contentType: "synopsis"`) como para las reseñas visibles (`contentType: "review"`). El `api-gateway` valida en el borde que el cuerpo sea un único objeto JSON (máximo 64 KiB), que haya idioma destino y que `text` o `texts` no estén vacíos, y reenvía el JSON sin cambios a `POST /internal/ai/translate`. `ai-service` es agnóstico del estado del sistema: nunca responde `423`.

| Campo | Tipo | Regla |
|---|---|---|
| `text` | string | Modo individual. No vacío tras `trim`; máximo 4000 caracteres. Excluyente con `texts`. |
| `texts` | string[] | Modo lote. Entre 1 y 50 cadenas no vacías de hasta 4000 caracteres. Excluyente con `text`. |
| `targetLanguage` | string | Obligatorio (alias `target_language` o `language`). `es`, `en`, `pt`, `fr`, `de` o `it`; acepta variantes regionales (`es-AR` → `es`). |
| `sourceLanguage` | string | Opcional. Si coincide con el destino, devuelve los textos sin cambios y sin llamar al LLM (`cached: false`). |
| `contentType` | string | Opcional: `synopsis`, `review` o `generic` (default). |
| `movieTitle` | string | Opcional. Título original que el modelo debe conservar sin traducir. |
| `preserveTitle` | boolean | Opcional, default `true`. |

Request y respuesta `200` en modo individual:

```json
{"text": "A thief who steals corporate secrets...", "targetLanguage": "es", "contentType": "synopsis", "movieTitle": "Inception", "preserveTitle": true}
```

```json
{"translatedText": "Un ladrón que roba secretos corporativos...", "targetLanguage": "es", "cached": false, "model": "gemini-3.5-flash-lite"}
```

Request y respuesta `200` en modo lote (`translations` respeta el orden 1:1 de `texts`; `cachedCount` cuenta los elementos servidos desde la caché `translations`):

```json
{"texts": ["Great movie!", "Too long."], "targetLanguage": "pt", "contentType": "review", "movieTitle": "Inception"}
```

```json
{"translations": [{"translatedText": "Ótimo filme!", "cached": true}, {"translatedText": "Longo demais.", "cached": false}], "targetLanguage": "pt", "cachedCount": 1, "model": "gemini-3.5-flash-lite"}
```

Errores (formato uniforme):

| HTTP | `error.code` | Origen | Cuándo |
|---|---|---|---|
| `400` | `BAD_USER_INPUT` | `api-gateway` o `ai-service` | JSON inválido, sin idioma o sin textos, `text` y `texts` a la vez, idioma no soportado, lote mayor a 50 o texto mayor a 4000 caracteres. |
| `503` | `LLM_UNAVAILABLE` | `ai-service` | Falta `GEMINI_API_KEY`, Gemini rechaza la solicitud o se agotan los reintentos ante `429`/`5xx`/timeouts/respuestas inválidas. Incluye `Retry-After: 10`, que el Gateway retransmite. |
| `503` | `UPSTREAM_UNAVAILABLE` | `api-gateway` | `ai-service` no responde dentro de `AI_UPSTREAM_TIMEOUT_MS` (30 s), está caído o devuelve un `5xx` no estructurado. Sin `Retry-After`; mensaje: “El servicio de inteligencia artificial no está disponible temporalmente. Intentá nuevamente.” |
| `500` | `INTERNAL_ERROR` | `ai-service` | Error inesperado, sin detalles internos. |

Un fallo de `Repository` al leer o guardar la caché no produce error: la traducción se devuelve igual. El frontend, ante cualquier error, conserva el texto original y muestra un aviso.

---

## 2. Contratos de Eventos (RabbitMQ)

Se utiliza el exchange **`starflix.events`** (tipo `topic`, durable) con exactamente dos colas durables, reservadas a los consumidores que no pueden perder mensajes:

| Cola durable | Routing key | Productor | Consumidor | Uso |
|---|---|---|---|---|
| `interactions` | `interaction.created` | `interaction-service` | `interaction-worker` | Ingesta de una interacción validada. |
| `catalog.cleaned` | `catalog.cleaned` | `cleaning-service` | `recommendation-service` | Fin de la curación: dispara la indexación. |

Los consumidores que solo necesitan enterarse de un hito mientras están conectados usan **colas temporales exclusivas** (nombre generado por el broker, no durables, `auto-delete`) enlazadas a la routing key. No compiten con la cola durable: cada una recibe su propia copia del evento.

| Evento (routing key) | Productor | Consumidores con cola temporal | Uso |
|---|---|---|---|
| `catalog.cleaned` | `cleaning-service` | `interaction-service`, `api-gateway` | Habilitar votos; avisar por SSE. |
| `recommendations.ready` | `recommendation-service` | `api-gateway` | Avisar por SSE que el recomendador está operativo. |

`recommendations.ready` no tiene cola durable: se publica en el exchange y lo reciben solo los consumidores conectados en ese momento.

**Regla para consumidores con cola temporal que además leen estado:** primero declaran, enlazan y consumen su cola temporal; después leen el estado persistido (`systemState` vía `Repository`) y lo vuelven a leer tras cada reconexión. Así ningún evento cae en la ventana entre la lectura y la suscripción.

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
- Se publica en el exchange sin cola durable propia (ver arriba).
- `messageId`: `rec-ready-<uuid4>`, distinto en cada publicación.
- Se publica solo cuando `recommendation-service` activa un índice nuevo: en arranque en frío tras `catalog.cleaned`, en la auto-recuperación o ante un `dataVersion` distinto del activo. No se publica en arranque en caliente ni ante un `catalog.cleaned` repetido con el mismo `dataVersion`.
- `payload` (camelCase):

| Campo | Tipo | Descripción |
|---|---|---|
| `version` | string | Versión del índice de recomendaciones (`rec-<dataVersion>-<epoch>`). |
| `dataVersion` | string | Versión del catálogo saneado sobre la que se indexó (`data_version` de `catalog.cleaned`). |

```json
{"version":1,"type":"recommendations.ready","occurredAt":"2026-12-08T12:00:00Z","payload":{"version":"rec-run_20261208T200942Z-1796731200","dataVersion":"run_20261208T200942Z"}}
```

---

## 3. Semántica de Ingesta Asincrónica

- `interaction-service` valida rango y formato de la valoración/reseña, valida contra `Repository` que el usuario (`user(id)`) y la película (`movie(id)`) existan; publica en RabbitMQ con *publisher confirms* y responde `202 Accepted` con el comprobante de la interacción encolada (`interactionId`, `status`, `movieId`, `userId`, `rating`, `comment`, `queuedAt`). Códigos de rechazo por `/api/interactions`:
  - Formato inválido (`movie_id`, `user_id`, `rating` o `comment`): `400 BAD_USER_INPUT`, devuelto por el `api-gateway` en el borde sin llegar al servicio. La API interna aplica las mismas reglas con códigos propios (`INVALID_MOVIE_ID`, `INVALID_USER_ID`, `INVALID_RATING`, `INVALID_COMMENT`, `INVALID_BODY`).
  - Usuario bien formado pero inexistente en `users`: `400 USER_NOT_FOUND`.
  - Película inexistente o en cuarentena (`movies_quarantine`): `404 MOVIE_NOT_FOUND`.
- Mientras el catálogo no esté curado, el `interaction-service` responde `423 SYSTEM_NOT_READY` con `Retry-After: 10`; el `api-gateway` solo retransmite esa respuesta.
- `interaction-worker` consume con `ack` manual y persiste la reseña mediante `upsert` por `(user_id, movie_id)` a través de `Repository` (garantizando idempotencia ante reentregas).
- Ante fallas transitorias, el Worker reintenta con backoff (`nack` con `requeue`) sin confirmar el mensaje. La cola `interactions` no usa *dead-letter exchange* ni cola de descarte.

---

## 4. Estado del Sistema y Habilitación Progresiva

Cada servicio expresa su estado en sus propias respuestas; ningún servicio le informa su estado a otro ni existe un estado agregado. Solo `cleaning-service` persiste el estado de la curación en MongoDB (`system_state`, vía `Repository`).

- **Lecturas agnósticas del estado (`catalog-service` y `ai-service`):** entregan siempre los datos vigentes según su interfaz normal, tanto durante la curación en frío como con el catálogo ya saneado, sin consultar `system_state` ni agregar metadatos de curación.
- **Operaciones condicionadas:**
  - `recommendation-service` responde `423 RECOMMENDATIONS_INDEXING` + `Retry-After: 10` hasta tener un índice activo. Construye el índice al consumir `catalog.cleaned` (o, si arranca sin artefactos y `systemState` ya informa `done`, por auto-recuperación) y lo conserva en su volumen `recommendation_data`. Publica `recommendations.ready` solo cuando activa un índice nuevo; en arranque en caliente no republica.
  - `interaction-service` responde `423 SYSTEM_NOT_READY` + `Retry-After: 10` hasta que la curación finaliza. Se entera por `catalog.cleaned` (cola temporal) o, en arranque en caliente, leyendo `systemState` en `Repository` según la regla de la sección 2.
- **`api-gateway`:** proxy sin estado. Retransmite las respuestas (incluidos `423` y `Retry-After`) y traduce `catalog.cleaned` y `recommendations.ready` en eventos SSE de `GET /api/events`.
- **Frontend:** descubre el estado por las respuestas `423`. Oculta o deshabilita la sección bloqueada y muestra un aviso de espera. Cuando llega el evento SSE, o cuando un reintento en segundo plano según `Retry-After` responde `2xx`, muestra un aviso para recargar la página. No cambia el layout por su cuenta.

---

## 5. Contrato Interno de Persistencia (Repository)

Los microservicios de `backend_net` que requieren leer o escribir datos (`catalog-service`, `interaction-service`, `interaction-worker`, `recommendation-service`, `cleaning-service`, `ai-service`) se comunican exclusivamente con `repository` (nunca directo a MongoDB) mediante:

- **`POST /internal/graphql`:** interfaz GraphQL centralizada para consultas tipadas, barridos por cursor, lecturas crudas en Extended JSON y mutaciones de curación, interacciones, estado, auditoría y caché de traducciones.
- **`POST /internal/mcp`:** servidor `Repository MCP` (Streamable HTTP) para que el orquestador de `cleaning-service` lea lotes y aplique las decisiones del LLM ya validadas, con guardrails y auditoría automática.
- **`GET /health`:** verificación de disponibilidad y conectividad con MongoDB (`200` / `503`).

Ver [contrato-graphql.md](../../services/repository/docs/contrato-graphql.md) para detalles sobre el schema SDL, queries, mutations y códigos de error, y [contrato-mcp.md](../../services/repository/docs/contrato-mcp.md) para detalles sobre las herramientas y guardrails de `Repository MCP`.

---

## Referencias

- Ver [componentes.md](componentes.md) para detalles sobre las responsabilidades de cada microservicio participante.
- Ver [api-gateway.md](../specs/api-gateway.md) para detalles sobre requerimientos verificables de ruteo, validación y notificaciones del Gateway.
- Ver [interacciones.md](../specs/interacciones.md) para detalles sobre requerimientos verificables de ingesta asincrónica en la cola `interactions`.
- Ver [ciclo-vida.md](../specs/ciclo-vida.md) para detalles sobre requerimientos verificables de arranque en frío, arranque en caliente y disponibilidad progresiva.
