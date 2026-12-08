# Proveedor de LLM: Gemma 4 vía la API de Gemini

`cleaning-service` usa el modelo `gemma-4-26b-a4b-it` de la API de Gemini (Google AI Studio). Ver [decisiones-de-diseno.md](decisiones-de-diseno.md) para detalles sobre por qué se reemplazó el LLM local (D13).

## Puerto `LLMProvider`

`app/llm/base.py` define el puerto y `GeminiProvider` (`app/llm/gemini.py`) es su única implementación:

| Operación | Endpoint | Comportamiento |
|---|---|---|
| `ensure_ready(timeout)` | `GET /v1beta/models/{modelo}` | Verifica que haya `GEMINI_API_KEY` y que el modelo exista para esa clave, sin consumir inferencias. |
| `generate_json(prompt)` | `POST /v1beta/models/{modelo}:generateContent` | Una única solicitud con instrucciones y datos en el mensaje de usuario, `responseMimeType: application/json`, `temperature: 0` y `thinkingLevel: minimal`. |

**Detalles medidos con la API real** (plan gratuito, diciembre de 2026):

- **Razonamiento interno:** Gemma 4 razona por defecto en partes marcadas `thought: true`, lo que agrega mucha demora (18,7 s para una reseña trivial). `thinkingLevel: "minimal"` lo desactiva; `thinkingBudget` y `thinkingLevel: "low"` devuelven `400`. Las partes de razonamiento se descartan al leer la respuesta.
- **Formato de la respuesta:** a veces devuelve un arreglo suelto en lugar del objeto pedido, y a veces envuelve el JSON en un bloque de código. El parseo acepta las tres formas.
- **Instrucciones:** van dentro del mensaje de usuario, sin `systemInstruction`, para no depender de que el modelo las soporte.
- **Saturación:** los `503 UNAVAILABLE` ("high demand") son frecuentes y llegan sin `Retry-After`. En una ráfaga de 12 solicitudes simultáneas, 8 recibieron `503`.

**Tipos de error:**
- **`LLMUnavailableError`:** falta la clave, el modelo no existe, la solicitud se rechaza (`4xx` no transitorio) o la saturación persiste tras `LLM_MAX_ATTEMPTS` intentos. La curación pasa a `degraded` y se reintenta cada 45 s.
- **`LLMResponseError`:** la respuesta no es JSON. La etapa reintenta ese lote, sin degradar la curación completa.

## Resiliencia ante saturación

- **Backoff exponencial con jitter** ante `429` y `5xx`: espera `min(30 s, 2^intento)` más un valor aleatorio, hasta 10 intentos por solicitud.
- **Concurrencia acotada:** `LLM_CONCURRENCY` es 2 por defecto. Más lotes en vuelo no aceleran y suman rechazos:

| Lotes concurrentes (de 25) | Segundos por reseña | `503` por lote |
|---|---|---|
| 1 | 1,5–1,8 | ~1,1 |
| 2 | 0,67 | ~0,2 |
| 3 | 0,73 | ~1,3 |
| 5 | 0,71 | ~1,8 |

## Calidad

Se midió contra las calificaciones reales de reseñas del dataset (100 a 250 reseñas por prueba): **83% de acierto exacto y 97–98% dentro de ±1 estrella**, con justificaciones breves en español. El modelo local `qwen2.5:1.5b`, en la misma prueba, había dado 39% y 90%.

## Configuración

| Variable del contenedor | Variable en `.env` | Default | Descripción |
|---|---|---|---|
| `GEMINI_API_KEY` | `GEMINI_API_KEY` | vacía | Clave de Google AI Studio. Se entrega aparte y no se commitea. Sin clave, la curación queda en `degraded` después de las fases determinísticas. |
| `LLM_MODEL` | `CLEANING_LLM_MODEL` | `gemma-4-26b-a4b-it` | Alternativas: `gemma-4-31b-it`, `gemini-2.5-flash-lite` (solo 10 RPM en el plan gratuito). |
| `LLM_BATCH_SIZE` | `CLEANING_LLM_BATCH_SIZE` | `25` | Reseñas por solicitud. |
| `LLM_CONCURRENCY` | `CLEANING_LLM_CONCURRENCY` | `2` | Solicitudes en vuelo a la vez. |
| `LLM_MAX_ATTEMPTS` | — | `10` | Intentos por solicitud ante `429`/`5xx`. |
| `LLM_BACKOFF_CAP_S` | — | `30` | Espera máxima entre intentos. |
| `LLM_MAX_RETRIES` | — | `2` | Reintentos de ítems con respuestas inválidas. |
| `LLM_REQUEST_TIMEOUT_MS` | — | `180000` | Timeout de cada solicitud. |

---

## Referencias

- Ver [integracion-mcp-llm.md](integracion-mcp-llm.md) para detalles sobre los prompts, los lotes y el uso de `Repository MCP`.
