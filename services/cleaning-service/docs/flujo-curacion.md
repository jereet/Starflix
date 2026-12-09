# Flujo de curación

Fases del pipeline de `cleaning-service`, reglas exactas por anomalía y su mapeo a auditoría.

Ver [dataset.md](../../../docs/datos/dataset.md) para detalles sobre los conteos de referencia del dataset semilla.

```mermaid
flowchart TD
    A["Arranque: FastAPI en :3004 sin bloqueo"] --> B["GraphQL: systemState"]
    B -->|"done"| W["Arranque en caliente: reasegurar índices y quedar listo"]
    B -->|"pending / running / degraded"| C["status = running + MCP get_curation_snapshot"]
    C --> F1["Fase 1 GraphQL: normalización de movies"]
    F1 --> F2["Fase 2 GraphQL: deduplicación y cuarentena"]
    F2 --> F3["Fase 3 GraphQL: reasignación, huérfanas, usuarios, spam, fechas y ratings"]
    F3 --> F4["Fase 4 GraphQL: votos duplicados"]
    F4 --> Q{"¿API de Gemini y modelo disponibles?"}
    Q -->|"no"| DG["status = degraded, sin catalog.cleaned, reintento cada 45 s"]
    DG --> Q
    Q -->|"sí"| F5a["Fase 5a MCP + LLM: años ambiguos de movies"]
    F5a --> F5b["Fase 5b MCP + LLM: reseñas con rating null"]
    F5b --> F6["Fase 6: índices, materializeUsers, snapshot final, done, catalog.cleaned"]
```

Las fases 1 a 4 son determinísticas e idempotentes y se completan siempre antes de depender del LLM. Así, si el modelo no está disponible, todo el saneamiento posible ya está aplicado antes de pasar a `degraded`.

## Fase 1. Normalización determinística de `movies`

`rawMoviesBatch` recorre la colección por cursor y, para cada documento, evalúa los seis campos con funciones puras (`app/pipeline/movies_rules.py`). Los rangos replican los validadores de `repository` (`year` en `1888..año en curso (UTC)`, evaluado en cada corrida, `runtime` en `1..600`, `imdb.rating` en `0..10`).

| Campo | Regla | `anomalyType` | Resultado |
|---|---|---|---|
| `title` | `trim` y espacios internos colapsados. | `title_whitespace` | `fixed` |
| `year` | Texto numérico → entero. Texto con caracteres espurios → único año válido extraído (`"2015è"` → `2015`, `"circa 1999"` → `1999`). Varios candidatos → el que coincide con el año de `released`; si ninguno coincide, se **delega al LLM**. Numérico fuera de rango → año de `released`, o valor absoluto si queda en rango (`-2015` → `2015`), o `null`. | `invalid_year` | `fixed` |
| `runtime` | Texto numérico o con unidad → minutos (`"120 min"` → `120`, `"2h 4m"` → `124`). Negativo con valor absoluto válido → valor absoluto. Fuera de rango o no interpretable → `null`. | `invalid_runtime` | `fixed` |
| `genres` | Cadena delimitada por `,` `/` `\|` `;` → lista; se eliminan espacios y repetidos. | `invalid_genres` | `fixed` |
| `imdb.rating` | Texto numérico en rango → número. Vacío → `null`. Fuera de `0..10`: en `(10, 100]` se divide por 10 (escala 0-100, `84` → `8.4`); negativo o mayor a 100 → `null` (D3). | `invalid_imdb_rating` | `fixed` |
| `imdb.votes` | Texto con separador de miles → entero (`"1,208"` → `1208`). Vacío o negativo → `null`. | `invalid_imdb_rating` (`field: imdb.votes`) | `fixed` |

Los valores ausentes o `null` del dataset no se modifican: no son datos corruptos y la curación no inventa información. Cada cambio genera una entrada de auditoría con `before`, `after` y el motivo; `documentLabel` es el título normalizado.

## Fase 2. Deduplicación de `movies`

Con los títulos y años ya normalizados, se agrupan las películas por `(título normalizado, año)`: `trim`, espacios colapsados y minúsculas. Es la misma clave que usa el diagnóstico de `repository`. En el dataset semilla hay 647 grupos con 691 copias redundantes.

- **Canónica:** la versión con más campos informativos presentes (`plot`, `fullplot`, `poster`, `released`, créditos, `genres`, `runtime`, `year`, `languages`, `countries`, `rated`, `metacritic`, `tomatoes`). Si empatan, la de más votos en IMDb; si siguen empatadas, la de `_id` menor. La regla es determinística, así que dos corridas eligen siempre la misma.
- **Copias:** van a `movies_quarantine` con `quarantineMovies` (motivo, `canonicalMovieId` y `runId`) y se eliminan de `movies`.
- **Auditoría:** `duplicate_movie`, `field: _id`, `status: quarantined`, con el título y el año de la copia en `before` y la película canónica en `after`.
- **Reseñas de las copias:** se reasignan a la película canónica en la fase 3 (D2).

## Fase 3. Saneamiento estructural de `reviews`

Cien por ciento determinística (D1), con funciones puras en `app/pipeline/reviews_rules.py`. Las reglas se evalúan **en orden de precedencia**: la primera que implica una baja corta la evaluación, así cada reseña eliminada tiene una única entrada de auditoría.

| Orden | Regla | `anomalyType` / `field` | Resultado |
|---|---|---|---|
| 0 | `movie_id` de una copia en `movies_quarantine` cuya canónica existe → se reasigna a la canónica y se siguen evaluando las reglas 2 a 7 (D2). | `duplicate_movie_review` / `movie_id` | `fixed` |
| 1 | `movie_id` inexistente en `movies` y sin canónica válida en cuarentena. | `orphan_review` / `movie_id` | `removed` |
| 2 | `user_id` fuera de `usr_0001..usr_2000` (`""`, `"usr_0000"`). | `invalid_review_user` / `user_id` | `removed` |
| 3 | Comentario del dataset semilla vacío, ausente, sin caracteres alfanuméricos (`"..."`), `"none"`, `"test"` o relleno de tecleo (`"1234"`, `"asdf"`, `"asdfghjkl"`). No se aplica a reseñas de usuarios (`source: "user"`), a opiniones cortas reales (`"awful"`, `"good"`) ni al `null` que deja la regla 3b. | `spam_review` / `comment` | `removed` |
| 3b | Comentario del dataset semilla sin opinión (`"ok"`, `"idk"`, `"n/a"`, `"no comment"`, comparados con trim y minúsculas) y rating válido o convertible por las reglas 6 y 7 → se conserva el voto y el comentario pasa a `null` (D14). Si el rating es nulo o no recuperable, no hay texto para inferirlo: se elimina la reseña y no llega al LLM. | `spam_review` / `comment` | `fixed` / `removed` |
| 4 | Fecha no interpretable (`"yesterday"`, `"circa 2023"`, `"31/02/2024"`) o posterior al momento de la curación, incluidas las `BSON Date` futuras (D4). | `invalid_date` / `date` | `removed` |
| 5 | Fecha epoch (ms o s), `YYYY-MM-DD`, `DD/MM/YYYY` o ISO en texto → `BSON Date`. | `invalid_date` / `date` | `fixed` |
| 6 | Rating en texto `"1".."5"` → entero. | `invalid_review_rating` / `rating` | `fixed` |
| 7 | Rating fuera de `1..5` (`-1`, `0`, `6`, `10`, `100`, `999`) → `null`, para que lo infiera el LLM en la fase 5b (D3). | `invalid_review_rating` / `rating` | `fixed` |

Las correcciones 0, 3b, 5, 6 y 7 de una misma reseña se aplican en un único parche (`bulkCurateReviews`), con una entrada de auditoría por campo. Si la reseña reasignada cae después por otra regla, solo se audita la baja.

## Fase 4. Consolidación de votos duplicados

Sobre las reseñas que sobrevivieron a la fase 3 (con los `movie_id` ya reasignados a la canónica), se agrupan por `(user_id, movie_id)`. En el dataset semilla hay 458 pares con dos votos cada uno. Por cada grupo se conserva un único voto con esta regla determinística, en orden:

1. Rating válido `1..5` antes que uno nulo (pendiente de inferencia).
2. Fecha más reciente.
3. Comentario más largo.
4. `_id` mayor.

Los demás votos se eliminan con `duplicate_vote`, `field: user_id,movie_id`, `status: removed`. Cada entrada guarda el rating, la fecha y el comentario descartados, el voto conservado (`after.keptReviewId`) y cuántos votos se consolidaron. Esta fase habilita el índice único `reviews(user_id, movie_id)` de la fase 6.

## Fases 5a y 5b. Etapas semánticas con LLM

Se ejecutan solo con el modelo disponible y a través de `Repository MCP`. Ver [integracion-mcp-llm.md](integracion-mcp-llm.md) para detalles sobre los prompts, la validación y la caché.

## Fase 6. Cierre

1. `ensurePostCurationIndexes`: crea `movies.genres`, los índices de `audit_logs` y el índice **único** `reviews(user_id, movie_id)`. Si hay `CONFLICT`, se reejecuta la fase 4 una vez (D8).
2. `materializeUsers`: refresca la colección derivada `users` (`usr_0001..usr_2000`).
3. `get_curation_snapshot()` final: queda guardado en `system_state.curation.metrics.snapshotAfter`.
4. `updateCurationState(done)` con `dataVersion = runId` y los totales por fase.
5. Publicación de `catalog.cleaned`.

---

## Referencias

- Ver [decisiones-de-diseno.md](decisiones-de-diseno.md) para detalles sobre las decisiones D1–D15.
- Ver [curacion.md](../../../docs/specs/curacion.md) para detalles sobre los requerimientos verificables de cada regla.
