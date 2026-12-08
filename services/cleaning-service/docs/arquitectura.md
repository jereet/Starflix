# Arquitectura interna de `cleaning-service`

Proceso único asíncrono (Python 3.12, FastAPI + uvicorn) con dos planos que comparten el event loop:
- **Plano HTTP:** `GET /health` y `GET /internal/audit/*`, consumidas por `api-gateway`.
- **Plano worker:** `CurationCoordinator`, una tarea en segundo plano iniciada en el `lifespan`. Toda su E/S es asíncrona, así que las rutas HTTP responden durante la curación.

```mermaid
flowchart LR
    gw["api-gateway"] -->|"/internal/audit/*"| api
    subgraph cs["cleaning-service :3004 (backend_net)"]
        api["API FastAPI<br/>health · audit"]
        coord["CurationCoordinator<br/>ciclo de vida"]
        det["Fases 1-4<br/>movies_stage · reviews_stage<br/>(reglas puras)"]
        sem["Fases 5a/5b<br/>semantic_movies · semantic_reviews"]
        llm["LLMProvider<br/>GeminiProvider + caché"]
        gql["RepositoryGraphQLClient"]
        mcpc["RepositoryMCPClient"]
        pub["AMQPEventPublisher"]
        coord --> det --> gql
        coord --> sem
        sem --> mcpc
        sem --> llm
        coord --> pub
        api --> gql
        api -.->|"snapshot"| coord
    end
    gql -->|"POST /internal/graphql"| repo["repository"]
    mcpc -->|"POST /internal/mcp"| repo
    llm -->|"HTTPS generateContent"| gemini["API de Gemini<br/>(gemma-4-26b-a4b-it)"]
    pub -->|"catalog.cleaned"| mq["RabbitMQ starflix.events"]
    repo --> mongo[("MongoDB")]
```

## Módulos

| Módulo | Responsabilidad |
|---|---|
| `app/main.py` | Fábrica `create_app` con dependencias inyectables. Inicia y detiene el coordinador en el `lifespan`. Middleware de `X-Request-Id`. |
| `app/api/` | `health.py` (liveness + estado de curación) y `audit.py` (mapeo exacto al contrato de `frontend/src/types/audit.ts`). |
| `app/clients/` | GraphQL de `repository`, `Repository MCP` (Streamable HTTP), publicador AMQP. |
| `app/llm/` | Puerto `LLMProvider`, adaptador de la API de Gemini, prompts y caché de inferencias. |
| `app/pipeline/*_rules.py` | Funciones puras de normalización: no hacen E/S y se testean de forma exhaustiva. |
| `app/pipeline/*_stage.py`, `semantic_*.py` | Barridos por cursor, armado de parches, auditoría y escrituras en lote. |
| `app/pipeline/coordinator.py` | Máquina de estados `pending → running → done/degraded`, reanudación por `runId`, índices y publicación del evento. |

## Límites de red y de datos

- Vive solo en `backend_net`; la única salida a internet es la API de Gemini. No accede a MongoDB: toda lectura y escritura pasa por `repository`, con GraphQL para lo determinístico y MCP para las etapas con LLM.
- El LLM no recibe herramientas: el orquestador decide qué ve el modelo y valida cada respuesta antes de escribir (ver [integracion-mcp-llm.md](integracion-mcp-llm.md)).
- No hay estado propio en disco. Todo el estado durable está en `system_state`, `audit_logs` y `movies_quarantine`, a través de `repository`. Por eso el servicio no necesita volumen.

## Stack (D5)

`fastapi`, `uvicorn`, `httpx`, `mcp`, `pydantic-settings`, `aio-pika`, y `pytest` + `pytest-asyncio` para las pruebas. No comparte código con otros servicios.

---

## Referencias

- Ver [decisiones-de-diseno.md](decisiones-de-diseno.md) para detalles sobre las decisiones que justifican esta estructura.
- Ver [ciclo-de-vida.md](ciclo-de-vida.md) para detalles sobre los arranques en frío, en caliente y el modo degradado.
- Ver [componentes.md](../../../docs/arquitectura/componentes.md) para detalles sobre las responsabilidades de `cleaning-service` en el sistema.
