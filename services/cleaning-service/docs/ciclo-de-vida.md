# Ciclo de vida de la curación

`CurationCoordinator` (`app/pipeline/coordinator.py`) se inicia en el `lifespan` de FastAPI como tarea en segundo plano. La API HTTP (`/health` y `/internal/audit/*`) responde desde el primer instante, mientras la curación avanza.

## Estados persistidos (`system_state.curation.status`)

```mermaid
stateDiagram-v2
    [*] --> pending: volumen nuevo
    pending --> running: arranque en frío
    running --> running: reinicio a mitad de corrida (se reanuda con el mismo runId)
    running --> degraded: LLM no disponible o índice único en conflicto
    degraded --> degraded: reintento cada 45 s, el LLM sigue sin responder
    degraded --> running: el LLM responde
    running --> done: fases 1 a 6 completas
    done --> done: arranque en caliente
    done --> [*]
```

- **`runId`** (`run_YYYYMMDDTHHMMSSZ`): identifica la corrida en `audit_logs` y se guarda en `curation.metrics.runId`. Si la curación se interrumpe (`running`) o se degrada, la siguiente ejecución **reutiliza el mismo `runId`**. Como las entradas de auditoría tienen clave determinística, nada se duplica.
- **`dataVersion`:** al llegar a `done` toma el valor del `runId`. Es la versión que viaja en `catalog.cleaned` y la que `recommendation-service` asocia a su índice.
- **`metrics`:** se actualiza al comienzo de cada fase con la fase en curso y los totales parciales. Al cerrar contiene los totales por fase y los dos diagnósticos de `get_curation_snapshot()`.

## Arranque en frío o recuperación

```mermaid
sequenceDiagram
    participant C as cleaning-service
    participant R as repository
    participant O as Ollama
    participant Q as RabbitMQ
    C->>R: systemState
    R-->>C: pending / running / degraded
    C->>R: updateCurationState(running, runId)
    C->>O: prefetch (descarga del modelo en segundo plano)
    C->>R: fases 1 a 4 por GraphQL (idempotentes)
    C->>O: ensure_ready (hasta 600 s)
    C->>R: fases 5a y 5b vía MCP + LLM
    C->>R: ensurePostCurationIndexes + materializeUsers
    C->>R: updateCurationState(done, dataVersion = runId)
    C->>Q: catalog.cleaned (persistente, con confirmación)
```

- **Idempotencia:** las fases 1 a 4 solo generan cambios sobre datos que todavía violan el contrato. Por eso una reanudación pasa rápido por ellas y retoma el trabajo pendiente, que en general son las reseñas con `rating: null`.
- **Índices post-curación (D8):** si `ensurePostCurationIndexes` devuelve `CONFLICT`, se vuelve a ejecutar la fase 4 una vez. Si el conflicto persiste, la curación pasa a `degraded` sin marcar `done` y se reintenta más tarde.
- **Orden de cierre:** primero se persiste `done` y recién después se publica el evento. Si RabbitMQ no está disponible, el publicador reintenta hasta lograrlo, sin revertir un estado que ya es verdadero.

## Modo degradado

- **Primer intento:** si al terminar las fases determinísticas el modelo no está listo dentro de `LLM_READY_TIMEOUT_S`, o Ollama deja de responder durante las fases 5a o 5b, se persiste `degraded` con `metrics.degradedReason` y **no** se publica `catalog.cleaned`.
- **Reintentos:** cada `DEGRADED_RETRY_INTERVAL_S` (45 s) se verifica si el LLM ya responde, lo que vuelve a disparar la descarga si hacía falta. Mientras no responda, el estado sigue en `degraded`. Cuando responde, la curación se reanuda con el mismo `runId` y termina en `done`.
- **Otras fallas:** si se cae `repository` o MCP a mitad de la corrida, la ejecución se reintenta con la misma cadencia. El estado persistido queda en `running` (o en el último que se pudo escribir).

## Arranque en caliente

Si `systemState` ya está en `done`, el coordinador:
- no reprocesa datos ni vuelve a publicar `catalog.cleaned`;
- solo reasegura los índices post-curación, una operación idempotente y rápida;
- deja el servicio listo para servir auditoría en pocos segundos.

---

## Referencias

- Ver [flujo-curacion.md](flujo-curacion.md) para detalles sobre las reglas de cada fase.
- Ver [ciclo-vida.md](../../../docs/specs/ciclo-vida.md) para detalles sobre los requerimientos de arranque en frío y en caliente del sistema.
