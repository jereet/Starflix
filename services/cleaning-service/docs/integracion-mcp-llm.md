# Integración con `Repository MCP` y el LLM

Cómo combina `cleaning-service` el LLM (Gemma 4 vía la API de Gemini, D13) con `Repository MCP` en las etapas semánticas (D1).

## Reparto de responsabilidades

| Operación | Canal | Motivo |
|---|---|---|
| Barridos y correcciones determinísticas, cuarentena, índices, `materializeUsers`, `system_state`, lecturas de `/audit` | GraphQL | Volumen alto, lotes de hasta 5.000 y lógica determinística. |
| Diagnóstico inicial y final (`get_curation_snapshot`) | MCP | Contadores de violaciones del contrato, registrados en los logs y en `system_state.curation.metrics`. |
| Años de `movies` con varios candidatos (fase 5a) | MCP + LLM | `get_anomalous_movies_batch` → LLM → `apply_movie_curation_decisions`. |
| Ratings nulos de `reviews` (fase 5b) | MCP + LLM | `get_unrated_reviews_batch` → LLM → `apply_review_inferences`. |

**Frontera de seguridad:** el LLM nunca recibe herramientas ni acceso directo a MCP.
- El orquestador lee los lotes, arma el prompt, valida la respuesta y recién después llama a la herramienta de escritura.
- Las herramientas de `repository` vuelven a validar cada valor (rangos, existencia y que no se pise un rating válido) y escriben la auditoría con el `before` real y la justificación del modelo.
- La creación de índices y el estado de la curación quedan fuera del alcance de MCP.

## Fase 5a. Años de `movies` con varios candidatos

1. Se recorre `get_anomalous_movies_batch(focus="field_violations")` y se toman **solo** los `year` en texto con más de un año candidato válido (por ejemplo, `"2006è2007"`), que las reglas no pudieron desambiguar con `released`. Las demás violaciones que reporta MCP (por ejemplo, `year: null`) no son datos corruptos y se ignoran. Los ratings de IMDb fuera de rango ya los resolvió la fase 1 con una regla determinística (D3).
2. Los casos van en lotes de `LLM_BATCH_SIZE`, con un id local por ítem, el título, el valor crudo y los candidatos. El modelo devuelve `[{id, year, justification}]`.
3. El código acepta solo un año que esté entre los candidatos. Cualquier otra respuesta, o un lote sin respuesta interpretable, se registra como `null` (no disponible) con una justificación explícita.
4. `apply_movie_curation_decisions` aplica las correcciones y audita como `invalid_year` (`status: fixed`), con el modelo y la justificación redactada por el modelo en `llm`.

```mermaid
sequenceDiagram
    participant C as cleaning-service
    participant M as Repository MCP
    participant L as Gemma 4 (API de Gemini)
    C->>M: get_anomalous_movies_batch(after_id)
    M-->>C: items {id, title, raw_fields}
    C->>C: filtrar años con varios candidatos
    C->>L: micro-lote + JSON Schema
    L-->>C: [{id, year, justification}]
    C->>C: validar el año contra los candidatos (o null)
    C->>M: apply_movie_curation_decisions(run_id, model, fixes)
    M-->>C: applied_fixes, rejected
```

## Fase 5b. Inferencia de calificaciones en `reviews`

Llegan a esta fase las reseñas sobrevivientes con `rating: null`: las ~900 originales más las que la fase 3 anuló por estar fuera de `1..5`.

Las que tienen comentario vacío o sin opinión (`ok`, `idk`, `n/a`, `no comment`) no se mandan al LLM: no hay texto del que inferir la nota, así que se eliminan con `spam_review` sin consultarlo (D14). Tras la fase 3 no debería quedar ninguna, porque ya las elimina por falta de rating.

1. **Lectura por ventanas:** `get_unrated_reviews_batch` entrega páginas por cursor (`MCP_BATCH_SIZE`, 100) con `{id, movie_title, comment}`. Las páginas se acumulan en ventanas de 500 reseñas, de modo que siempre haya lotes suficientes para ocupar los `LLM_CONCURRENCY` lugares; procesar página por página dejaba lotes chicos y la concurrencia ociosa (medido: ~1,7 s por texto contra ~0,7 s). Las decisiones se escriben al cerrar cada ventana, así que una interrupción solo pierde la ventana en curso.
2. **Caché por comentario normalizado** (`trim`, espacios colapsados y minúsculas): cada texto único se le pregunta al modelo una sola vez por corrida. Los textos repetidos dentro de una ventana o ya vistos en ventanas anteriores reutilizan la decisión.
3. **Inferencia:** los textos pendientes van en lotes de `LLM_BATCH_SIZE` (25), con hasta `LLM_CONCURRENCY` lotes en paralelo (2). Cada ítem lleva un id local del lote (`"1"`, `"2"`, …) en lugar del ObjectId. El modelo devuelve `[{id, action, rating, justification}]`, con `action` en `infer_rating | remove_review` y una justificación breve en español.
4. **Validación por ítem** (`parse_decision`):
   - Se acepta `infer_rating` solo con un entero `1..5` (se rechazan booleanos y decimales) y `remove_review` sin rating.
   - Los ítems inválidos o ausentes en la respuesta se reintentan hasta `LLM_MAX_RETRIES` veces.
   - Si la respuesta no es JSON interpretable, se reintenta el lote entero.
   - Agotados los reintentos, la reseña se elimina, como exige la spec, con la justificación "El modelo no devolvió una calificación válida tras N intentos".
   - Esta baja solo ocurre cuando el modelo **responde** sin una decisión válida. Si el proveedor no responde (errores `429`/`5xx` o de red agotados, o un rechazo no transitorio), la fase se corta sin escribir la ventana en curso y la curación pasa a `degraded` (D13). Ver [decisiones-de-diseno.md](decisiones-de-diseno.md) para detalles sobre esta decisión (D15).
5. **Escritura:** `apply_review_inferences` aplica cada ventana en tramos de hasta 100 decisiones (tope de `repository`).
   - Las inferencias quedan auditadas como `llm_rating_inference` / `inferred`, con modelo, justificación del modelo y comentario original.
   - Las bajas quedan como `llm_rating_inference` / `removed`: las que decide el modelo con `remove_review` (comentario sin opinión evaluable, incluidos los hechos neutros sin valoración, según el prompt) y las de reintentos agotados.
   - La herramienta rechaza (`already_rated`) cualquier intento de pisar un rating válido existente.

**Doble registro (D10):** las reseñas cuyo rating original era inválido (por ejemplo, `999`) ya tienen una entrada `invalid_review_rating` de la fase 3 con el valor original. La entrada de esta fase registra la transición `null → rating inferido`.

**Rendimiento** (medido con `gemma-4-26b-a4b-it`, 2 lotes concurrentes):
- **Volumen:** según el arranque, llegan entre ~2.050 y ~2.130 reseñas sin rating, con ~840 textos únicos. La última medición de punta a punta procesó 2.129 reseñas: 1.288 se resolvieron por la caché (textos repetidos) y el resto en 35 llamadas al LLM.
- **Velocidad:** ~0,67 s por texto, lo que deja la fase 5b en ~14 minutos.
- **Calidad**, contra las calificaciones reales del dataset: 83% de acierto exacto y 97–98% dentro de ±1 estrella.

---

## Referencias

- Ver [contrato-mcp.md](../../repository/docs/contrato-mcp.md) para detalles sobre las herramientas y guardrails de `Repository MCP`.
- Ver [proveedor-llm.md](proveedor-llm.md) para detalles sobre el proveedor de LLM, la resiliencia ante saturación y las mediciones.
