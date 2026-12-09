# Starflix (DCIC-Flix26)

Plataforma web de catálogo cinematográfico basada en microservicios políglotas, ingesta asincrónica con RabbitMQ, motor de recomendaciones precalculado de baja latencia y curación de datos asistida por un LLM.

---

## Ejecución

Requisitos: Docker con Docker Compose v2.

```bash
cp .env.example .env
# Completar GEMINI_API_KEY en .env (la clave se entrega por separado)
docker compose up --build
```

El `.env` solo hace falta para cargar `GEMINI_API_KEY`: todas las demás variables tienen valores por defecto en `docker-compose.yml`, así que `docker compose up --build` funciona también sin ese archivo (con la curación en `degraded` y la traducción no disponible).

- La aplicación queda disponible en `http://localhost` (puerto `FRONTEND_PORT`, por defecto `80`). Es el único puerto publicado al host.
- **Arranque en frío** (primera vez o tras `docker compose down -v`): MongoDB importa el dataset semilla y `cleaning-service` cura los datos. La curación completa con el LLM tarda entre 9 y 15 minutos. Durante ese tiempo el catálogo y las reseñas se pueden explorar; las recomendaciones y el envío de reseñas quedan bloqueados y la interfaz muestra un aviso. Cuando cada funcionalidad se habilita, la interfaz avisa que hay que recargar la página.
- **Arranque en caliente** (`docker compose down` + `docker compose up`): los datos curados y el índice de recomendaciones persisten en volúmenes, así que todo queda operativo de inmediato, sin repetir la curación ni la indexación.
- **Sin `GEMINI_API_KEY`**: la curación aplica todas las reglas determinísticas y queda en estado `degraded`, reintentando cada 45 s. Mientras tanto no se publica `catalog.cleaned`, así que las recomendaciones y las interacciones no se habilitan. La traducción responde `503` y la interfaz muestra un aviso, sin afectar el resto de la plataforma.
- Para empezar de cero: `docker compose down -v`.

---

## Arquitectura

![Diagrama de arquitectura](docs/diagramas/starflix-arquitectura-final.png)

| Componente | Stack | Rol |
|---|---|---|
| `frontend` | React + Nginx | SPA; Nginx sirve los estáticos y hace de proxy de `/api/*` hacia el Gateway. |
| `api-gateway` | Go | Entrada única `/api/*`, validación de borde, proxy sin estado y avisos SSE (`GET /api/events`). |
| `catalog-service` | Node.js (Fastify) | Películas, búsqueda, filtros, reseñas y usuarios (solo lectura). |
| `interaction-service` | Go | Valida votos contra `Repository` y los publica en RabbitMQ (`202 Accepted`). |
| `interaction-worker` | Go | Consume la cola `interactions` y persiste las reseñas de forma idempotente. |
| `recommendation-service` | Python (FastAPI, NumPy/SciPy/scikit-learn) | Índice híbrido precalculado; responde en milisegundos. |
| `cleaning-service` | Python (FastAPI) | Curación del dataset con reglas y LLM, auditoría para `/audit`. |
| `ai-service` | Python (FastAPI) | Traducción de sinopsis y reseñas con Gemini 3.5 Flash-Lite y caché en `Repository`. |
| `repository` | Python (GraphQL + MCP) | Única puerta a MongoDB: GraphQL para los servicios y `Repository MCP` para las etapas con LLM de la curación. |
| `mongodb`, `rabbitmq` | Imágenes oficiales | Persistencia (`peliculas-proyectos`) y mensajería (`starflix.events`). |

**Mensajería:** exchange `starflix.events` (topic) con dos colas durables: `interactions` (ingesta de votos) y `catalog.cleaned` (dispara la indexación del recomendador). `recommendations.ready` es un evento sin cola durable. `interaction-service` y `api-gateway` escuchan los hitos con colas temporales exclusivas.

**Habilitación progresiva:** cada servicio expresa su estado en sus respuestas. Catálogo y auditoría responden siempre con los datos vigentes. `interaction-service` responde `423 SYSTEM_NOT_READY` y `recommendation-service` responde `423 RECOMMENDATIONS_INDEXING`, ambos con `Retry-After: 10`, hasta estar operativos. El Gateway no guarda estado: retransmite los `423` y convierte `catalog.cleaned` y `recommendations.ready` en eventos SSE para que el frontend avise que hay que recargar.

### Arquitectura de redes

| Red | Miembros | Propósito |
|---|---|---|
| `frontend_net` | `frontend`, `api-gateway` | Tráfico del navegador hacia el backend. |
| `backend_net` | `api-gateway`, microservicios, `repository`, `rabbitmq` | Comunicación entre servicios (HTTP interno y AMQP). |
| `data_net` | `repository`, `mongodb` | Acceso a la capa de datos. |

Por qué tres redes:

- **Defensa en profundidad:** `frontend` solo pertenece a `frontend_net` y `mongodb` solo a `data_net`, así que el frontend no puede resolver ni alcanzar la base. Se verifica con `docker compose exec frontend getent hosts mongodb`, que falla.
- **Entrada única:** `api-gateway` es el único servicio que pertenece a `frontend_net` y a `backend_net`. Todo pedido del navegador pasa por su validación de borde.
- **Persistencia centralizada:** `repository` es el único servicio de negocio en `data_net`. Ningún microservicio abre conexión a MongoDB, y las decisiones del LLM llegan a los datos solo a través de `Repository MCP`, que valida y audita cada escritura.
- **Superficie mínima:** solo `frontend` publica un puerto al host (`FRONTEND_PORT`). Las rutas `/internal/*` y los puertos de MongoDB y RabbitMQ no se exponen.

---

## Estrategia de limpieza y uso del LLM

`cleaning-service` cura el dataset en el primer arranque, en seis fases. Las fases 1 a 4 son determinísticas e idempotentes y se completan siempre antes de depender del LLM.

1. **Normalización de `movies`:** limpia espacios en los títulos, convierte años en texto (`"2015è"` → `2015`), duraciones (`"120 min"` → `120`, negativas → valor absoluto o `null`), géneros delimitados a `list[str]` y ratings/votos de IMDb fuera de escala o en texto.
2. **Deduplicación:** agrupa por título normalizado y año, conserva la versión más completa con una regla determinística y mueve las copias a `movies_quarantine`.
3. **Saneamiento de `reviews`:** reasigna las reseñas de películas duplicadas a la película canónica, elimina reseñas huérfanas, identidades fuera de `usr_0001`–`usr_2000` y comentarios basura (`""`, `"..."`, `"none"`, `"test"`, `"1234"`, `"asdf"`, `"asdfghjkl"`), y clasifica los comentarios sin opinión (`"ok"`, `"idk"`, `"n/a"`, `"no comment"`): conserva el voto y vacía el texto. Convierte fechas heterogéneas a `ISODate` (descarta las no interpretables o futuras) y lleva los ratings fuera de `1..5` a `null`.
4. **Votos duplicados:** consolida cada par `(user_id, movie_id)` en un único voto vigente, lo que habilita el índice único.
5. **Etapas semánticas con LLM:** **Gemma 4 vía la API de Gemini** se usa solo donde una regla no alcanza:
   - años con varios candidatos que la fecha de estreno no desambigua;
   - reseñas con rating `null`: el modelo infiere una calificación 1–5 a partir del texto, o indica que la reseña se elimine si no hay una opinión evaluable.

   El LLM no recibe herramientas. El orquestador lee los lotes desde `Repository MCP`, valida cada respuesta (solo enteros 1–5 o un año candidato) y escribe mediante herramientas MCP que vuelven a validar y auditan con la justificación del modelo.
6. **Cierre:** crea los índices post-curación, materializa `users`, marca el estado `done` y publica `catalog.cleaned`.

- **Estados** (`system_state`): `pending` → `running` → `done`. Si el LLM no está disponible pasa a `degraded` y reintenta cada 45 s, sin publicar `catalog.cleaned`.
- **Idempotencia y reanudación:** si la curación se interrumpe, se reanuda con el mismo `runId`. Las entradas de auditoría tienen clave determinística, así que nada se duplica. En arranque en caliente (`done`) no se reprocesa ni se republica.

Ver [services/cleaning-service/docs/](services/cleaning-service/README.md) para detalles sobre las reglas exactas por anomalía, los prompts y las mediciones del modelo.

### Ruta oculta `/audit`

La vista de auditoría funciona en `http://localhost/audit`. Se accede solo por URL directa: no está enlazada en la navegación. Muestra:

- **Métricas macro:** estado de la curación y totales de anomalías detectadas, corregidas, eliminadas, enviadas a cuarentena e inferidas por tipo.
- **Detalle:** registros paginados y filtrables con el valor antes y después, el motivo y, en las decisiones del LLM, el modelo, la justificación y el comentario original.

Se puede consultar mientras la curación está en curso (muestra los totales acumulados) y una vez finalizada.

---

## Motor de recomendaciones

**Problema:** el catálogo curado tiene alrededor de 19.130 películas y 58.900 valoraciones de 2.000 usuarios. Cada usuario tiene una mediana de 24 votos, pero las películas siguen una cola larga muy marcada: ~35 % no tiene reseñas, ~37 % tiene 1 o 2, y solo ~5 % supera las 20. Casi todo el catálogo tiene, en cambio, metadatos ricos.

**Decisión: ensamble híbrido adaptativo.** Un filtrado colaborativo puro ignoraría más del 70 % del catálogo por falta de votos (*item cold start*). Uno basado solo en contenido desaprovecharía las valoraciones y sobreespecializaría. Por eso se combinan tres capas, con un peso que depende del soporte de cada película:

1. **Baseline bayesiano:** rating ponderado estilo IMDb que combina la señal interna de la comunidad con la de IMDb reescalada. Se usa para usuarios sin historial suficiente (`strategy: "popular"`, menos de 3 votos) y como regularizador de calidad.
2. **Contenido:** TF-IDF sobre una *metadata soup* (géneros, directores, reparto, guionistas, década, título y sinopsis) reducido con LSA (`TruncatedSVD`, 128 dimensiones). El perfil del usuario se pondera por sus calificaciones y se enriquece con el texto de sus reseñas positivas.
3. **Colaborativo:** Biased SVD (48 factores) sobre los residuos de la matriz dispersa, para la afinidad usuario → película. Para películas similares se suma Item-KNN con coseno amortiguado por la cantidad de co-valoraciones.

- **Recomendaciones personalizadas:** el peso colaborativo crece con la cantidad de votos de la película candidata. En la cola larga, el ranking migra hacia contenido y baseline.
- **Películas similares:** combinan similitud temática en LSA con co-calificación. Si una película no tiene texto ni votos, se usa Jaccard sobre géneros.
- **Post-ranking:** MMR liviano para diversificar y topes de dos películas por director y por franquicia en cada riel.

**Alternativas descartadas:**

| Alternativa | Motivo |
|---|---|
| LLM en tiempo de consulta | Incumple la latencia y no admite todo el catálogo en contexto. |
| Embeddings densos | Exigen descargar pesos y alargan el arranque; TF-IDF + LSA corre offline en segundos. |
| `scikit-surprise` | Es incompatible con `numpy >= 2` y requiere toolchain C en la imagen. |
| Redes neuronales | Con ~3 votos promedio por película sobreajustan la cola larga. |

**Baja latencia (`< 100 ms`):** todo el cómputo pesado ocurre fuera de las peticiones.

- Al recibir `catalog.cleaned`, el servicio lee el dataset curado vía `Repository`, entrena en un hilo de fondo y precalcula el Top-K de cada usuario y de cada película.
- El índice resultante es inmutable, ocupa menos de 25 MB en RAM y responde cada consulta con lecturas O(1), en menos de 2 ms.
- El índice se construye una sola vez por versión del catálogo curado (`dataVersion` de `catalog.cleaned`): los votos que llegan después por `interactions` se persisten, pero no recalculan las recomendaciones.
- Hasta tener índice, el servicio responde `423 RECOMMENDATIONS_INDEXING`.
- **Warm start:** los artefactos se guardan de forma atómica en el volumen `recommendation_data` (`.npz` + JSON con hashes SHA-256, sin `pickle`) y se cargan en menos de un segundo al reiniciar. Si faltan pero la curación ya terminó, el servicio se reindexa solo.

Ver [modelo-y-algoritmos.md](services/recommendation-service/docs/modelo-y-algoritmos.md) para detalles sobre la formulación matemática completa y el análisis del dataset.

---

## Integración del LLM en la interfaz: traducción dinámica

El catálogo semilla tiene sinopsis y reseñas en inglés. La ficha de cada película ofrece un **desplegable de idioma** con español, inglés, portugués, francés, alemán e italiano (`es`, `en`, `pt`, `fr`, `de`, `it`). Al elegir un idioma, la interfaz traduce:

- **la sinopsis** (corta y extendida), en una solicitud por lote (`texts`, `contentType: "synopsis"`), y
- **las reseñas visibles** de la página actual, en una sola solicitud por lote (`texts`, `contentType: "review"`). La respuesta mantiene el orden 1:1 y solo se reemplaza el texto del comentario; autor, fecha y calificación no cambian.

El título de la película no se traduce: se envía como `movieTitle` con `preserveTitle: true` y el prompt instruye conservar el título original y los nombres propios (actores, personajes, directores, lugares).

**Flujo:** `frontend` → `POST /api/ai/translate` → `api-gateway` (validación de borde) → `ai-service` → Gemini 3.5 Flash-Lite.

- **Caché persistida:** `ai-service` calcula una clave determinística por texto, idioma, modelo y contexto, y consulta la colección `translations` a través de `Repository` (GraphQL `translations` / `saveTranslations`; nunca accede a MongoDB directo). Si todos los textos ya están en caché responde sin llamar al LLM (`cached: true`); en un lote parcial solo envía al modelo los textos faltantes y persiste los nuevos. Si `Repository` falla, la traducción se devuelve igual y solo se pierde el guardado.
- **Modelo:** **Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`) vía la API de Gemini**. Comparte `GEMINI_API_KEY` con la curación, pero usa otro modelo para no competir por su cuota: medido sobre 10 reseñas reales, Flash-Lite traduce en ~1,7 s contra ~9,8 s de Gemma 4.
- **Límites:** Gemini 3.5 Flash-Lite admite 15 solicitudes y 250.000 tokens por minuto, con cuota independiente de la de Gemma 4 que usa `cleaning-service`. Cada lote de reseñas cuenta como una sola solicitud y los aciertos de caché no consumen cuota. Se aceptan hasta 50 textos por lote y 4.000 caracteres por texto.
- **Reintentos:** ante `429`, `5xx`, timeouts o JSON inválido, `ai-service` hace hasta 3 intentos (15 s por intento) con backoff exponencial con jitter, dentro de un presupuesto total de 24 s. Si se agotan, responde `503 LLM_UNAVAILABLE` con `Retry-After: 10`.
- **Timeout y aviso:** el Gateway espera hasta 30 s a `ai-service`; si vence, responde `503 UPSTREAM_UNAVAILABLE`. Ante cualquier error la interfaz conserva el texto original y muestra un aviso (*toast*). Una traducción que termine después del corte igual queda en caché y el siguiente intento la obtiene al instante.

**Fuera de alcance:** el asistente cinéfilo conversacional (chat, RF-16) no forma parte de esta entrega; no existe `POST /api/ai/chat`.

Ver [ai-service](services/ai-service/README.md) para detalles sobre el contrato interno, la caché y el adaptador de Gemini, y [ia.md](docs/specs/ia.md) para detalles sobre los escenarios verificables.

---

## Estructura del repositorio y documentación

```text
Starflix/
├── frontend/             # SPA React servida por Nginx
├── services/
│   ├── api-gateway/
│   ├── catalog-service/
│   ├── interaction-service/
│   ├── interaction-worker/
│   ├── recommendation-service/
│   ├── cleaning-service/
│   ├── ai-service/
│   └── repository/
├── dataset/              # Dataset semilla e inicialización de MongoDB
├── docs/                 # Documentación de arquitectura, datos y especificaciones
└── docker-compose.yml
```

- Ver [docs/README.md](docs/README.md) para detalles sobre la arquitectura general, los flujos entre componentes y el índice de la documentación.
- Ver [contratos.md](docs/arquitectura/contratos.md) para detalles sobre los endpoints `/api/*`, los eventos de RabbitMQ y la habilitación progresiva.
- Ver [infraestructura.md](docs/arquitectura/infraestructura.md) para detalles sobre el compose, las redes y los volúmenes.
- Ver [docs/specs/](docs/README.md#especificaciones-specs) para detalles sobre las especificaciones verificables por capacidad.
- Ver los README de [api-gateway](services/api-gateway/README.md), [catalog-service](services/catalog-service/README.md), [interaction-service](services/interaction-service/README.md), [interaction-worker](services/interaction-worker/README.md), [recommendation-service](services/recommendation-service/README.md), [cleaning-service](services/cleaning-service/README.md), [ai-service](services/ai-service/README.md), [repository](services/repository/README.md) y [frontend](frontend/README.md) para detalles sobre la implementación de cada componente.
