# Contratos de `cleaning-service`

Interfaces que expone y consume `cleaning-service`. Los contratos generales del sistema están en [contratos.md](../../../docs/arquitectura/contratos.md); acá se detalla solo lo propio del servicio.

---

## 1. HTTP (`PORT=3004`, red `backend_net`)

Todas las respuestas incluyen `X-Request-Id` (se preserva el recibido desde `api-gateway` o se genera un UUID v4). Los errores usan el sobre uniforme `{"error": {"code", "message"}}`.

### `GET /internal/audit/summary`

`api-gateway` la expone como `GET /api/audit/summary` y la reenvía sin query. La respuesta respeta `AuditSummary` de `frontend/src/types/audit.ts` (valores ilustrativos):

```json
{
  "runId": "run_20261208T101500Z",
  "curationStatus": "running",
  "totalRecords": 5321,
  "byType": {
    "duplicate_movie": 691, "invalid_year": 410, "invalid_runtime": 342,
    "invalid_genres": 378, "invalid_imdb_rating": 827, "title_whitespace": 120,
    "spam_review": 3402, "invalid_date": 910, "orphan_review": 1100,
    "duplicate_vote": 458, "llm_rating_inference": 0
  },
  "updatedAt": "2026-12-08T10:21:03Z"
}
```

- `byType` siempre trae las 11 claves de `AuditAnomalyType`, con `0` cuando no hay registros (la vista `/audit` muestra métricas en cero antes de la primera curación).
- `curationStatus` es el estado persistido en `system_state` (`pending`, `running`, `done` o `degraded`); durante la curación las métricas son parciales.

### `GET /internal/audit/entries?type&page&limit`

`api-gateway` valida `type` contra las 11 categorías, `page >= 1` y `limit` entre `1` y `100`, y reenvía solo esos parámetros. El servicio repite la validación de forma defensiva (`400 BAD_USER_INPUT`). Valores por defecto: `page=1`, `limit=20`.

```json
{
  "items": [
    {
      "id": "…", "runId": "run_…", "anomalyType": "llm_rating_inference",
      "collection": "reviews", "documentId": "573a…", "documentLabel": null,
      "field": "rating", "before": null, "after": 4,
      "reason": "Comentario elogioso sobre la actuación",
      "llm": { "model": "qwen2.5:1.5b", "justification": "…", "confidence": 0.82, "sourceComment": "Great movie…" },
      "status": "inferred", "createdAt": "2026-12-08T10:20:00Z"
    }
  ],
  "page": 1, "limit": 20, "total": 845, "totalPages": 43,
  "hasNextPage": true, "hasPrevPage": false
}
```

Los registros se ordenan del más reciente al más antiguo.

### Errores

| Código HTTP | `code` | Causa |
|---|---|---|
| `400` | `BAD_USER_INPUT` | `type`, `page` o `limit` inválidos. |
| `404` | `ROUTE_NOT_FOUND` | Ruta inexistente. |
| `503` | `REPOSITORY_UNAVAILABLE` | `repository` no responde o MongoDB no está disponible. El sobre estructurado evita que el gateway lo convierta en `UPSTREAM_UNAVAILABLE`. |

Ambas rutas son lecturas livianas: el pipeline de curación corre en segundo plano sin bloquear el event loop, por lo que responden dentro del timeout de 5 s del gateway incluso durante la curación.

---

## Referencias

- Ver [contrato-graphql.md](../../repository/docs/contrato-graphql.md) para detalles sobre `auditSummary` y `auditEntries` en `repository`.
- Ver [auditoria.md](../../../docs/specs/auditoria.md) para detalles sobre los requerimientos de la vista `/audit`.
