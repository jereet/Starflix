# Ciclo de Vida, Estados de Arranque y Persistencia Atómica

Detalle de la gestión de estados operativos, coordinación con `cleaning-service` vía RabbitMQ y `Repository`, y esquema de persistencia en el volumen `recommendation_data`.

---

## 1. Distinción entre los dos tipos de "Cold Start"

En el diseño del servicio se distinguen explícitamente dos conceptos independientes que comparten nombre en la literatura:

1. **Cold Start de infraestructura (primer `docker compose up` sobre base sucia):**
   - Mientras el catálogo crudo está siendo saneado por `cleaning-service` o mientras `recommendation-service` ejecuta su indexación inicial (`indexStatus` en `pending` o `indexing`), los endpoints `/internal/recommendations` y `/internal/movies/{id}/similar` responden **estrictamente `423 Locked` (`RECOMMENDATIONS_INDEXING`)**.
   - Cada respuesta `423` incluye el header **`Retry-After: 10`** para que el cliente sepa cuándo reintentar.
   - **Razón arquitectónica:** evita recomendar películas duplicadas o calcular rankings sobre ratings corruptos aún no curados. El servicio expresa su propio estado en sus respuestas (`423` mientras no está operativo, `200` una vez listo, e `indexStatus` en `/health`); no se lo informa a ningún otro componente.
2. **Cold Start algorítmico (usuario o película sin historial suficiente una vez `ready`):**
   - Con el índice ya operativo (`indexStatus == "ready"`), las solicitudes sin `userId` o correspondientes a usuarios con menos de `MIN_USER_REVIEWS_FOR_PERSONALIZED` (`3`) reseñas válidas reciben `200 OK` con el ranking **Baseline Bayesiano** diversificado (`strategy: "popular"`), excluyendo cualquier película que el usuario ya hubiera calificado.

---

## 2. Modos de arranque y auto-recuperación

| Escenario | Condición al iniciar | Comportamiento de `RecommendationCoordinator` |
|---|---|---|
| **Arranque en frío (*Cold Start*)** | `recommendation_data` vacío y `systemState.curation.status` en `pending`/`running` | Permanece en `pending` (`423`), se suscribe a la cola durable `catalog.cleaned` en RabbitMQ y, al recibir el evento con `status == "done"`, barre `Repository`, entrena en CPU, guarda en disco, pasa a `ready` y publica `recommendations.ready` (índice nuevo). |
| **Arranque en caliente (*Warm Start*)** | Artefactos válidos presentes en `recommendation_data` | Verifica hashes SHA-256, carga matrices `.npz` y catálogo JSON en RAM en **`< 1 s`** sin barrer `Repository` y pasa de inmediato a `ready`. **No** publica `recommendations.ready`: no se construyó un índice nuevo. |
| **Auto-recuperación sin índice** | `recommendation_data` vacío (o corrupto), pero `Repository` ya reporta `curation.status == "done"` | La tarea de verificación inicial detecta que la curación ya concluyó previamente y dispara `build_and_activate` de forma autónoma sin quedarse esperando un evento `catalog.cleaned` ya emitido (y publica `recommendations.ready` al activar el índice nuevo). |
| **`catalog.cleaned` repetido** | Llega `catalog.cleaned` con el mismo `dataVersion` del índice ya activo | No reconstruye ni republica `recommendations.ready`; conserva el índice vigente. |
| **Curación degradada** | `curation.status == "degraded"` o evento con `status: "degraded"` | Mantiene el recomendador deshabilitado (`423`) sin construir índices sobre datos incompletos ni emitir `recommendations.ready`. |

### 2.1 Política de publicación de `recommendations.ready`

`recommendations.ready` se publica **solo** cuando `build_and_activate` construye, persiste y activa un índice nuevo (arranque en frío tras `catalog.cleaned`, auto-recuperación o un `catalog.cleaned` con un `dataVersion` distinto al activo). No se publica al cargar artefactos previos en arranque en caliente ni cuando llega un `catalog.cleaned` con el mismo `dataVersion` del índice activo.

---

## 3. Persistencia atómica y segura en `recommendation_data` (`storage.py`)

Los artefactos se almacenan en `DATA_DIR` (por defecto `/data`, montado al volumen Docker `recommendation_data`) **sin utilizar `pickle`** (`allow_pickle=False`), eliminando riesgos de ejecución arbitraria o incompatibilidades binarias entre versiones menores de Python:

1. **`matrices.npz`:** archivo comprimido NumPy con arreglos tipados `int32`:
   - `popular_indices`: ranking general pre-diversificado.
   - `user_top_indices`: matriz `(U, 24)` con el Top-K personalizado por usuario.
   - `similar_top_indices`: matriz `(N, 20)` con el Top-K de similares por película.
   - `user_review_counts`, `rated_offsets` y `rated_flat`: codificación plana tipo CSR de los conjuntos de películas ya calificadas por cada usuario.
2. **`catalog.json`:** lista ordenada de `MovieSummary` e identificadores `userIds`.
3. **`manifest.json`:** metadatos del índice (`schemaVersion`, `version`, `dataVersion`, `indexedAt`, `movieCount`, `userCount`) junto con los hashes **`matricesSha256`** y **`catalogSha256`**.

### Protocolo de escritura atómica
1. Se escriben `matrices.npz.<pid>.tmp` y `catalog.json.<pid>.tmp` en el mismo sistema de archivos (`/data`).
2. Se calculan sus hashes SHA-256 y se promueven ambos archivos mediante `os.replace` (operación atómica POSIX sobre el mismo volumen).
3. Recién entonces se escribe `manifest.json.<pid>.tmp` y se confirma `manifest.json` con `os.replace` en último lugar. Si un contenedor se interrumpe a mitad de escritura, en el siguiente arranque `load_index_if_valid` detecta ausencia o discrepancia de SHA-256, limpia/ignora el estado parcial y reconstruye limpiamente desde `Repository`.

---

## 4. Alcance de actualización del índice

De acuerdo con el diseño objetivo del sistema para el flujo de evaluación (`docker compose up --build` en frío y reinicios posteriores en caliente), el índice se construye al completarse la curación del catálogo (`catalog.cleaned`, deduplicando por `dataVersion`) y se reutiliza desde disco en reinicios subsiguientes, sin ejecutar ciclos continuos de reentrenamiento por cada interacción individual ingresada en la cola `interactions`.

---

## 5. Referencias

- Ver [arquitectura.md](arquitectura.md) para detalles sobre `RecommendationCoordinator` y el uso de `asyncio.to_thread`.
- Ver [contrato-http-y-eventos.md](contrato-http-y-eventos.md) para detalles sobre los payloads de `catalog.cleaned` y `recommendations.ready`.
