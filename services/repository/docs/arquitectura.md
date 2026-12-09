# Arquitectura Interna de `repository`

Diseño e implementación del microservicio **`repository`**, única puerta de acceso hacia MongoDB (`peliculas-proyectos`) en `data_net`.

---

## 1. Estructura del servicio

```text
services/repository/
├── Dockerfile
├── pyproject.toml
├── app/
│   ├── config.py                    # Variables de entorno (Settings)
│   ├── db.py                        # DatabaseManager sobre AsyncMongoClient
│   ├── errors.py                    # Taxonomía uniforme de GraphQLError
│   ├── scalars.py                   # ExtendedJSON (relaxed) + ObjectId/ISO/userId
│   ├── pagination.py                # Paginación offset/cursor y proyección desde Info
│   ├── schema.py                    # Composición Query + Mutation + QueryDepthLimiter
│   ├── main.py                      # FastAPI lifespan, /health, /internal/graphql y /internal/mcp
│   ├── domains/
│   │   ├── movies/                  # Catálogo, rawMovies, curación y cuarentena
│   │   ├── reviews_users/           # Reseñas, upsertReview, rawReviews y users
│   │   └── ops/                     # system_state, audit_logs, translations e índices
│   └── mcp/
│       ├── context.py               # MCPContext y límites de lote
│       ├── contract_checks.py       # Filtros MongoDB agnósticos de violación de contrato
│       ├── schemas.py               # Modelos Pydantic compactos de I/O MCP
│       ├── server.py                # FastMCP(stateless_http=True) en /internal/mcp
│       └── tools/                   # diagnostics, movies_curation, reviews_curation
└── tests/
    ├── unit/                        # Mapeadores, enums, idempotencia y guardrails MCP
    └── integration/                 # GraphQL HTTP, cliente MCP y dataset semilla real
```

---

## 2. Decisiones clave de diseño

### 2.1 Doble vista: dominio tipado vs. `ExtendedJSON` crudo
Durante el arranque en frío, `movies` y `reviews` contienen anomalías de tipo reales (`year: "2015è"`, `runtime: "120 min"`, `genres: "Action, Drama"`, `imdb.votes: "1,208"`, `rating: "4"`, `date: "yesterday"` o epoch ms). Para compatibilizar el tipado estricto de GraphQL con la disponibilidad temprana y la curación:
1. **Lecturas tipadas (`movies`, `movie`, `reviewsByMovie`, `reviewsByUser`, `review`, `reviewsCursor`):** usan mapeadores defensivos en memoria (`map_movie`, `map_review`) sin mutar MongoDB. Convierten representaciones triviales (p. ej. `"1994"` → `1994`, `"Action, Drama"` → `["Action", "Drama"]`) y degradan valores corruptos a `null` o `[]`, evitando fallos de serialización antes de la curación.
2. **Lecturas crudas (`rawMoviesBatch`, `rawMovie`, `rawReviewsBatch`):** exponen el escalar `ExtendedJSON` serializado con `bson.json_util` (*relaxed*), preservando `{"$oid": ...}` y `{"$date": ...}`. Así `cleaning-service` distingue con exactitud un `Date` BSON real de un `string` ISO.

### 2.2 Proyección MongoDB automática desde GraphQL
`extract_mongo_projection` inspecciona `info.selected_fields` y traduce únicamente los campos solicitados por cada consumidor a un diccionario `projection` de PyMongo. Por ejemplo, cuando `recommendation-service` consulta `reviewsCursor` pidiendo solo `id`, `movieId`, `userId` y `rating`, MongoDB omite `comment`, `user_name` y `user_email`. Ante fragmentos o selecciones no mapeadas, cae de forma segura a documento completo (`None`).

### 2.3 Paginación dual (offset y cursor)
- **Offset (`page`, `limit <= 100`):** para vistas paginadas de usuario (`movies`, `reviewsByMovie`, `auditEntries`, `quarantinedMovies`), retornando metadatos `total`, `totalPages`, `hasNextPage` y `hasPrevPage`.
- **Cursor por `_id` (`afterId`, `limit <= 5000`):** para barridos completos de `recommendation-service` y `cleaning-service` en `O(log N)` usando el índice `_id_`.

### 2.4 Mutaciones en lote e idempotencia
- `bulkCurateMovies` y `bulkCurateReviews` aplican lotes de parches vía `bulk_write(..., ordered=False)`. Los inputs distinguen `strawberry.UNSET` (campo omitido, no se modifica) de `None` explícito (se persiste `null` en MongoDB). El `movieId` de `ReviewCurationPatchInput` reasigna una reseña a otra película: no admite `null` y cada destino debe existir en `movies` (si no, `NOT_FOUND` y no se escribe nada del lote).
- `quarantineMovies` respalda primero los documentos en `movies_quarantine` con `ReplaceOne(..., upsert=True)` y recién después ejecuta `delete_many` en `movies`, tolerando reintentos sin pérdida ni duplicación.
- `insertAuditLogs` genera `_id` determinista (usando `idempotencyKey` o SHA-256 de `runId|collection|documentId|anomalyType|field`) con `ReplaceOne(..., upsert=True)`.
- `updateCurationState` opera con `$set` en *dot-notation* sobre `_id: "global"` en `system_state`, permitiendo a `cleaning-service` actualizar transiciones parciales (`status`, `startedAt`, `finishedAt`, `metrics`, `dataVersion`) sin pisar los campos omitidos.

### 2.5 Materialización perezosa de `users`
Como el dataset semilla no incluye colección `users`, la primera lectura a `users` o `user` (para un identificador válido en `usr_0001`–`usr_2000`) materializa la colección `users` completa (si todavía está vacía) mediante agregación sobre `reviews`, excluyendo explícitamente valores anómalos (`""` y `"usr_0000"`). `materializeUsers` permite reconstruirla explícitamente tras la curación.

### 2.6 Resiliencia, seguridad interna e índices post-curación
- **Arranque no bloqueante:** `AsyncMongoClient` no aborta el proceso si MongoDB demora en responder; `/health` devuelve `503` (`DATABASE_UNAVAILABLE`) hasta que `ping()` responde `200`.
- **Límite de profundidad y regex seguro:** `QueryDepthLimiter(max_depth=6)` y escapado de búsqueda con `re.escape(q)`.
- **Índice único en `reviews`:** `ensurePostCurationIndexes` crea `{ user_id: 1, movie_id: 1 }` (`unique=True`) y captura `DuplicateKeyError` devolviendo `extensions.code = "CONFLICT"` si se invocara antes de consolidar duplicados.

### 2.7 `Repository MCP` en `/internal/mcp`
Montado dentro del mismo proceso FastAPI (`FastMCP` con transporte **Streamable HTTP** `stateless_http=True`, encadenando `session_manager.run()` dentro del `lifespan` principal y configurando `TransportSecuritySettings` para `repository:*` en `backend_net`). Expone 8 herramientas orientadas a lotes acotados (`<= 100`), detección de anomalías agnóstica del dataset semilla (contrato BSON, rangos de dominio, señales estadísticas y relaciones), guardrails por ítem en inferencias y captura automática de `before` + escritura acoplada en `audit_logs`.

---

## 3. Verificación y pruebas

Suite en `services/repository/tests/`:
- **Unitarios (`tests/unit/`):** anomalías de mapeo de `movies` y `reviews`, diferenciación `bool`/`int`, serialización de enums en minúsculas, claves de idempotencia, preservación de campos omitidos en `system_state` y guardrails de `Repository MCP`.
- **Integración aislada (`tests/integration/`):** ejecutados vía ASGI/HTTP (`/internal/graphql` y cliente oficial `streamable_http_client` sobre `/internal/mcp`) contra base temporal `peliculas-proyectos-test` en MongoDB real.
- **Integración sobre dataset semilla (`tests/integration/test_real_seed_dataset.py` y `tests/integration/test_mcp_real_seed_dataset.py`):** barrido completo de las 19.842 películas y 61.488 reseñas reales en `peliculas-proyectos`, más diagnóstico MCP verificando detección de las 928 reseñas sin rating, 350 huérfanas, 459 usuarios inválidos y 458 grupos de votos duplicados.

---

## 4. Referencias

- Ver [contrato-graphql.md](contrato-graphql.md) para el contrato SDL, queries, mutations y códigos de error.
- Ver [contrato-mcp.md](contrato-mcp.md) para el transporte Streamable HTTP, las 8 herramientas MCP y sus guardrails.
- Ver [../../../docs/datos/modelo-datos.md](../../../docs/datos/modelo-datos.md) para el esquema de colecciones e índices de MongoDB.
- Ver [../../../docs/datos/inicializacion-mongodb.md](../../../docs/datos/inicializacion-mongodb.md) para el montaje y ciclo de vida del contenedor `mongodb`.
