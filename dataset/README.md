# Dataset

Archivos semilla y script de inicialización de MongoDB.

## Contenido

| Archivo | Propósito |
|---|---|
| `init-mongo.sh` | Carga inicial con `mongoimport` e índices base, montado en `/docker-entrypoint-initdb.d/` |
| Archivos semilla | Colecciones `movies`, `reviews` y `users` |

## Colecciones

| Colección | Descripción |
|---|---|
| `movies` | Catálogo con título, año, duración, géneros, reparto, sinopsis, poster e IMDb |
| `reviews` | Reseñas con `movie_id`, `user_id`, rating, comentario y fecha |
| `users` | Usuarios `usr_0001`–`usr_2000` con `displayName` |

## Comportamiento

- El script solo se ejecuta cuando el volumen de MongoDB está vacío.
- La carga es idempotente por volumen, no por script.
- El esquema real se documenta en `docs/dataset.md` al inspeccionar los archivos.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/design.md` — decisiones D5 y D12.
