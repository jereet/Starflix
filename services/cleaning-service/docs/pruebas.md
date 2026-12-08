# Pruebas de `cleaning-service`

## Unitarias (`tests/unit`)

Corren sin Docker ni red. `tests/fakes.py` ofrece dobles en memoria que imitan la semántica de `repository` (lotes por cursor, parches, cuarentena, auditoría idempotente por clave), de la sesión MCP, del LLM y del publicador de eventos.

| Área | Archivo | Qué cubre |
|---|---|---|
| Configuración | `test_config.py` | Valores por defecto, normalización de URLs y límites. |
| HTTP | `test_http_basics.py`, `test_audit_routes.py` | `/health` con estado de curación, `X-Request-Id`, sobre de errores, contrato exacto de `/internal/audit/*` y errores `400`/`503`. |
| Clientes | `test_repository_graphql.py`, `test_repository_mcp.py`, `test_gemini_provider.py`, `test_rabbitmq.py` | Variables GraphQL y traducción de errores. Parseo de resultados MCP. Proveedor de Gemini: descarte del razonamiento, parseo tolerante, backoff ante `429`/`503` y verificación de clave. Sobre de `catalog.cleaned`. |
| Reglas puras | `test_movies_rules.py`, `test_reviews_rules.py` | Cada anomalía del dataset (años, duraciones, géneros, IMDb, títulos, usuarios, spam, fechas, ratings), duplicados y regla del voto que sobrevive. |
| Fases | `test_movies_stage.py`, `test_reviews_stage.py`, `test_semantic_movies.py`, `test_semantic_reviews.py` | Aplicación por lotes, auditoría con `before`/`after`, idempotencia de una segunda corrida, caché por comentario, reintentos y bajas por respuestas inválidas del LLM. |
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

La curación completa se verificó con `docker compose` sobre el dataset semilla, usando volúmenes nuevos. Las fases determinísticas 1 a 4 tardan alrededor de 25 s. La descarga del modelo corre en paralelo y termina antes. El resultado se inspecciona en `GET /internal/audit/summary` y en los logs del servicio, que informan los totales de cada fase.

---

## Referencias

- Ver [flujo-curacion.md](flujo-curacion.md) para detalles sobre las reglas que validan las pruebas.
