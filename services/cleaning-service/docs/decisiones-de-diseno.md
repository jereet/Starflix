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
  - MCP + LLM (Gemma 4, ver D13) en tres puntos:
    1. `get_curation_snapshot()` al inicio y al cierre, como diagnóstico registrado en los logs y en las métricas de `system_state`.
    2. Años de `movies` con más de un candidato, con `get_anomalous_movies_batch` → `apply_movie_curation_decisions`.
    3. Reseñas con `rating: null`, con `get_unrated_reviews_batch` → `apply_review_inferences`.
- **Consecuencias:** las etapas determinísticas son rápidas e idempotentes. El LLM solo ve lo que las reglas no pueden resolver con certeza. Se descartó C por lento, costoso en contexto y poco determinista sobre 81.000 documentos.

## D2. Reseñas de películas duplicadas enviadas a cuarentena

- **Contexto:** la fase 2 manda 691 copias duplicadas a `movies_quarantine`; sus reseñas quedan apuntando a una película que ya no está en `movies`.
- **Alternativas:** **A.** Dejarlas caer como `orphan_review`. **B.** Reasignarlas a la película canónica.
- **Decisión:** **B.** En la fase 3, una reseña cuyo `movie_id` está en cuarentena se reasigna a la canónica con `bulkCurateReviews` (`movieId` en el parche) y se audita como `duplicate_movie_review`, `field: movie_id`, `status: fixed`, con la copia en `before` y la canónica en `after`.
  - **Mapa copia → canónica:** se lee de `movies_quarantine` (`quarantinedMovies`, campo `_quarantine.canonicalMovieId`) y no del resultado en memoria de la fase 2. Así, una corrida reanudada después de la deduplicación sigue reasignando.
  - **Destino inválido:** si la canónica no existe en `movies`, la reseña sigue el camino anterior y se elimina como `orphan_review`. `repository` vuelve a validar que el destino exista (`NOT_FOUND`).
  - **Resto de las reglas:** la reseña reasignada sigue sujeta a las demás reglas de la fase 3. Si después cae por usuario, comentario o fecha, solo se audita esa baja y no se reasigna.
  - **Colisiones `(user_id, canónica)`:** la fase 4 corre después y agrupa sobre los `movie_id` ya reasignados, así que consolida esos votos con la regla habitual antes de crear el índice único de la fase 6.
  - **Tipo propio:** se eligió `duplicate_movie_review` y no `duplicate_movie` para que la métrica de películas en cuarentena no se mezcle con la de reseñas (ver D3).
- **Consecuencias:** se conservan las opiniones sobre las copias duplicadas. `repository` suma `movieId` a `ReviewCurationPatchInput`. La reasignación es idempotente: al reanudar con el mismo `runId`, una reseña ya movida no vuelve a generar cambios y su auditoría se reescribe sobre el mismo `_id` determinístico.

## D3. Ratings y usuarios inválidos en `reviews`, y rating de IMDb fuera de rango

- **Decisión:**
  - **Ratings de `reviews`:**
    - Los ratings en texto `"1".."5"` se convierten a entero.
    - Los ratings fuera de `1..5` (`-1`, `0`, `6`, `10`, `100`, `999`) pasan a `null` para que el LLM los infiera desde el comentario (o elimine la reseña si no hay opinión evaluable).
    - Estas conversiones y anulaciones se auditan como `invalid_review_rating` (`field: "rating"`, `status: fixed`).
  - **Usuarios inválidos:** las reseñas con `user_id` fuera de `usr_0001..usr_2000` se eliminan, auditadas como `invalid_review_user` (`field: "user_id"`, `status: removed`).
    - `""` y `"usr_0000"` son *placeholders* anónimos: todas esas reseñas traen `user_name: "Anonymous"` y `user_email: ""`.
    - Conservarlos agruparía votos de personas distintas bajo un perfil ficticio y generaría colisiones falsas en el índice único `(user_id, movie_id)`.
  - **Rating de IMDb (`movies.imdb.rating`):** se resuelve con una **regla determinística**: valores en `(10, 100]` son la misma nota en escala 0-100 y se dividen por 10 (`84` → `8.4`); negativos o mayores a 100 pasan a `null`.
    - **Decisión original:** delegarlo al LLM. Se cambió después de medir con el LLM local (`qwen2.5:1.5b`, D6): el modelo calculaba mal el reescalado (`53` → `10.0`) y, aun limitado a clasificar "escala 0-100" o "irrecuperable", acertaba de forma casi aleatoria (`84` y `60` como irrecuperables, `14.5` como escala 0-100).
    - **Sin texto de apoyo:** a diferencia de las reseñas, `imdb.rating` es un agregado externo sin texto asociado que el modelo pueda interpretar.
    - **Dónde sigue el LLM:** en los ratings fuera de rango de `reviews`, donde el comentario sí permite inferir la nota (por ejemplo, `92` con "es un asco" → 1 estrella).
  - **Taxonomía de auditoría:** cada tipo de `AuditAnomalyType` nombra una única causa, y la acción aplicada se lee en `status`.
    - Antes, `spam_review` agrupaba comentarios basura, usuarios inválidos y ratings convertidos por falta de categorías. Así la métrica de `/audit` no reflejaba lo que pasó.
    - Ahora `spam_review` queda solo para comentarios basura o sin opinión evaluable, y se suman `invalid_review_user` e `invalid_review_rating` a `repository`, `api-gateway` y el frontend.
    - Los tipos que mezclan acciones, como `invalid_date` (fechas corregidas y reseñas eliminadas), se desglosan con `byTypeAndStatus` en `/internal/audit/summary`.
- **Consecuencias:** el lote del LLM crece de ~900 a ~2.100 reseñas, compensado por la caché por comentario: ~1.250 textos únicos. La etapa semántica de `movies` queda reducida a los años con varios candidatos.

## D4. Fechas de reseñas

- **Decisión:**
  - Las fechas epoch, `YYYY-MM-DD` y `DD/MM/YYYY` que sean `<= now()` se convierten a `BSON Date` (`invalid_date`, `fixed`).
  - Las fechas no interpretables (`"yesterday"`, `"circa YYYY"`) y las futuras (`> now()`, incluidas las `BSON Date` de 2027 del dataset) **eliminan la reseña** (`invalid_date`, `removed`).
- **Consecuencias:** no se inventan fechas y ninguna reseña sobreviviente queda con fecha inválida.

## D5. Stack

Python 3.12 con `FastAPI`, `uvicorn`, `httpx`, `mcp>=1.30,<2`, `pydantic-settings`, `aio-pika`, `pytest` y `pytest-asyncio`. Se eligió por el SDK oficial de MCP (ya usado en los tests de `repository`) y por Pydantic para validar la salida estructurada del LLM.

## D6. Proveedor de LLM local (reemplazada por D13)

Se usó primero un LLM local (`qwen2.5:1.5b` en Ollama) para no depender de claves externas. Ver D13 para detalles sobre por qué se reemplazó.

## D7. Modelo local persistido en volumen (reemplazada por D13)

El servicio `ollama` y el volumen `ollama_models` se eliminaron junto con el LLM local.

## D8. Índices post-curación

- **Decisión:**
  - **Cuándo:** `ensurePostCurationIndexes` se invoca después de consolidar duplicados y antes de marcar `done`.
  - **Qué crea:** `movies.genres`, índices de `audit_logs` y el índice **único** `reviews(user_id, movie_id)`.
  - **Si devuelve `CONFLICT`:** se reejecuta la consolidación de votos una vez; si persiste, se aborta sin marcar `done`.
  - **En el arranque en caliente:** se vuelve a invocar, porque es idempotente.
- **Consecuencias:** el índice único funciona como verificación final de integridad. Además, el `upsert` por `(user_id, movie_id)` del `interaction-worker` depende de él.

## D9. Estado HTTP del servicio (consulta C1)

- **Contexto:** las specs piden que los consumidores puedan conocer el estado de la curación por HTTP. Ningún servicio informa el estado de otro: cada consumidor se entera por `catalog.cleaned` o por `systemState` en `repository`.
- **Decisión:** no se crea una ruta nueva. El estado de la curación se expone en `GET /health` (`curationStatus`, `runId`, `dataVersion`), igual que `recommendation-service` expone `indexStatus`, y en `curationStatus` de `GET /internal/audit/summary`.
- **Consecuencias:** `catalog.cleaned` se publica solo al alcanzar `done`, nunca en `degraded` ni en el arranque en caliente.

## D10. Doble registro de auditoría en ratings anulados (consulta C3)

- **Contexto:** cuando un rating como `999` pasa a `null`, la herramienta MCP `apply_review_inferences` lee el `before` desde MongoDB, que para entonces ya es `null`.
- **Decisión:** se registran dos entradas: la anulación determinística (`invalid_review_rating`, `field: rating`, `before: 999`, `after: null`, `fixed`) y la inferencia (`llm_rating_inference`, `null → 4`).
- **Consecuencias:** `totalRecords` crece levemente, pero se conserva la trazabilidad completa del valor original.

## D11. Documentación junto a cada funcionalidad (consulta C4)

Cada archivo de `docs/` se crea o amplía en el mismo commit que la funcionalidad que documenta.


## D12. Salida mínima del LLM local (reemplazada por D13)

Con el modelo local se había reducido la salida a etiquetas de sentimiento en lotes de 5 para entrar en el tiempo objetivo. Con Gemma 4 en la nube se vuelve a la justificación libre por reseña.

## D13. Gemma 4 vía la API de Gemini en lugar del LLM local

- **Contexto:** se midió el LLM local sobre la máquina de referencia (Ryzen 5 5500U, Docker Desktop).
  - **Velocidad:** `qwen2.5:1.5b` genera ~7,5 tokens/s. La inferencia de reseñas (~1.250 textos únicos) lleva unos 25 minutos incluso con salida mínima y 4 lotes concurrentes.
  - **Calidad:** contra las calificaciones reales del dataset, 39% de acierto exacto y 90% dentro de ±1 estrella.
  - **Modelo más chico:** `qwen2.5:0.5b` es el doble de rápido, pero su calidad es inaceptable.
  - **VADER:** un prefiltro léxico dio peor resultado que el LLM (29% exacto).
- **Restricción de la evaluación:** la cátedra puede cargar un `.env` con claves que el equipo entrega por mail, así que un proveedor externo es viable para la evaluación.
- **Alternativas evaluadas** (planes gratuitos):
  - `gemini-2.5-flash-lite`: 10 RPM y muchos reportes de `503`.
  - OpenRouter: 50 solicitudes por día sin créditos.
  - Groq: el límite de tokens por minuto lo vuelve lento.
  - Cerebras: ya no tiene plan gratuito.
  - Gemma 4 por la API de Gemini: 30 RPM.
- **Decisión:**
  - **Modelo:** `gemma-4-26b-a4b-it` con la API nativa de Gemini, **sin LLM de respaldo**.
  - **Lotes:** de 25 reseñas con justificación libre en español, y 2 lotes concurrentes.
  - **Resiliencia:** backoff exponencial con jitter ante `429` y `503`.
  - **Se elimina** el servicio `ollama` con su volumen y `OllamaProvider`.
- **Medido:**
  - **Calidad:** 83% de acierto exacto y 97–98% dentro de ±1 estrella.
  - **Velocidad:** ~0,67 s por reseña, lo que deja la fase 5b en ~14 minutos.
  - **Razonamiento interno:** hay que desactivarlo (`thinkingLevel: minimal`) y descartar sus partes de la respuesta.
- **Consecuencias:**
  - **Sin clave**, o con el servicio de Google saturado por largo tiempo, la curación completa las fases determinísticas y queda en `degraded` hasta que el LLM responda.
  - **El arranque de la plataforma** ya no descarga ningún modelo.
- Ver [proveedor-llm.md](proveedor-llm.md) para detalles sobre la configuración y las mediciones.

## D14. Comentarios sin opinión: se clasifican en lugar de eliminarse

- **Contexto:** el dataset semilla trae reseñas con rating válido y comentarios que no expresan opinión. Conteos en el dataset crudo (trim + minúsculas): `"n/a"` 152 (incluye `"N/A"`), `"ok"` 94, `"no comment"` 94 e `"idk"` 89, todas con rating `1..5`.
- **Decisión:**
  - **Clasificar y no purgar:** el voto es un dato útil para el catálogo y las recomendaciones; solo el texto sobra. Se conserva la reseña, el comentario pasa a `null` y se audita como `spam_review` (`field: "comment"`, `status: fixed`, `before` = texto original, `after` = `null`).
  - **Sin rating recuperable:** si el rating es nulo o queda nulo por las reglas de D3, no hay texto del que inferirlo y la reseña se elimina (`spam_review`, `removed`). La fase 5b tampoco manda al LLM comentarios vacíos o sin opinión: los elimina sin consultarlo.
  - **Conjunto cerrado:** `ok`, `idk`, `n/a` y `no comment`. Otros textos cortos frecuentes no entran: `"good"` y `"nice"` sí opinan, y `"1234"`, `"asdf"`, `"asdfghjkl"` o `"movie"` son relleno, no una opinión neutra.
  - **Valor vaciado `null` y no `""`:**
    - Para el resto del sistema son equivalentes: `repository` mapea `comment: null` a `""` en `Review` y el frontend oculta los comentarios vacíos.
    - Pero `""` es basura original del dataset (111 reseñas con `""` exacto y 85 solo con espacios), así que una reanudación con el mismo `runId` no podría distinguir un `""` vaciado de uno original y eliminaría el voto ya clasificado.
    - El dataset crudo no trae ninguna reseña con `comment: null` ni sin el campo, así que `null` identifica sin ambigüedad a las reseñas ya clasificadas: `is_junk_comment` no lo trata como basura, mientras que un comentario ausente o que no es texto sigue eliminándose.
- **Consecuencias:** la fase 3 es idempotente: una segunda pasada no ve cambios en las reseñas clasificadas y su auditoría `fixed` no se pisa con una baja. Las reseñas de usuarios (`source: "user"`) nunca se clasifican.

## D15. Reseñas que el LLM no puede calificar: baja en lugar de `degraded`

- **Contexto:** en la fase 5b hay dos maneras de que una reseña con `rating: null` no reciba una calificación:
  - **El modelo responde, pero sin una decisión válida para la reseña:** JSON no interpretable, ítem ausente, `rating` fuera de `1..5`, decimal o booleano, o una acción desconocida.
  - **El modelo decide `remove_review`:** el prompt le pide esa acción cuando el comentario no tiene opinión evaluable (texto sin sentido, marcadores como `ok`, `idk` o `asdf`, o hechos neutros sin valoración).
- **Comportamiento exacto** (`app/pipeline/semantic_reviews.py`):
  - **Respuesta inválida:** los ítems sin decisión válida, o el lote entero si la respuesta no es JSON interpretable (`LLMResponseError`), se reintentan hasta `LLM_MAX_RETRIES` veces más (por defecto, 3 intentos en total). Agotados los reintentos, la reseña se elimina (`llm_rating_inference`, `status: removed`) con la justificación "El modelo no devolvió una calificación válida tras N intentos".
  - **`remove_review` del modelo:** se acepta tal cual y la reseña se elimina con la justificación redactada por el modelo.
  - **Proveedor caído:** a esta baja **no** se llega si el proveedor no responde. Un `429`/`5xx` o un error de red se reintentan dentro del proveedor hasta `LLM_MAX_ATTEMPTS` con backoff; agotados esos intentos, o ante un rechazo no transitorio (por ejemplo, clave inválida), se lanza `LLMUnavailableError`, que corta la fase sin escribir la ventana en curso y pasa la curación a `degraded` (D13). Al recuperarse el LLM, la corrida se reanuda con el mismo `runId`.
- **Decisión:** se mantiene la baja en los dos primeros casos y `degraded` solo para la indisponibilidad del proveedor.
  - **Cumple la spec:** la curación exige eliminar las reseñas sin opinión evaluable y las que, agotados los reintentos, no obtienen una calificación entera válida.
  - **No se pierde ningún voto:** son reseñas sin rating; lo único que se descarta es un texto que no se pudo asociar a una calificación.
  - **No se bloquea la plataforma** por unos pocos ítems que el modelo no sabe resolver: si esos fallos pasaran la curación a `degraded`, nunca se publicaría `catalog.cleaned`.
- **Consecuencias:**
  - **Hechos neutros:** un comentario que solo describe la película, sin valorarla, también se elimina. Se acepta porque no hay de dónde inferir la nota y la spec no admite reseñas sin rating tras la curación.
  - **Trazabilidad:** cada baja queda en `/audit` con su justificación, lo que permite distinguir la decisión del modelo de la baja por reintentos agotados.

---

## Referencias

- Ver [flujo-curacion.md](flujo-curacion.md) para detalles sobre las reglas exactas de cada fase.
- Ver [curacion.md](../../../docs/specs/curacion.md) para detalles sobre los requerimientos verificables de la curación.
- Ver [dataset.md](../../../docs/datos/dataset.md) para detalles sobre los conteos de anomalías del dataset semilla.
