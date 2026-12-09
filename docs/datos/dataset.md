# Dataset y esquema MongoDB

Documento de referencia del dataset semilla de Starflix. Se generó inspeccionando
los archivos reales de `dataset/` (conteo completo, no muestras) y verificándolos
contra una instancia real de MongoDB (`peliculas-proyectos`) inicializada con
`dataset/mongo-init.sh`.

> **Resumen:** el dataset contiene únicamente dos colecciones: `movies` (19.842
> documentos) y `reviews` (61.488 documentos) en JSON Lines con Extended JSON de
> MongoDB. **No incluye archivo semilla de `users`**: las identidades de usuario
> (`user_id`, `user_name`, `user_email`) vienen desnormalizadas dentro de `reviews`.

---

## 1. Archivos reales

| Ruta | Bytes | Formato | SHA-256 |
|---|---:|---|---|
| `dataset/movies.json.gz` | 10.490.918 | gzip de JSON Lines (19.842 líneas) | `fee4714335acdfb3417c162a83590030f12d863900caa4545a06b7663bb07527` |
| `dataset/reviews.json.gz` | 3.129.852 | gzip de JSON Lines (61.488 líneas) | `f4dcd1765e40b4fce5b5c2b215e9a7da7f594836bbb3202329f669bccded60a0` |
| `dataset/mongo-init.sh` | 949 | Script de inicialización | — |

Ambos archivos comprimidos contienen JSON Lines (una línea por documento, sin arreglo envolvente ni comas entre líneas) y se importan con `mongoimport` sin `--jsonArray`.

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
| `users` | 2.000 esperados | Sin archivo semilla | **Ausente** en la semilla: `Repository` la materializa desde `reviews` |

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
| `year` | `int32` \| `null` \| `string` | 100 % | 19.318 numéricos válidos; 90 numéricos fuera del rango 1888 al año en curso; 90 strings numéricos; 231 strings corruptos; 113 `null`. |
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
| `year` numérico fuera del rango 1888 al año en curso | 90 | `-2015` |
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
| `comment` de relleno por tecleo | 268 | `"1234"` (97), `"asdf"` (86), `"asdfghjkl"` (85) |
| `comment` sin opinión | 429 | `"n/a"`/`"N/A"` (152), `"ok"` (94), `"no comment"` (94), `"idk"` (89) |
| `comment` corto (< 10 caracteres) | 1.286 | `"ok"`, `"idk"`, `"asdf"`, `"nice"` |

Rango de los valores `date` de tipo `Date`: **2023-07-19T00:02:12Z** a
**2027-04-11T15:22:05Z**. Las fechas string y epoch no se incluyeron en ese
rango. Hay fechas futuras respecto de la fecha de inspección; la curación debe
decidir si las marca como inválidas o las conserva.

### 4.3 Campos añadidos por nuevas interacciones

El archivo semilla **no** contiene este campo; la trazabilidad de curación e inferencias de LLM se registra en `audit_logs` y `movies_quarantine` sin agregar metadatos de curación en `movies` ni `reviews` (ver esquema completo en [modelo-datos.md](modelo-datos.md)):

| Campo | Tipo esperado | Uso |
|---|---|---|
| `source` | `string` | `"user"` en reseñas emitidas por usuarios vía `Interaction Worker`; ausente en los documentos del dataset semilla. |

---

## 5. Identidades de usuarios (`users`)

**No existe `users.json` ni `users.json.gz` en el dataset semilla**, ni `mongo-init.sh`
importa una colección `users`. Las identidades de los 2.000 usuarios (`usr_0001`…`usr_2000`)
vienen desnormalizadas dentro de `reviews` mediante `user_id`, `user_name` y `user_email`.

Notas:
- `usr_0000` (231 reseñas) y `""` (228 reseñas) aparecen en `reviews` pero **no**
  pertenecen al rango válido `usr_0001`…`usr_2000` y deben tratarse como anomalías.
- `Repository` materializa la colección `users` desde `reviews` de forma perezosa cuando la
  colección está vacía (y `cleaning-service` la refresca al cerrar la curación), filtrando el rango
  válido. Ver [modelo-datos.md](modelo-datos.md) para detalles sobre el esquema de `users`.

---

## 6. Colecciones derivadas (post-curación)

Ver [modelo-datos.md](modelo-datos.md) para detalles sobre las colecciones creadas por la aplicación (`users`, `audit_logs`, `system_state`, `translations`, `movies_quarantine`).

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

Índices adicionales requeridos por la aplicación:
- `movies.genres` para filtrado.
- Índice **único** `(user_id, movie_id)` en `reviews`, que debe crearse **después**
  de consolidar los 458 pares duplicados (si se intenta antes, falla).

Ver [modelo-datos.md](modelo-datos.md) para detalles sobre los índices post-curación.

---

## 8. Inicialización del contenedor

`dataset/mongo-init.sh`:

1. Toma la base objetivo desde `MONGO_INITDB_DATABASE` (por defecto `peliculas-proyectos`).
2. Descomprime `movies.json.gz` y `reviews.json.gz` por flujo (`gunzip -c | mongoimport`) sin escribir en `/docker-entrypoint-initdb.d/` (montado en solo lectura `:ro`).
3. Crea los 5 índices iniciales de §7.
4. Escribe el marcador `/data/db/.starflix-seed-done` utilizado por el `healthcheck` de `mongodb`.
5. Solo se ejecuta cuando el volumen `mongo_data` está vacío (arranque en frío o tras `docker compose down -v`).

Ver [inicializacion-mongodb.md](inicializacion-mongodb.md) para detalles sobre el montaje en Docker Compose, el `healthcheck` y la persistencia en arranque en caliente.

---

## 9. Referencias

- Ver [modelo-datos.md](modelo-datos.md) para detalles sobre el esquema operativo curado de colecciones e índices en MongoDB.
- Ver [componentes.md](../arquitectura/componentes.md) para detalles sobre el rol de `Cleaning Service` y `Repository`.
- Ver [curacion.md](../specs/curacion.md) para detalles sobre las reglas de saneamiento que resuelven estas anomalías.
- Ver [deploy.md](../specs/deploy.md) para detalles sobre la inicialización automática del dataset en `/docker-entrypoint-initdb.d/`.
