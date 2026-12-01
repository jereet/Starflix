# Fixtures del dataset

Fixtures reducidos para pruebas de importación, curación y contrato de datos.
Reproducen el esquema **crudo** de `dataset/` en JSON Lines con Extended JSON
de MongoDB, sin los campos que agrega la curación.

| Archivo | Documentos | Colección |
|---|---:|---|
| `movies.json` | 14 | `movies` |
| `reviews.json` | 21 | `reviews` |
| `users.json` | 10 | `users` |

El contrato completo de campos y tipos está en `docs/dataset.md`.

## Anomalías incluidas a propósito

### `movies.json`

- Documento canónico completo (todas las familias de campos).
- Duplicado por título normalizado y año (`The Quiet Town` / `The  Quiet Town `).
- `year` como string numérico (`"1994"`), string corrupto (`"2015è"`) y `null`.
- `runtime` como `"120 min"`, `"2h 4m"` y negativo (`-180`).
- `genres` como string delimitado (`"Action, Drama"`).
- `imdb.rating` como string (`"7.2"`) y fuera de rango (`60`).
- `imdb.votes` con separador de miles (`"1,208"`).
- Documento disperso sin `genres`, `runtime`, `cast`, `directors`, `fullplot`
  ni `released`.
- Una entrada `type: "series"`.

### `reviews.json`

- Ratings válidos, `null`, string (`"4"`) y fuera de rango (`10`, `999`).
- Fechas `Date`, string (`"06/04/2024"`, `"yesterday"`) y epoch en ms.
- Par `(user_id, movie_id)` duplicado para probar consolidación.
- Reseña huérfana con un `movie_id` inexistente.
- `user_id` vacío y `user_id: "usr_0000"` fuera del rango documentado.
- Comentarios basura (`"..."`, `"test"`) y comentario vacío.

### `users.json`

- `usr_0001`–`usr_0010` con `_id` string y `displayName`.
- El dataset real no incluye archivo de usuarios; estos fixtures materializan
  el contrato esperado.

## Verificación

Requiere Docker en ejecución. El script crea un contenedor efímero de MongoDB,
importa las tres colecciones en una base temporal y valida conteos, tipos BSON,
anomalías e índices. No toca la base del proyecto.

```bash
node tests/fixtures/verify-load.mjs
```

Para usar otra imagen:

```bash
MONGO_IMAGE=mongo:6 node tests/fixtures/verify-load.mjs
```

Salida esperada:

```text
OK: fixtures cargados en la base temporal starflix_fixtures_<pid>
    {"movies":14,"reviews":21,"users":10}
     tipos BSON y anomalías intencionales verificados
     índices base verificados
```

El contenedor y la base se eliminan al finalizar, incluso ante errores.
