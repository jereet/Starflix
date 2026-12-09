# Pruebas de `cleaning-service`

## Unitarias (`tests/unit`)

Corren sin Docker ni red. `tests/fakes.py` ofrece dobles en memoria que imitan la semántica de `repository` (lotes por cursor, parches, cuarentena, auditoría idempotente por clave), de la sesión MCP, del LLM y del publicador de eventos.

| Área | Archivo | Qué cubre |
|---|---|---|
| Configuración | `test_config.py` | Valores por defecto, normalización de URLs y límites. |
| HTTP | `test_http_basics.py`, `test_audit_routes.py` | `/health` con estado de curación, `X-Request-Id`, sobre de errores, contrato exacto de `/internal/audit/*` y errores `400`/`503`. |
| Clientes | `test_repository_graphql.py`, `test_repository_mcp.py`, `test_gemini_provider.py`, `test_rabbitmq.py` | Variables GraphQL y traducción de errores. Parseo de resultados MCP. Proveedor de Gemini: descarte del razonamiento, parseo tolerante, backoff ante `429`/`503` y verificación de clave. Sobre de `catalog.cleaned`. |
| Reglas puras | `test_movies_rules.py`, `test_reviews_rules.py` | Cada anomalía del dataset (años, duraciones, géneros, IMDb, títulos, usuarios, spam, comentarios sin opinión, fechas, ratings), duplicados, reasignación de reseñas a la película canónica (D2) y regla del voto que sobrevive. |
| Fases | `test_movies_stage.py`, `test_reviews_stage.py`, `test_semantic_movies.py`, `test_semantic_reviews.py` | Aplicación por lotes, auditoría con `before`/`after`, idempotencia de una segunda corrida (incluidas las reseñas con comentario sin opinión ya vaciado, D14), reasignación de reseñas de duplicadas con consolidación posterior de votos, caché por comentario, comentarios vacíos o sin opinión que no llegan al LLM, reintentos y bajas por respuestas inválidas del LLM. |
| Ciclo de vida | `test_coordinator.py` | Arranque en frío completo, arranque en caliente sin reprocesar, `degraded` sin publicar y su recuperación con el mismo `runId`, y conflicto del índice único. |

```bash
cd services/cleaning-service
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
```

## Integración (`tests/integration`)

Son de solo lectura contra un `repository` real con el dataset cargado. Verifican que las operaciones GraphQL y MCP que usa el pipeline existan y respondan con la forma esperada, que las reglas acepten documentos reales y que las rutas de auditoría funcionen. Se omiten si no está definida `CLEANING_IT_REPOSITORY_URL`.

Como `repository` no publica puertos al host, se ejecutan desde un contenedor dentro de `backend_net`:

```bash
docker compose up -d --build mongodb rabbitmq repository cleaning-service
docker compose exec -e CLEANING_IT_REPOSITORY_URL=http://repository:8000 \
  cleaning-service python -m pytest tests/integration
```

## Prueba de punta a punta

Arranque en frío completo con `docker compose` sobre el dataset semilla, con volúmenes nuevos y `gemma-4-26b-a4b-it` en el plan gratuito de la API de Gemini. Medido sobre la máquina de referencia, un Ryzen 5 5500U:

| Tramo | Duración | Resultado |
|---|---|---|
| MongoDB (carga del dataset) + `repository` | ~46 s | — |
| Fases 1 a 4 (determinísticas) | ~25 s | 2.454 películas corregidas. 712 en cuarentena (667 grupos). 2.099 reseñas eliminadas y 5.255 corregidas (incluye 2.329 reasignadas a la película canónica). 440 votos consolidados. |
| Fase 5a | ~1 s | Sin años ambiguos: la fecha de estreno resolvió todos. |
| Fase 5b | ~8 min | 2.129 reseñas, 1.288 aciertos de caché, 35 llamadas al LLM y reintentos por `503` recuperados. |
| **Total hasta `catalog.cleaned`** | **~9 min** | `system_state` en `done`, evento publicado en la cola durable y `/health` en `done`. |

Las cifras de la corrida difieren de los conteos sobre el dataset crudo (691 copias en 647 grupos y 458 pares de votos duplicados, ver [contratos.md](contratos.md)): la deduplicación se aplica después de normalizar títulos y años, lo que agrupa más copias, y la consolidación de votos corre después de eliminar reseñas inválidas y de reasignar las de películas duplicadas.

El volumen de la fase 5b varía levemente entre arranques (~2.050 a ~2.130 reseñas sin rating); la tabla registra la última medición.

También se verificó la reanudación idempotente: un reinicio a mitad de la fase 5b retoma con el mismo `runId` y las fases 1 a 4 terminan sin cambios en ~20 s.

---

## Referencias

- Ver [flujo-curacion.md](flujo-curacion.md) para detalles sobre las reglas que validan las pruebas.
