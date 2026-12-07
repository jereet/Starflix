# Inicialización y Persistencia de MongoDB

Diseño del montaje del dataset semilla en el contenedor `mongodb` (`mongo:7.0`) y su comportamiento ante los distintos modos de arranque del sistema.

---

## 1. Montaje en Docker Compose

El servicio `mongodb` en [docker-compose.yml](../../docker-compose.yml) monta el volumen persistente `mongo_data` en `/data/db` y **únicamente** los tres archivos necesarios del dataset semilla en `/docker-entrypoint-initdb.d/` en modo **solo lectura (`:ro`)**:

```yaml
volumes:
  - mongo_data:/data/db
  - ./dataset/mongo-init.sh:/docker-entrypoint-initdb.d/mongo-init.sh:ro
  - ./dataset/movies.json.gz:/docker-entrypoint-initdb.d/movies.json.gz:ro
  - ./dataset/reviews.json.gz:/docker-entrypoint-initdb.d/reviews.json.gz:ro
```

- **Archivos puntuales:** evita exponer archivos auxiliares o descomprimidos sueltos dentro de `dataset/`.
- **Solo lectura (`:ro`):** impide que el contenedor modifique o elimine archivos del repositorio local.

---

## 2. Script de inicialización (`dataset/mongo-init.sh`)

El script [mongo-init.sh](../../dataset/mongo-init.sh) ejecuta la carga inicial de forma idempotente respecto del volumen:

1. **Base de datos parametrizada:** toma el nombre de la variable `MONGO_INITDB_DATABASE` (por defecto `peliculas-proyectos`), manteniéndolo alineado con la configuración de `docker-compose.yml`.
2. **Descompresión por flujo (`gunzip -c | mongoimport`):** importa `movies.json.gz` (19.842 documentos) y `reviews.json.gz` (61.488 documentos) directamente por *pipe* sin escribir archivos temporales en `/docker-entrypoint-initdb.d/`.
3. **Índices iniciales:** crea los índices básicos de consulta (`movies`: `title`, `year`; `reviews`: `movie_id`, `user_id`, `{ movie_id, user_id }` no único). El índice único `{ user_id, movie_id }` sobre `reviews` se crea recién después de la consolidación de duplicados por `cleaning-service`.
4. **Marcador de finalización:** al terminar todo el proceso con éxito, crea `/data/db/.starflix-seed-done` dentro del volumen `mongo_data`.

---

## 3. Sincronización de `healthcheck` y uso con datos crudos

Durante un arranque en frío, el entrypoint oficial de `mongo:7.0` levanta una instancia temporal local (sin red externa) para ejecutar `/docker-entrypoint-initdb.d/`, la detiene al terminar y recién entonces inicia el `mongod` definitivo en `data_net`.

El `healthcheck` de `mongodb` verifica ambas condiciones:

```yaml
healthcheck:
  test: ["CMD-SHELL", "test -f /data/db/.starflix-seed-done && mongosh --quiet --eval \"quit(db.adminCommand('ping').ok ? 0 : 1)\""]
  interval: 10s
  timeout: 5s
  retries: 10
  start_period: 60s
```

- **Sin falsos positivos en frío:** evita que `depends_on: condition: service_healthy` libere a `repository` u otros servicios mientras la importación todavía está a medio camino.
- **Disponible con datos crudos:** `mongodb` pasa a `healthy` apenas finaliza la importación del dataset semilla, **antes** de que `cleaning-service` ejecute la curación. Así, el sistema puede servir el catálogo con datos crudos (respuestas parciales) en paralelo a la sanitización.

---

## 4. Comportamiento según modo de arranque

| Modo | Comando | Qué hace `mongodb` | Estado de los datos |
|---|---|---|---|
| **Arranque en frío (primera vez)** | `docker compose up --build` | `/data/db` está vacío → ejecuta `mongo-init.sh` una sola vez y crea `.starflix-seed-done`. | Quedan cargadas `movies` y `reviews` en crudo con los 5 índices iniciales. `cleaning-service` inicia la curación. |
| **Arranque en caliente** | `docker compose down` + `docker compose up` (o `restart`) | `/data/db` ya contiene datos → omite `/docker-entrypoint-initdb.d/`. `.starflix-seed-done` ya existe y `mongodb` queda `healthy` en segundos. | Todas las modificaciones en `movies`/`reviews` y las colecciones operativas creadas por la aplicación (`system_state`, `audit_logs`, `movies_quarantine`, `translations`, `users`) **persisten intactas**. |
| **Arranque en frío explícito** | `docker compose down -v` + `docker compose up --build` | Docker elimina el volumen `mongo_data` (incluyendo `.starflix-seed-done`). | Se vuelve a ejecutar `mongo-init.sh` desde cero y se reinicia el ciclo completo de arranque en frío. |

---

## 5. Referencias

- Ver [dataset.md](dataset.md) para detalles sobre el esquema crudo de `movies` y `reviews` y sus anomalías.
- Ver [modelo-datos.md](modelo-datos.md) para detalles sobre las colecciones operativas e índices post-curación.
- Ver [infraestructura.md](../arquitectura/infraestructura.md) para detalles sobre redes, volúmenes y servicios de Docker Compose.
- Ver [deploy.md](../specs/deploy.md) para detalles sobre los requerimientos de despliegue y persistencia.
- Ver [ciclo-vida.md](../specs/ciclo-vida.md) para detalles sobre la secuencia de arranque en frío, arranque en caliente y disponibilidad progresiva.
