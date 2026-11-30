# Dataset y esquema MongoDB

Documento de referencia del dataset semilla de Starflix. Se generó inspeccionando
los archivos reales de `dataset/` el **2026-11-30** (conteo completo, no muestras)
y contrastándolos con las decisiones D5 y D12 de
`openspec/changes/build-starflix-platform/design.md`.

> **Resumen:** el dataset contiene `movies` (19.842 documentos) y `reviews`
> (61.488 documentos) en JSON Lines con Extended JSON de MongoDB. **No incluye
> un archivo semilla de `users`**: esa colección se documenta como contrato
> esperado. Los fixtures reducidos de `tests/fixtures/` cubren las tres
> colecciones y se cargan en una base temporal con
> `node tests/fixtures/verify-load.mjs`.

---

## 1. Archivos reales

| Ruta | Bytes | Formato | SHA-256 |
|---|---:|---|---|
| `dataset/movies.json` | 34.446.956 | JSON Lines, 19.842 líneas | `2dde871ab9d64573b8ffa90543ad76a95655830bb57c9ae899480d6eeb85ec1e` |
| `dataset/movies.json.gz` | 10.490.918 | gzip de `movies.json` | `fee4714335acdfb3417c162a83590030f12d863900caa4545a06b7663bb07527` |
| `dataset/reviews.json.gz` | 3.129.852 | gzip de 24.843.940 bytes, 61.488 líneas | `f4dcd1765e40b4fce5b5c2b215e9a7da7f594836bbb3202329f669bccded60a0` |
| `dataset/reviews.json/reviews.json` | 24.843.940 | JSON Lines, extracción accidental dentro de un directorio | `3003247439bc7f3479d1860c89c373e74d12fd606b25064afaf244637e0a5323` |
| `dataset/mongo-init.sh` | 1.010 | Script de inicialización | — |
| `dataset/README.md` | 962 | Notas del directorio | — |

Comprobaciones realizadas:

- El contenido descomprimido de `movies.json.gz` coincide byte a byte con
  `movies.json` (mismo SHA-256).
- El contenido descomprimido de `reviews.json.gz` coincide byte a byte con
  `dataset/reviews.json/reviews.json` (mismo SHA-256).
- Ambos JSON tienen una línea por documento, sin arreglo envolvente ni comas
  entre líneas. Se importan con `mongoimport` sin `--jsonArray`.

### Codificación

Los archivos usan **MongoDB Extended JSON (relaxed)** dentro de JSON Lines:

```json
{"_id": {"$oid": "573a13a4f29313caabd10527"}, "year": 1982, "released": {"$date": "1982-06-25T00:00:00Z"}}
```

- `$oid` → `ObjectId`.
- `$date` con cadena ISO → `Date`.
- Los enteros se representan como números JSON y se cargan como `int32`
  (o `int64` si exceden el rango de 32 bits).
- Los valores `null` son `null` de BSON.

No se observaron `$numberInt`, `$numberLong`, `$numberDouble` ni `$binary` en
los archivos.

---

## 2. Colecciones del dataset

| Colección | Documentos | Origen | Estado |
|---|---:|---|---|
| `movies` | 19.842 | `movies.json` / `movies.json.gz` | Presente |
| `reviews` | 61.488 | `reviews.json.gz` | Presente (archivo descomprimido anidado) |
| `users` | 2.000 esperados | Sin archivo semilla | **Ausente**: solo contrato esperado |

La base de datos que usa el script de inicialización es
**`peliculas-proyectos`**.

---

## 3. Colección `movies`

Cada documento representa una película o serie. Los campos no son obligatorios
salvo que se indique lo contrario; el porcentaje es sobre los 19.842 documentos.

### 3.1 Campos de primer nivel

| Campo | Tipo BSON observado | Presencia | Descripción / anomalías |
|---|---|---:|---|
| `_id` | `ObjectId` | 100 % | Único en todo el archivo (19.842/19.842). |
| `title` | `string` | 100 % | Título; puede tener espacios repetidos o al inicio/fin. |
| `plot` | `string` | 100 % | Sinopsis corta. |
| `fullplot` | `string` | 98,5 % | Sinopsis extendida; ausente en 297 documentos. |
| `year` | `int32` \| `null` \| `string` | 100 % | 19.318 numéricos válidos; 90 numéricos fuera de 1888–2026; 90 strings numéricos; 231 strings corruptos; 113 `null`. |
| `runtime` | `int32` \| `null` \| `string` | 98,9 % | 19.184 numéricos válidos (1–600); 87 numéricos inválidos; 88 strings numéricos; 167 strings con unidad (`"120 min"`, `"2h 4m"`); 91 `null`; 225 ausentes. |
| `genres` | `array<string>` \| `string` | 99,8 % | 19.421 arrays; 378 strings delimitados (`"Action, Drama"`, `"Drama / Thriller"`, `"Comedy\|Drama"`); 43 ausentes. |
| `rated` | `string` | 67,2 % | Clasificación: `R`, `PG-13`, `PG`, `NOT RATED`, `UNRATED`, `APPROVED`, `G`, `PASSED`, `TV-14`, `TV-PG`, `TV-MA`, `TV-G`, `GP`, `NC-17`, `M`, `X`, `AO`, `TV-Y7`, `Approved`, `Not Rated`. |
| `cast` | `array<string>` | 99,0 % | Reparto; 204 documentos sin campo. |
| `directors` | `array<string>` | 98,8 % | 238 documentos sin campo. |
| `writers` | `array<string>` | 95,0 % | 995 documentos sin campo. |
| `languages` | `array<string>` | 99,3 % | 140 documentos sin campo. |
| `countries` | `array<string>` | 99,96 % | 8 documentos sin campo. |
| `poster` | `string` | 100 % | URL remota de imagen. |
| `released` | `Date` | 98,6 % | 276 documentos sin campo. |
| `lastupdated` | `string` | 100 % | Fecha en formato `"YYYY-MM-DD HH:MM:SS.nnnnnnnnn"`, **no** es `Date`. |
| `awards` | `object` | 100 % | Ver §3.2. |
| `imdb` | `object` | 100 % | Ver §3.3. |
| `tomatoes` | `object` | 88,5 % | Ver §3.4; ausente en 2.283 documentos. |
| `metacritic` | `int32` | 39,1 % | Rango observado 1–100. |
| `num_mflix_comments` | `int32` | 66,8 % | Rango observado 1–456. |
| `type` | `string` | 100 % | `movie` (19.609) o `series` (233). |

### 3.2 Objeto `awards`

| Campo | Tipo | Presencia | Notas |
|---|---|---:|---|
| `wins` | `int32` | 100 % | Rango 0–267. |
| `nominations` | `int32` | 100 % | Rango 0–256. |
| `text` | `string` | 100 % | Texto libre; puede ser vacío. |

### 3.3 Objeto `imdb`

| Campo | Tipo | Presencia | Notas |
|---|---|---:|---|
| `rating` | `number` \| `string` | 100 % | 19.439 numéricos válidos (0–10); 250 numéricos fuera de rango (p. ej. `60`, `84`, `-1`, `14.5`); 153 strings (135 numéricos y 18 vacíos). |
| `votes` | `int32` \| `string` | 100 % | 19.418 numéricos; 424 strings (19 vacíos y 290 con separador de miles, p. ej. `"1,208"`). |
| `id` | `int32` | 100 % | Identificador IMDb; rango 439–4.711.952. |

### 3.4 Objeto `tomatoes`

Presencia absoluta sobre los 19.842 documentos (porcentaje sobre el total).

| Campo | Tipo | Presencia | Notas |
|---|---|---:|---|
| `website` | `string` | 6.928 (34,9 %) | URL. |
| `viewer` | `object` | 6.057 (30,5 %) | `rating` (0–5), `numReviews` (int), `meter` (0–100). |
| `critic` | `object` | 11.438 (57,6 %) | `rating` (0–10), `numReviews` (int), `meter` (0–100). |
| `dvd` | `Date` | 14.262 (71,9 %) | Fecha de edición. |
| `lastUpdated` | `Date` | 17.559 (88,5 %) | Fecha de actualización. |
| `consensus` | `string` | 5.100 (25,7 %) | Consenso de críticos. |
| `rotten` | `int32` | 11.696 (58,9 %) | Rango 0–195. |
| `fresh` | `int32` | 11.696 (58,9 %) | Rango 0–312. |
| `production` | `string` | 13.677 (68,9 %) | Productora. |
| `boxOffice` | `string` | 3.765 (19,0 %) | Monto textual, p. ej. `"$19.0k"`. |

### 3.5 Anomalías de `movies` (útiles para la curación)

| Anomalía | Conteo | Ejemplo |
|---|---:|---|
| `year` numérico fuera de 1888–2026 | 90 | `-2015` |
| `year` string numérico | 90 | `"1994"` |
| `year` string corrupto | 231 | `"2015è"`, `"circa 1999"`, `"2006è2007"` |
| `year` nulo | 113 | `null` |
| `runtime` numérico inválido (≤ 0 o > 600) | 87 | `-180`, `1256` |
| `runtime` string numérico | 88 | `"120"` |
| `runtime` string con unidad | 167 | `"120 min"`, `"2h 4m"` |
| `runtime` nulo | 91 | `null` |
| `genres` como string | 378 | `"Action, Drama"` |
| `imdb.rating` string | 153 | `"7.2"`, `""` |
| `imdb.rating` numérico fuera de 0–10 | 250 | `60`, `-1`, `14.5` |
| `imdb.votes` string | 424 | `"1,208"`, `""` |
| Documentos sin `fullplot` | 297 | — |
| Documentos sin `released` | 276 | — |
| Documentos sin `directors` | 238 | — |
| Documentos sin `cast` | 204 | — |
| Documentos sin `runtime` | 225 | — |
| Documentos sin `genres` | 43 | — |
| Duplicados por `(title normalizado, year)` | 647 grupos / 1.338 documentos | 691 documentos redundantes |

Normalización sugerida para la clave de duplicados:
`trim`, colapsar espacios internos y comparar sin distinguir mayúsculas;
luego `(title_normalizado, year)`.

---

## 4. Colección `reviews`

Cada documento representa una reseña de un usuario sobre una película. Todos
los campos aparecen en el 100 % de los 61.488 documentos.

| Campo | Tipo BSON observado | Descripción / anomalías |
|---|---|---|
| `_id` | `ObjectId` | Único en todo el archivo. |
| `movie_id` | `ObjectId` | Referencia a `movies._id`. Hay **350 reseñas huérfanas** cuyo `movie_id` no existe en `movies`. |
| `user_id` | `string` | 2.002 valores distintos. 228 reseñas tienen `""` y 231 tienen `"usr_0000"`, fuera del rango documentado. |
| `user_name` | `string` | 1.445 valores distintos; identidad desnormalizada. |
| `user_email` | `string` | 2.001 valores distintos; identidad desnormalizada. |
| `rating` | `int32` \| `null` \| `string` | 58.476 enteros válidos 1–5; 1.211 enteros fuera de rango; 873 strings numéricos; 928 `null`. |
| `comment` | `string` | Texto libre; puede ser vacío o basura. |
| `date` | `Date` \| `string` \| `number` | 60.578 `Date`; 733 strings; 177 números epoch en milisegundos. |

### 4.1 Distribución de `rating`

| Valor | Conteo |
|---|---:|
| Enteros válidos 1–5 | 58.476 |
| `0` | 189 |
| `6` | 179 |
| `10` | 228 |
| `100` | 196 |
| `999` | 207 |
| `-1` | 212 |
| Strings `"1"` | 23 |
| Strings `"2"` | 91 |
| Strings `"3"` | 337 |
| Strings `"4"` | 341 |
| Strings `"5"` | 81 |
| `null` | 928 |

### 4.2 Anomalías de `reviews`

| Anomalía | Conteo | Ejemplo |
|---|---:|---|
| `rating` nulo | 928 | `null` |
| `rating` string numérico | 873 | `"4"` |
| `rating` entero fuera de 1–5 | 1.211 | `10`, `999`, `-1` |
| `date` string | 733 | `"06/04/2024"`, `"yesterday"`, `"circa 2023"` |
| `date` numérico epoch (ms) | 177 | `1707057516000` |
| `date` string `"yesterday"` | 197 | — |
| `date` string `"circa YYYY"` | 184 | — |
| `date` string en otros formatos | 352 | `"06/04/2024"`, `"2026-02-18"` |
| Reseñas huérfanas | 350 | `movie_id` inexistente |
| Pares `(user_id, movie_id)` duplicados | 458 grupos / 458 documentos extra | máximo 2 votos por par |
| `user_id` vacío | 228 | `""` |
| `user_id` fuera de rango | 231 | `"usr_0000"` |
| `comment` vacío | 196 | `""` |
| `comment` solo puntos | 155 | `"..."` |
| `comment` `"none"` | 96 | `"none"` |
| `comment` `"test"` | 78 | `"test"` |
| `comment` corto (< 10 caracteres) | 1.286 | `"ok"`, `"idk"`, `"asdf"`, `"nice"` |

Rango de los valores `date` de tipo `Date`: **2023-07-19T00:02:12Z** a
**2027-04-11T15:22:05Z**. Las fechas string y epoch no se incluyeron en ese
rango. Hay fechas futuras respecto de la fecha de inspección; la curación debe
decidir si las marca como inválidas o las conserva.

### 4.3 Campos añadidos por la curación

El archivo semilla **no** contiene estos campos. Según D5, el
`cleaning-service` los agrega o actualiza:

| Campo | Tipo esperado | Uso |
|---|---|---|
| `source` | `string` | `"dataset"` o `"user"`. |
| `status` | `string` | `"valid"` o `"spam"`. |
| `llmInference` | `object` | `{ applied: boolean, model: string, confidence: number, justification: string }`. |
| `curationVersion` | `number` \| `string` | Evita reprocesar documentos ya curados. |

---

## 5. Colección `users` (contrato esperado)

**No existe `users.json` ni `users.json.gz` en `dataset/`.** El script
`mongo-init.sh` tampoco importa usuarios, aunque `dataset/README.md` afirma que
la colección se siembra. El contrato definido en D5 y en el README es:

| Campo | Tipo BSON | Obligatorio | Descripción |
|---|---|---|---|
| `_id` | `string` | Sí | Identificador con formato `usr_0001` … `usr_2000` (4 dígitos, con ceros a la izquierda). |
| `displayName` | `string` | Sí | Nombre visible del usuario. |

Notas:

- Las reseñas desnormalizan `user_name` y `user_email`; la identidad canónica
  debe ser `users._id`. La curación puede detectar inconsistencias entre
  `users.displayName` y `reviews.user_name`.
- `usr_0000` y `""` aparecen en `reviews` pero **no** pertenecen al contrato;
  deben tratarse como anomalías.
- Los fixtures incluyen `usr_0001`–`usr_0010` para poder probar el flujo sin
  generar los 2.000 usuarios.

---

## 6. Colecciones derivadas (post-curación)

Estas colecciones no vienen en el dataset; las crea la aplicación. Se listan
para que el contrato completo quede en un solo lugar (D5).

### `audit_logs`

| Campo | Tipo esperado |
|---|---|
| `runId` | `string` |
| `anomalyType` | `string` |
| `collection` | `string` |
| `documentId` | `ObjectId` \| `string` |
| `field` | `string` \| `null` |
| `before` | cualquier BSON |
| `after` | cualquier BSON |
| `reason` | `string` |
| `llm` | `object` `{ model, justification, confidence }` |
| `status` | `string` |
| `createdAt` | `Date` |

### `system_state`

| Campo | Tipo esperado |
|---|---|
| `_id` | `"global"` |
| `curation` | `object` `{ status, startedAt, finishedAt, metrics }` |
| `recommendations` | `object` `{ status, indexedAt, version }` |
| `dataVersion` | `number` \| `string` |
| `updatedAt` | `Date` |

### `translations`

| Campo | Tipo esperado |
|---|---|
| `_id` | `string` (hash de texto + idioma + modelo) |
| `sourceHash` | `string` |
| `language` | `string` |
| `translated` | `string` |
| `model` | `string` |
| `createdAt` | `Date` |

### `movies_quarantine`

Contiene documentos de `movies` descartados por duplicados o datos
irrecuperables. D5 no fija campos adicionales; se conserva el documento
original para auditoría.

---

## 7. Índices

`dataset/mongo-init.sh` crea estos índices después de importar:

| Colección | Índice | Tipo |
|---|---|---|
| `movies` | `{ title: 1 }` | No único |
| `movies` | `{ year: 1 }` | No único |
| `reviews` | `{ movie_id: 1 }` | No único |
| `reviews` | `{ user_id: 1 }` | No único |
| `reviews` | `{ movie_id: 1, user_id: 1 }` | No único |

D5 exige además:

- `movies.genres` para filtrado.
- Índice **único** `(user_id, movie_id)` en `reviews`, que debe crearse
  **después** de consolidar los 458 pares duplicados. Si se intenta antes, la
  creación falla.

Los fixtures conservan un par duplicado a propósito, por lo que el script de
verificación crea el índice compuesto como **no único**, igual que el script de
inicialización.

---

## 8. Inicialización y problemas conocidos

`dataset/mongo-init.sh`:

1. Descomprime `movies.json.gz` y `reviews.json.gz` con `gunzip -k -f`.
2. Importa ambas colecciones con `mongoimport` en `peliculas-proyectos`.
3. Crea los índices de §7.
4. Borra los archivos descomprimidos.
5. Solo se ejecuta cuando el volumen de MongoDB está vacío; la idempotencia es
   por volumen, no por script.

Problemas detectados:

| Problema | Impacto | Acción sugerida |
|---|---|---|
| `dataset/README.md` menciona `init-mongo.sh`; el archivo real es `mongo-init.sh`. | Confusión al montar el volumen. | Usar `mongo-init.sh`. |
| `dataset/README.md` dice que se siembra `users`, pero no hay archivo ni `mongoimport` de usuarios. | `users` queda vacía; el frontend no puede elegir identidad. | Agregar un semilla de usuarios o generarla en el arranque. |
| `dataset/reviews.json` es un **directorio** que contiene `reviews.json`. | `gunzip -k -f .../reviews.json.gz` falla si ese directorio se monta en `/docker-entrypoint-initdb.d/`. | Normalizar el layout: mover `dataset/reviews.json/reviews.json` a `dataset/reviews.json` y eliminar el directorio vacío. |
| `movies.json` y `reviews.json` descomprimidos son artefactos generados y no están versionados. | El repositorio no garantiza su presencia. | Usar los `.gz` como fuente de verdad o versionar los archivos según la entrega. |

---

## 9. Fixtures reducidos y verificación

Los fixtures viven en `tests/fixtures/` y reproducen el esquema **crudo** del
dataset, incluyendo anomalías intencionales para las pruebas de curación.

| Archivo | Documentos | Contenido |
|---|---:|---|
| `movies.json` | 14 | Documento canónico completo, duplicado por título/año, `year` string y corrupto, `year` nulo, `runtime` string/negativo, `genres` string, `imdb.rating` string/fuera de rango, documento disperso y una serie. |
| `reviews.json` | 21 | Rating válido, nulo, string y fuera de rango; fechas `Date`, string y epoch; voto duplicado; reseña huérfana; `user_id` vacío y `usr_0000`; comentarios basura. |
| `users.json` | 10 | `usr_0001`–`usr_0010` con `displayName`. |

Verificación (requiere Docker en ejecución):

```bash
node tests/fixtures/verify-load.mjs
```

El script:

1. Valida que cada línea sea JSON y que los `_id` no se repitan.
2. Arranca un contenedor efímero `mongo:7` (configurable con `MONGO_IMAGE`).
3. Copia los fixtures al contenedor y los importa con `mongoimport` en una base
   temporal `starflix_fixtures_<pid>`.
4. Compara los conteos con las líneas de cada archivo.
5. Verifica tipos BSON (`ObjectId`, `Date`, arrays, strings) y las anomalías
   intencionales (duplicados, huérfanas, ratings inválidos, etc.).
6. Crea y comprueba los índices base.
7. Elimina la base y el contenedor, incluso si hay errores.

Resultado esperado:

```text
OK: fixtures cargados en la base temporal starflix_fixtures_<pid>
    {"movies":14,"reviews":21,"users":10}
     tipos BSON y anomalías intencionales verificados
     índices base verificados
```

---

## 10. Referencias

- `dataset/README.md` — notas del directorio.
- `dataset/mongo-init.sh` — importación e índices.
- `openspec/changes/build-starflix-platform/design.md` — D5 (modelo de datos) y
  D12 (inicialización del dataset).
- `openspec/changes/build-starflix-platform/specs/data-curation/spec.md` —
  reglas de saneamiento que consumen estas anomalías.
- `tests/fixtures/README.md` — detalle de los fixtures y su verificación.
