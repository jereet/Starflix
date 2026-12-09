# Contrato de `Repository MCP`

Interfaz **Model Context Protocol (MCP)** expuesta por **`repository`** en `backend_net` para que el agente LLM de **`cleaning-service`** diagnostique anomalías y ejecute curación semántica con garantías estrictas de integridad y auditoría automática.

---

## 1. Transporte y endpoint

- **URL interna (Docker `backend_net`):** `http://repository:8000/internal/mcp`
- **Protocolo:** MCP **Streamable HTTP** (`FastMCP`, `stateless_http=True`, `json_response=True`)
- **Seguridad de transporte:** `TransportSecuritySettings` habilitado para `repository:*`, `localhost:*`, `127.0.0.1:*` y `test:*`.
- **Tope de lote por llamada:** `mcp_max_batch_size = 100` (configurable por entorno vía `MCP_MAX_BATCH_SIZE`).

---

## 2. Catálogo de herramientas (8 Tools)

### 2.1 Diagnóstico y lectura exclusiva de anomalías

1. **`get_curation_snapshot()`**
   - Devuelve `curation_status`, `movies_total`, `reviews_total` y conteos de violaciones de contrato en `movies` (`title_whitespace`, `invalid_year`, `invalid_runtime`, `invalid_genres`, `invalid_imdb_rating`, `invalid_imdb_votes`, `duplicate_groups`) y `reviews` (`orphan_reviews`, `invalid_user_reviews`, `duplicate_vote_groups`, `invalid_dates`, `out_of_range_or_string_ratings`, `suspicious_comments`, `unrated_reviews`).
2. **`discover_anomalous_values(target, limit=40)`**
   - `target`: `"movie_year" | "movie_runtime" | "movie_genres" | "movie_imdb_rating" | "review_date" | "review_rating" | "review_suspicious_comment"`.
   - Agrupa valores distintos que violan el contrato de tipo/rango o comentarios semilla (`source != "user"`) con señales estructurales/estadísticas (vacío, sin alfanuméricos, `< 10` caracteres o repetido `>= 3` veces), retornando `{ raw_value, bson_type, count, sample_ids }`.
3. **`get_anomalous_movies_batch(focus="field_violations", limit=25, after_id=None)`**
   - `focus="field_violations"`: cursor por `_id` de películas que violan algún campo del contrato (`{ id, title, violations, raw_fields }`).
   - `focus="duplicate_groups"`: cursor por clave normalizada `(title, year)` de grupos con candidatos duplicados (`{ key, candidates }`).
4. **`get_suspicious_reviews_batch(focus="suspicious_comments", limit=30, after_id=None)`**
   - Cursor por `_id` de reseñas semilla (`source != "user"`) con comentarios sospechosos (`focus="suspicious_comments"`) o fechas fuera de `BSON Date` (`focus="invalid_dates"`).
5. **`get_unrated_reviews_batch(limit=25, after_id=None)`**
   - Cursor por `_id` de reseñas con `rating: null`, proyectadas de forma compacta y enriquecidas con `movie_title` (`{ items: [{ id, movie_title, comment }], next_cursor, has_more }`).
6. **`search_catalog_movies(query, limit=5)`**
   - Búsqueda de contexto sobre el catálogo real (`limit` en `1..20`), devolviendo `{ id, title, year, runtime, genres, directors, plot }`.

### 2.2 Escritura controlada con guardrails y auditoría automática

7. **`apply_review_inferences(run_id, model, decisions, purge_exact_comments=None)`**
   - `decisions` (hasta 100 ítems):
     - `action="infer_rating"`: exige `rating` entero `1..5` (rechaza `bool`, floats o fuera de rango en `rejected: invalid_rating_range`) y protege votos previos (`rejected: already_rated` si MongoDB ya tiene un rating válido `1..5`). Actualiza `reviews.rating` y genera `audit_logs` con `status="inferred"`, `anomalyType="llm_rating_inference"` y `sourceComment` real leído desde MongoDB.
     - `action="remove_review"`: elimina físicamente la reseña de `reviews` y registra `audit_logs` con `status="removed"` y `before` real.
   - `purge_exact_comments`: elimina reseñas semilla (`source != "user"`) cuyo `comment` coincida exactamente con patrones basura confirmados y escribe un `audit_log` (`spam_review`, `status="removed"`) por cada documento eliminado.
8. **`apply_movie_curation_decisions(run_id, model=None, fixes=None, quarantine=None)`**
   - `fixes`: valida cada `new_value` contra el contrato del campo (`year ∈ [1888, año en curso (UTC)] | null`, `runtime ∈ [1, 600] | null`, `genres` lista limpia no vacía, `imdb_rating ∈ [0, 10] | null`, `imdb_votes >= 0 | null`, `title` normalizado), captura `before` desde MongoDB, delega en `bulk_curate_movies` y escribe `audit_logs` (`status="fixed"`).
   - `quarantine`: valida `duplicate_movie_id != canonical_movie_id` y existencia de ambos documentos, delega en `quarantine_movies` y escribe `audit_logs` (`anomalyType="duplicate_movie"`, `status="quarantined"`).

---

## 3. Frontera de seguridad y orden recomendado

- **Fuera de alcance del LLM:** el servidor MCP **no** expone consultas MongoDB arbitrarias, borrado de colecciones, mutación de `system_state` ni creación de índices (`ensurePostCurationIndexes`). Esas operaciones permanecen bajo control exclusivo del código orquestador de `cleaning-service` vía GraphQL.
- **Orden recomendado de ejecución:**
  1. Normalizar metadatos de `movies` (`title`, `year`, `runtime`, `genres`, `imdb`).
  2. Deduplicar `movies` (`duplicate_groups` → `quarantine`).
  3. Depurar `reviews` estructurales/relacionales (huérfanas, `user_id` inválido, votos duplicados, fechas y comentarios basura).
  4. Inferir `rating: null` sobre las reseñas sobrevivientes vía `get_unrated_reviews_batch` → `apply_review_inferences` (eliminando con `remove_review` las que no puedan asociarse a un rating `1..5`).

---

## 4. Ejemplo de conexión desde `cleaning-service` (Python `mcp`)

```python
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

async with streamable_http_client("http://repository:8000/internal/mcp") as (read, write, _):
    async with ClientSession(read, write) as session:
        await session.initialize()
        snapshot = await session.call_tool("get_curation_snapshot", {})
        batch = await session.call_tool("get_unrated_reviews_batch", {"limit": 25})
```
