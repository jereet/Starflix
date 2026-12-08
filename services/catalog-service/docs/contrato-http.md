# Contrato HTTP de `catalog-service`

API interna expuesta por **`catalog-service`** en `backend_net` (puerto `3001`, sin exposición directa al host). Es consumida por `api-gateway` bajo el prefijo público `/api/*`.

---

## 1. Resumen de endpoints

| Método | Ruta interna | Ruta pública (`api-gateway`) | Propósito |
|---|---|---|---|
| `GET` | `/health` | — | Verificación de salud contra `repository` |
| `GET` | `/internal/movies` | `GET /api/movies` | Listado paginado, búsqueda por título y filtro por género |
| `GET` | `/internal/movies/:id` | `GET /api/movies/:id` | Detalle completo de una película |
| `GET` | `/internal/movies/:id/reviews` | `GET /api/movies/:id/reviews` | Reseñas históricas paginadas y ordenadas por fecha descendente |
| `GET` | `/internal/users` | `GET /api/users` | Listado y búsqueda de identidades válidas (`usr_0001`–`usr_2000`) |

---

## 2. Headers y metadatos de respuesta parcial

Las rutas de películas y reseñas incluyen siempre:
- **`X-Catalog-Partial`:** `"true"` cuando la curación no terminó (`pending`, `running`, `degraded`); `"false"` cuando `curationStatus === "done"`.
- **`X-Curation-Status`:** `"pending" | "running" | "done" | "degraded"`.
- En el cuerpo JSON se incluyen además los campos `partial` (`boolean`) y `curationStatus`.

---

## 3. Detalle por endpoint

### `GET /health`

Verifica la conectividad con `repository` (`GET ${REPOSITORY_URL}/health`).

- **Respuesta `200 OK`:**
```json
{
  "status": "ok",
  "repository": "connected"
}
```
*(En modo `REPOSITORY_MODE=mock` devuelve `"repository": "mock"`).*

- **Respuesta `503 Service Unavailable`:**
```json
{
  "error": {
    "code": "REPOSITORY_UNAVAILABLE",
    "message": "El servicio repository no está disponible."
  }
}
```

---

### `GET /internal/movies`

Query parameters:

| Parámetro | Tipo | Default | Reglas |
|---|---|---|---|
| `page` | entero | `1` | `>= 1` |
| `limit` | entero | `12` | `1..100` |
| `q` | string | — | Búsqueda parcial sin distinguir mayúsculas/minúsculas sobre `title` |
| `genre` | string \| string[] | — | Uno o más géneros (acepta `?genre=Drama`, `?genre=Drama,Sci-Fi` o `?genre=Drama&genre=Sci-Fi`) |

- **Respuesta `200 OK`:**
```json
{
  "items": [
    {
      "id": "573a13c5f29313caabd6ee61",
      "title": "Inception",
      "year": 2010,
      "runtime": 148,
      "genres": ["Action", "Adventure", "Sci-Fi"],
      "directors": ["Christopher Nolan"],
      "cast": ["Leonardo DiCaprio", "Joseph Gordon-Levitt", "Ellen Page"],
      "plot": "A thief who steals corporate secrets through dream-sharing technology...",
      "fullplot": "Dom Cobb is a skilled thief...",
      "poster": "https://...",
      "imdb": { "rating": 8.8, "votes": 1294646 },
      "released": "2010-07-16T00:00:00Z",
      "rated": "PG-13"
    }
  ],
  "page": 1,
  "limit": 12,
  "total": 1,
  "totalPages": 1,
  "hasNextPage": false,
  "hasPrevPage": false,
  "partial": false,
  "curationStatus": "done"
}
```
- Si `page` supera `totalPages`, responde `200 OK` con `"items": []` y `"hasNextPage": false`.

---

### `GET /internal/movies/:id`

Path parameter: `id` debe ser un `ObjectId` hexadecimal de 24 caracteres (`400` si es inválido).

- **Respuesta `200 OK`:**
```json
{
  "id": "573a13c5f29313caabd6ee61",
  "title": "Inception",
  "year": 2010,
  "runtime": 148,
  "genres": ["Action", "Adventure", "Sci-Fi"],
  "directors": ["Christopher Nolan"],
  "cast": ["Leonardo DiCaprio", "Joseph Gordon-Levitt", "Ellen Page"],
  "writers": ["Christopher Nolan"],
  "languages": ["English", "Japanese", "French"],
  "countries": ["USA", "UK"],
  "plot": "A thief who steals corporate secrets...",
  "fullplot": "Dom Cobb is a skilled thief...",
  "poster": "https://...",
  "imdb": { "rating": 8.8, "votes": 1294646, "id": 1375666 },
  "awards": { "wins": 139, "nominations": 168, "text": "Won 4 Oscars..." },
  "metacritic": 74,
  "rated": "PG-13",
  "released": "2010-07-16T00:00:00Z",
  "type": "movie",
  "partial": false,
  "curationStatus": "done"
}
```
- **Respuesta `404 Not Found`:** `{"error": {"code": "MOVIE_NOT_FOUND", "message": "La película solicitada no existe."}}`.

---

### `GET /internal/movies/:id/reviews`

Path parameter: `id` (`ObjectId` de 24 hex).

Query parameters:

| Parámetro | Tipo | Default | Reglas |
|---|---|---|---|
| `page` | entero | `1` | `>= 1` |
| `limit` | entero | `5` | `1..100` |

- **Respuesta `200 OK`:**
```json
{
  "items": [
    {
      "id": "64f100000000000000000002",
      "movieId": "573a13c5f29313caabd6ee61",
      "userId": "usr_0001",
      "userName": "Nathan Perez",
      "rating": 5,
      "comment": "A compelling and visually stunning film.",
      "date": "2025-06-02T17:57:32Z",
      "source": null
    }
  ],
  "page": 1,
  "limit": 5,
  "total": 24,
  "totalPages": 5,
  "hasNextPage": true,
  "hasPrevPage": false,
  "partial": false,
  "curationStatus": "done"
}
```
- Si la película no existe responde `404 MOVIE_NOT_FOUND`. Si existe y no tiene reseñas responde `200 OK` con `"items": []` y `"total": 0`.

---

### `GET /internal/users`

Query parameters:

| Parámetro | Tipo | Default | Reglas |
|---|---|---|---|
| `q` | string | — | Búsqueda case-insensitive sobre `id` o `displayName` |
| `limit` | entero | `50` | `1..100` |

- **Respuesta `200 OK`:**
```json
{
  "items": [
    { "id": "usr_0001", "displayName": "Nathan Perez" },
    { "id": "usr_0002", "displayName": "Emma Rodriguez" }
  ],
  "total": 2000
}
```

---

## 4. Formato y códigos de error

Todas las respuestas de error siguen el formato:

```json
{
  "error": {
    "code": "...",
    "message": "..."
  }
}
```

| HTTP | `error.code` | Cuándo ocurre |
|---|---|---|
| `400` | `BAD_USER_INPUT` | `page`/`limit` fuera de rango o no numéricos, `id` sin formato `ObjectId` de 24 hex |
| `404` | `MOVIE_NOT_FOUND` | Película inexistente en `/internal/movies/:id` o `/internal/movies/:id/reviews` |
| `404` | `ROUTE_NOT_FOUND` | Ruta HTTP no registrada |
| `503` | `REPOSITORY_UNAVAILABLE` | `repository` no responde, excede timeout o informa `DATABASE_UNAVAILABLE` |
| `500` | `INTERNAL_ERROR` | Error inesperado del servidor (sin filtrar detalles internos) |

---

## 5. Referencias

- Ver [arquitectura.md](arquitectura.md) para detalles sobre el diseño interno y el consumo de `repository`.
- Ver [contratos.md](../../../docs/arquitectura/contratos.md) para detalles sobre los contratos globales de la plataforma.
- Ver [identidad-usuario.md](../../../docs/specs/identidad-usuario.md) para detalles sobre el conjunto válido `usr_0001`–`usr_2000`.
