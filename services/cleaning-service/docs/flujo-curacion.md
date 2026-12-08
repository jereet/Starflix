# Flujo de curación

Fases del pipeline de `cleaning-service`, reglas exactas por anomalía y su mapeo a auditoría. Los conteos de referencia del dataset semilla están en [dataset.md](../../../docs/datos/dataset.md).

## Fase 1. Normalización determinística de `movies`

`rawMoviesBatch` recorre la colección por cursor y, para cada documento, evalúa los seis campos con funciones puras (`app/pipeline/movies_rules.py`). Los rangos replican los validadores de `repository` (`year` en `1888..2030`, `runtime` en `1..600`, `imdb.rating` en `0..10`).

| Campo | Regla | `anomalyType` | Resultado |
|---|---|---|---|
| `title` | `trim` y espacios internos colapsados. | `title_whitespace` | `fixed` |
| `year` | Texto numérico → entero. Texto con caracteres espurios → único año válido extraído (`"2015è"` → `2015`, `"circa 1999"` → `1999`). Varios candidatos → el que coincide con el año de `released`; si ninguno coincide, se **delega al LLM**. Numérico fuera de rango → año de `released`, o valor absoluto si queda en rango (`-2015` → `2015`), o `null`. | `invalid_year` | `fixed` |
| `runtime` | Texto numérico o con unidad → minutos (`"120 min"` → `120`, `"2h 4m"` → `124`). Negativo con valor absoluto válido → valor absoluto. Fuera de rango o no interpretable → `null`. | `invalid_runtime` | `fixed` |
| `genres` | Cadena delimitada por `,` `/` `\|` `;` → lista; se eliminan espacios y repetidos. | `invalid_genres` | `fixed` |
| `imdb.rating` | Texto numérico en rango → número. Vacío → `null`. Fuera de `0..10` → se **delega al LLM** (D3). | `invalid_imdb_rating` | `fixed` |
| `imdb.votes` | Texto con separador de miles → entero (`"1,208"` → `1208`). Vacío o negativo → `null`. | `invalid_imdb_rating` (`field: imdb.votes`) | `fixed` |

Los valores ausentes o `null` del dataset no se modifican: no son datos corruptos y la curación no inventa información. Cada cambio genera una entrada de auditoría con `before`, `after` y el motivo; `documentLabel` es el título normalizado.

## Fase 2. Deduplicación de `movies`

Con los títulos y años ya normalizados, se agrupan las películas por `(título normalizado, año)`: `trim`, espacios colapsados y minúsculas. Es la misma clave que usa el diagnóstico de `repository`. En el dataset semilla hay 647 grupos con 691 copias redundantes.

- **Canónica:** la versión con más campos informativos presentes (`plot`, `fullplot`, `poster`, `released`, créditos, `genres`, `runtime`, `year`, `languages`, `countries`, `rated`, `metacritic`, `tomatoes`). Si empatan, la de más votos en IMDb; si siguen empatadas, la de `_id` menor. La regla es determinística, así que dos corridas eligen siempre la misma.
- **Copias:** van a `movies_quarantine` con `quarantineMovies` (motivo, `canonicalMovieId` y `runId`) y se eliminan de `movies`.
- **Auditoría:** `duplicate_movie`, `field: _id`, `status: quarantined`, con el título y el año de la copia en `before` y la película canónica en `after`.
- **Reseñas de las copias:** quedan sin película y se eliminan en la fase 3 como `orphan_review` (D2).

---

## Referencias

- Ver [decisiones-de-diseno.md](decisiones-de-diseno.md) para detalles sobre las decisiones D1–D11.
- Ver [curacion.md](../../../docs/specs/curacion.md) para detalles sobre los requerimientos verificables de cada regla.
