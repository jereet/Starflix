# Integración con `Repository MCP` y el LLM

Cómo combina `cleaning-service` el LLM local con `Repository MCP` en las etapas semánticas (D1).

## Reparto de responsabilidades

| Operación | Canal | Motivo |
|---|---|---|
| Barridos y correcciones determinísticas, cuarentena, índices, `materializeUsers`, `system_state`, lecturas de `/audit` | GraphQL | Volumen alto, lotes de hasta 5.000 y lógica determinística. |
| Diagnóstico inicial y final (`get_curation_snapshot`) | MCP | Contadores de violaciones del contrato, registrados en los logs y en `system_state.curation.metrics`. |
| Casos residuales de `movies` (fase 5a) | MCP + LLM | `get_anomalous_movies_batch` → LLM → `apply_movie_curation_decisions`. |
| Ratings nulos de `reviews` (fase 5b) | MCP + LLM | `get_unrated_reviews_batch` → LLM → `apply_review_inferences`. |

**Frontera de seguridad:** el LLM nunca recibe herramientas ni acceso directo a MCP.
- El orquestador lee los lotes, arma el prompt, valida la respuesta y recién después llama a la herramienta de escritura.
- Las herramientas de `repository` vuelven a validar cada valor (rangos, existencia y que no se pise un rating válido) y escriben la auditoría con el `before` real y la justificación del modelo.
- La creación de índices y el estado de la curación quedan fuera del alcance de MCP.

## Fase 5a. Casos residuales de `movies`

1. Se recorre `get_anomalous_movies_batch(focus="field_violations")` y se toman **solo** dos tipos de caso:
   - `year` en texto con más de un año candidato válido (por ejemplo, `"2006è2007"`), que las reglas no pudieron desambiguar con `released`;
   - `imdb.rating` numérico fuera de `0..10`.

   Las demás violaciones que reporta MCP (por ejemplo, `year: null`) no son datos corruptos y se ignoran.
2. Los casos se agrupan por campo y se envían en micro-lotes de `LLM_BATCH_SIZE` como líneas numeradas, con la longitud exacta del lote forzada por el JSON Schema (D12):
   - **`imdb_rating`:** el modelo **decide** si el valor es un error de escala con la etiqueta `escala 0-100` o `irrecuperable`. El **reescalado lo calcula el código** (`x / 10`, redondeado a un decimal y validado en `0..10`). En las pruebas, el modelo de 1.5b calculaba mal la división (por ejemplo, `53 → 10.0`), por eso no se le delega la aritmética.
   - **`year`:** el modelo devuelve la posición del candidato más plausible, o `null`. El código valida que la posición exista.
3. Cualquier etiqueta inválida, o un lote sin respuesta interpretable, se registra como `null` (no disponible) con una justificación explícita. Así la curación nunca deja un valor fuera de contrato.
4. `apply_movie_curation_decisions` aplica las correcciones y audita como `invalid_year` o `invalid_imdb_rating` (`status: fixed`), con el modelo y la justificación en `llm`. La justificación se arma con la decisión del modelo, por ejemplo: «El modelo interpretó 84 como un rating en escala 0-100; se reescaló a 8.4».

```mermaid
sequenceDiagram
    participant C as cleaning-service
    participant M as Repository MCP
    participant L as Ollama
    C->>M: get_anomalous_movies_batch(after_id)
    M-->>C: items {id, title, raw_fields}
    C->>C: filtrar años ambiguos e IMDb fuera de 0..10
    C->>L: micro-lote + JSON Schema
    L-->>C: etiquetas o posiciones (longitud exacta)
    C->>C: calcular el valor final y validarlo (o null)
    C->>M: apply_movie_curation_decisions(run_id, model, fixes)
    M-->>C: applied_fixes, rejected
```

## Fase 5b. Inferencia de calificaciones en `reviews`

Llegan a esta fase las reseñas sobrevivientes con `rating: null`: las ~900 originales más las que la fase 3 anuló por estar fuera de `1..5`.

1. **Lectura:** `get_unrated_reviews_batch` entrega páginas por cursor (`MCP_BATCH_SIZE`, 25 por defecto) con `{id, movie_title, comment}`.
2. **Caché por comentario normalizado** (`trim`, espacios colapsados y minúsculas): cada texto único se le pregunta al modelo una sola vez por corrida. Los textos repetidos dentro de una página o ya vistos en páginas anteriores reutilizan la decisión.
3. **Inferencia:** los textos pendientes van en micro-lotes de `LLM_BATCH_SIZE` (5 por defecto) como líneas numeradas `[película] comentario`, recortadas a 400 caracteres. El JSON Schema exige `{labels: [...]}`, con exactamente una etiqueta por reseña tomada del enum `muy positiva | positiva | mixta | negativa | muy negativa | sin opinión` (D12).
4. **Validación por ítem** (`label_to_decision`):
   - Cada etiqueta se convierte en una calificación de 5 a 1, o en `remove_review` si es `sin opinión`.
   - Una etiqueta fuera del enum, o una respuesta con otra cantidad de elementos, hace que esos ítems se reintenten hasta `LLM_MAX_RETRIES` veces.
   - Agotados los reintentos, la reseña se elimina, como exige la spec, con la justificación "El modelo no devolvió una calificación válida tras N intentos".
5. **Escritura:** `apply_review_inferences` aplica cada página.
   - Las inferencias quedan auditadas como `llm_rating_inference` / `inferred`, con modelo, justificación y comentario original. La justificación se deriva de la etiqueta del modelo, por ejemplo: «El modelo clasificó la opinión como "positiva", equivalente a 4 estrellas».
   - Las bajas por falta de opinión evaluable quedan como `llm_rating_inference` / `removed`.
   - La herramienta rechaza (`already_rated`) cualquier intento de pisar un rating válido existente.

**Doble registro (D10):** las reseñas cuyo rating original era inválido (por ejemplo, `999`) ya tienen una entrada `spam_review` de la fase 3 con el valor original. La entrada de esta fase registra la transición `null → rating inferido`.

**Rendimiento en CPU:** con `qwen2.5:1.5b` en la máquina de referencia (~7,5 tokens/s), las ~2.100 reseñas se resuelven con ~850 textos únicos, es decir, ~170 llamadas de 5 ítems de ~4–5 s cada una (alrededor de 13 minutos).

---

## Referencias

- Ver [contrato-mcp.md](../../repository/docs/contrato-mcp.md) para detalles sobre las herramientas y guardrails de `Repository MCP`.
- Ver [modelo-local-ollama.md](modelo-local-ollama.md) para detalles sobre el proveedor local y la espera del modelo.
