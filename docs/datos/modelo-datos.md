# Modelo de Datos (MongoDB)

Base de datos: **`peliculas-proyectos`**, gestionada de forma centralizada por el microservicio `Repository`.

Ver [dataset.md](dataset.md) para detalles sobre los archivos semilla crudos y sus anomalías exactas.

---

## 1. Colecciones del dataset semilla (curadas)

### `movies` (19.842 documentos crudos)
Campos reales del dataset semilla:
- **Identidad y texto:** `_id` (`ObjectId`), `title` (`string`), `plot` (`string`), `fullplot` (`string`, 98,5 %), `type` (`"movie"` | `"series"`).
- **Metadatos técnicos:** `year` (`int32`, normalizado tras curación), `runtime` (`int32`, normalizado tras curación), `genres` (`array<string>`, normalizado tras curación), `rated` (`string`, 67,2 %), `released` (`Date`, 98,6 %), `lastupdated` (`string`).
- **Créditos y origen:** `cast` (`array<string>`), `directors` (`array<string>`), `writers` (`array<string>`), `languages` (`array<string>`), `countries` (`array<string>`).
- **Media y ratings externos:** `poster` (`string` URL), `imdb` (`{ rating, votes, id }`), `awards` (`{ wins, nominations, text }`), `tomatoes` (`object`, 88,5 %), `metacritic` (`int32`, 39,1 %), `num_mflix_comments` (`int32`, 66,8 %).

### `reviews` (61.488 documentos crudos)
Campos reales del dataset semilla (100 % de presencia):
- `_id` (`ObjectId`)
- `movie_id` (`ObjectId` → referencia a `movies._id`)
- `user_id` (`string`, formato `usr_0001`…`usr_2000`; existen valores anómalos `""` y `"usr_0000"` en crudo)
- `user_name` (`string`, identidad desnormalizada del usuario)
- `user_email` (`string`, identidad desnormalizada del usuario)
- `rating` (`int32` 1–5 o `null` en crudo; normalizado/inferido tras curación)
- `comment` (`string`)
- `date` (`Date`, normalizado desde `Date`/`string`/epoch ms)
- **Campo añadido en nuevas interacciones:** `source` (`"user"` cuando proviene de `POST /api/interactions`; ausente en los documentos del dataset semilla).

---

## 2. Colecciones derivadas / operativas

No existen en el dataset semilla; las crea o mantiene la aplicación a través de `Repository`:

| Colección | Campos principales | Propósito |
|---|---|---|
| `users` *(derivada)* | `_id` (`usr_0001`…`usr_2000`), `displayName` (`user_name`), `email` (`user_email`) | El dataset **no incluye** colección `users`; las identidades vienen desnormalizadas en `reviews`. `Repository` la materializa de forma perezosa e idempotente desde `reviews` cuando la colección está vacía, filtrando estrictamente `usr_0001`…`usr_2000` (y `cleaning-service` la refresca al cerrar la curación). Respalda `GET /api/users` y la validación de usuarios de `interaction-service`. |
| `audit_logs` | `runId`, `anomalyType`, `collection`, `documentId`, `documentLabel`, `field`, `before`, `after`, `reason`, `llm {model, justification, confidence, sourceComment}` (`confidence` se conserva por compatibilidad y siempre es `null`), `status`, `createdAt` | Trazabilidad de correcciones e inferencias de curación (consultable en `/audit`). |
| `system_state` | `_id: "global"`, `curation {status, startedAt, finishedAt, metrics}`, `dataVersion`, `updatedAt` | Persistencia del estado de curación de `cleaning-service` (detección de arranque en caliente y resumen de `/audit`). |
| `translations` | `_id` (SHA-256 determinístico de la versión de clave, el hash del texto, idioma, modelo, `contentType`, `preserveTitle` y `movieTitle` normalizado), `sourceHash` (SHA-256 del texto), `language`, `translated`, `model`, `createdAt` | Caché de traducciones generadas por `ai-service`. |
| `movies_quarantine` | Documento original de `movies` descartado | Resguardo de películas duplicadas o irrecuperables para auditoría. |

---

## 3. Índices

### Iniciales (creados por `dataset/mongo-init.sh`)
- `movies`: `{ title: 1 }`, `{ year: 1 }`
- `reviews`: `{ movie_id: 1 }`, `{ user_id: 1 }`, `{ movie_id: 1, user_id: 1 }` *(no único)*

### Adicionales / post-curación
- `movies`: `{ genres: 1 }` (para filtrado por género).
- `reviews`: índice **único** `{ user_id: 1, movie_id: 1 }` *(crear únicamente **después** de consolidar los 458 pares duplicados del dataset crudo)*.
- `audit_logs`: `{ anomalyType: 1 }`, `{ runId: 1 }`.

---

## Referencias

- Ver [dataset.md](dataset.md) para detalles sobre el esquema crudo y las anomalías del dataset semilla.
- Ver [componentes.md](../arquitectura/componentes.md) para detalles sobre el microservicio `Repository` y `Repository MCP`.
- Ver [curacion.md](../specs/curacion.md) para detalles sobre los campos añadidos por el proceso de curación y la cuarentena.
- Ver [auditoria.md](../specs/auditoria.md) para detalles sobre la consulta y visualización de `audit_logs`.
