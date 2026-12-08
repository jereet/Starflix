# Decisiones de diseño de `cleaning-service`

Registro tipo ADR de las decisiones que definen el comportamiento del servicio. Cada entrada indica el contexto, las alternativas evaluadas, la decisión y sus consecuencias.

---

## D1. Reparto entre GraphQL determinístico y `Repository MCP` + LLM

- **Contexto:** `repository` ofrece dos puertas: GraphQL (barridos por cursor y escrituras en lote) y `Repository MCP` (herramientas con guardrails y auditoría automática pensadas para un LLM).
- **Alternativas:**
  - **A.** MCP solo para inferir ratings nulos.
  - **B.** Pipeline híbrido: el volumen pesado por GraphQL y MCP en los puntos con valor semántico.
  - **C.** Agente autónomo que decide libremente qué herramientas MCP llamar.
- **Decisión:** **B**, sin LLM en la etapa estructural de `reviews`.
  - GraphQL para todo lo determinístico, la cuarentena, los índices, `materializeUsers`, `system_state` y las lecturas de auditoría.
  - MCP + LLM en tres puntos:
    1. `get_curation_snapshot()` al inicio y al cierre, como diagnóstico registrado en los logs y en las métricas de `system_state`.
    2. Años de `movies` con más de un candidato, con `get_anomalous_movies_batch` → `apply_movie_curation_decisions`.
    3. Reseñas con `rating: null`, con `get_unrated_reviews_batch` → `apply_review_inferences`.
- **Consecuencias:** las etapas determinísticas son rápidas e idempotentes. El LLM solo ve lo que las reglas no pueden resolver con certeza. Se descartó C por lento, costoso en contexto y poco determinista sobre 81.000 documentos.

## D2. Reseñas de películas duplicadas enviadas a cuarentena

- **Alternativas:** **A.** Dejarlas caer como `orphan_review`. **B.** Reasignarlas a la película canónica, lo que requiere cambios en `repository`.
- **Decisión:** **A.** La reasignación queda como mejora opcional fuera del repositorio.
- **Consecuencias:** `repository` no cambia. Se pierden las reseñas que apuntaban a una copia duplicada, y cada baja queda auditada.

## D3. Ratings y usuarios inválidos en `reviews`, y rating de IMDb fuera de rango

- **Decisión:**
  - **Ratings de `reviews`:**
    - Los ratings en texto `"1".."5"` se convierten a entero.
    - Los ratings fuera de `1..5` (`-1`, `0`, `6`, `10`, `100`, `999`) pasan a `null` para que el LLM los infiera desde el comentario (o elimine la reseña si no hay opinión evaluable).
    - Estas conversiones y anulaciones se auditan como `spam_review` con `field: "rating"`, porque el enum cerrado `AuditAnomalyType` no tiene una categoría específica.
  - **Usuarios inválidos:** las reseñas con `user_id` fuera de `usr_0001..usr_2000` se eliminan, auditadas como `spam_review` con `field: "user_id"`.
    - `""` y `"usr_0000"` son *placeholders* anónimos: todas esas reseñas traen `user_name: "Anonymous"` y `user_email: ""`.
    - Conservarlos agruparía votos de personas distintas bajo un perfil ficticio y generaría colisiones falsas en el índice único `(user_id, movie_id)`.
  - **Rating de IMDb (`movies.imdb.rating`):** se resuelve con una **regla determinística**: valores en `(10, 100]` son la misma nota en escala 0-100 y se dividen por 10 (`84` → `8.4`); negativos o mayores a 100 pasan a `null`.
    - **Decisión original:** delegarlo al LLM. Se cambió después de medir con `qwen2.5:1.5b`: el modelo calculaba mal el reescalado (`53` → `10.0`) y, aun limitado a clasificar "escala 0-100" o "irrecuperable", acertaba de forma casi aleatoria (`84` y `60` como irrecuperables, `14.5` como escala 0-100).
    - **Sin texto de apoyo:** a diferencia de las reseñas, `imdb.rating` es un agregado externo sin texto asociado que el modelo pueda interpretar.
    - **Dónde sigue el LLM:** en los ratings fuera de rango de `reviews`, donde el comentario sí permite inferir la nota (por ejemplo, `92` con "es un asco" → 1 estrella).
- **Consecuencias:** el lote del LLM crece de ~900 a ~2.100 reseñas, compensado por la caché por comentario (D6). La etapa semántica de `movies` queda reducida a los años con varios candidatos.

## D4. Fechas de reseñas

- **Decisión:**
  - Las fechas epoch, `YYYY-MM-DD` y `DD/MM/YYYY` que sean `<= now()` se convierten a `BSON Date` (`invalid_date`, `fixed`).
  - Las fechas no interpretables (`"yesterday"`, `"circa YYYY"`) y las futuras (`> now()`, incluidas las `BSON Date` de 2027 del dataset) **eliminan la reseña** (`invalid_date`, `removed`).
- **Consecuencias:** no se inventan fechas y ninguna reseña sobreviviente queda con fecha inválida.

## D5. Stack

Python 3.12 con `FastAPI`, `uvicorn`, `httpx`, `mcp>=1.30,<2`, `pydantic-settings`, `aio-pika`, `pytest` y `pytest-asyncio`. Se eligió por el SDK oficial de MCP (ya usado en los tests de `repository`) y por Pydantic para validar la salida estructurada del LLM.

## D6. Proveedor de LLM

- **Decisión:**
  - **Solo LLM local** (`ollama`) detrás del puerto `LLMProvider`.
  - **Modelo:** por defecto `qwen2.5:1.5b`; `qwen2.5:3b` se configura con `CLEANING_LLM_MODEL`. En CPU de gama media (Ryzen 5 5500U), el 1.5b completa la inferencia de reseñas en ~23–25 min con la salida mínima de D12 y 4 lotes concurrentes.
  - **Caché de inferencias por comentario normalizado:** las ~2.100 reseñas sin rating tienen ~840 textos únicos.
  - **Espera del modelo:** hasta 600 s a que esté descargado.
  - **Ante falla:** `degraded` sin publicar `catalog.cleaned`, con reintento en segundo plano cada 45 s.
- **Consecuencias:** `docker compose up --build` funciona sin API keys. El estado `degraded` y el puerto `LLMProvider` quedan listos para sumar un proveedor en la nube en el futuro.

## D7. Modelo persistido en volumen

- **Decisión:** volumen nombrado `ollama_models` y descarga (`pull`) en segundo plano, en paralelo al resto del sistema.
  - Ni `frontend`, ni `api-gateway`, ni `catalog-service` dependen de `ollama`.
  - `cleaning-service` ejecuta las fases determinísticas mientras el modelo se descarga.
- **Consecuencias:** la primera visualización en el navegador no espera la descarga. El modelo se vuelve a descargar solo después de `docker compose down -v`.

## D8. Índices post-curación

- **Decisión:**
  - **Cuándo:** `ensurePostCurationIndexes` se invoca después de consolidar duplicados y antes de marcar `done`.
  - **Qué crea:** `movies.genres`, índices de `audit_logs` y el índice **único** `reviews(user_id, movie_id)`.
  - **Si devuelve `CONFLICT`:** se reejecuta la consolidación de votos una vez; si persiste, se aborta sin marcar `done`.
  - **En el arranque en caliente:** se vuelve a invocar, porque es idempotente.
- **Consecuencias:** el índice único funciona como verificación final de integridad. Además, el `upsert` por `(user_id, movie_id)` del `interaction-worker` depende de él.

## D9. Estado HTTP del servicio (consulta C1)

- **Contexto:** las specs piden que los consumidores puedan conocer el estado de la curación por HTTP. El gateway hoy se entera por RabbitMQ y por el header `X-Curation-Status` de `catalog-service`.
- **Decisión:** no se crea una ruta nueva. `GET /health` informa el estado persistido (`curationStatus`, `runId`, `dataVersion`), igual que `recommendation-service` expone `indexStatus`.
- **Consecuencias:** `catalog.cleaned` se publica solo al alcanzar `done`, nunca en `degraded` ni en el arranque en caliente.

## D10. Doble registro de auditoría en ratings anulados (consulta C3)

- **Contexto:** cuando un rating como `999` pasa a `null`, la herramienta MCP `apply_review_inferences` lee el `before` desde MongoDB, que para entonces ya es `null`.
- **Decisión:** se registran dos entradas: la anulación determinística (`spam_review`, `field: rating`, `before: 999`, `after: null`, `fixed`) y la inferencia (`llm_rating_inference`, `null → 4`).
- **Consecuencias:** `totalRecords` crece levemente, pero se conserva la trazabilidad completa del valor original.

## D11. Documentación junto a cada funcionalidad (consulta C4)

Cada archivo de `docs/` se crea o amplía en el mismo commit que la funcionalidad que documenta.


## D12. Salida mínima del LLM para entrar en el tiempo objetivo en CPU

- **Contexto:** medido sobre la máquina de referencia (Ryzen 5 5500U, Docker Desktop), `qwen2.5:1.5b` genera ~7,5 tokens/s. Con justificación libre por ítem, un lote de 10 reseñas generaba ~640 tokens (~90 s): las ~850 reseñas únicas habrían llevado más de 2 horas.
- **Alternativas medidas:**
  - **Justificación libre:** ~640 tokens cada 10 ítems.
  - **Objetos numerados `{n, label}` en lotes de 20:** 56 s cada 20 ítems, con buena alineación.
  - **Arreglo de etiquetas en lotes de 20:** 28 s, pero el modelo desalinea posiciones a partir del ítem 9.
  - **Arreglo de etiquetas en lotes de 5:** 19 s cada 20 ítems, con alineación correcta.
- **Decisión:** el modelo devuelve un arreglo de longitud exacta, forzada por el JSON Schema, en lotes de 5 (`LLM_BATCH_SIZE`).
  - **Reseñas:** una etiqueta de un enum en español por ítem. `muy positiva` → 5, `positiva` → 4, `mixta` → 3, `negativa` → 2, `muy negativa` → 1, `sin opinión` → baja de la reseña.
  - **Películas:** la posición del año candidato elegido, o `null`, por ítem.
  - **Justificación de `/audit`:** se arma a partir de esa clasificación del modelo (por ejemplo, «El modelo clasificó la opinión como "positiva", equivalente a 4 estrellas»). La confianza queda en `null`.
- **Consecuencias:** con 4 lotes concurrentes, los ~1.250 textos únicos se resuelven a ~1,1 s cada uno, unos 23–25 minutos en la máquina de referencia (medido sobre el dataset). La justificación es menos rica que un texto libre, pero sigue siendo la decisión emitida por el modelo y es trazable. Con GPU o un proveedor en la nube se podría volver a la justificación libre sin cambiar el resto del pipeline.

---

## Referencias

- Ver [flujo-curacion.md](flujo-curacion.md) para detalles sobre las reglas exactas de cada fase.
- Ver [curacion.md](../../../docs/specs/curacion.md) para detalles sobre los requerimientos verificables de la curación.
- Ver [dataset.md](../../../docs/datos/dataset.md) para detalles sobre los conteos de anomalías del dataset semilla.
