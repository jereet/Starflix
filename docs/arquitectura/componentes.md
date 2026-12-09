# Componentes Arquitectónicos

## Frontend - Cliente
Frontend es el encargado de comunicarse con el usuario y mostrar la información del sistema.

## API Gateway - Microservicio
API Gateway es la única entrada al backend por medio del frontend (`/api/*`):
* Enruta cada solicitud al microservicio correspondiente (`/internal/*`) y aplica validación de borde (`400 BAD_USER_INPUT`).
* Es un proxy **sin estado**: no consulta a `Repository` ni guarda estado de negocio; retransmite sin cambios las respuestas de los servicios, incluidos los `423` con `Retry-After`.
* Escucha `catalog.cleaned` y `recommendations.ready` en RabbitMQ con colas temporales y los traduce en avisos SSE (`GET /api/events`) para que el frontend sugiera recargar la página.

## Catalog Service - Microservicio
Servicio de solo lectura encargado de:
* Obtener las películas.
* Buscar por título.
* Filtrar por género.
* Obtener los detalles de una película.
* Obtener sus reseñas.
* Listar y buscar identidades de usuarios (`GET /internal/users`), sobre la colección `users` materializada por `Repository`.

Es agnóstico del estado del sistema: sirve siempre los datos vigentes, tanto durante la curación como con el catálogo ya saneado.

## Interaction Service e Interaction Worker - Microservicios
Interaction Service recibe valoraciones y reseñas:
* Valida formato y rango, y verifica contra `Repository` que el usuario y la película existan.
* Publica la interacción en RabbitMQ (cola `interactions`) con *publisher confirms* y responde `202 Accepted` sin escribir en la base.
* Devuelve la reseña vigente de un usuario sobre una película (`GET /internal/interactions`), leída vía `Repository`.
* Responde `423 SYSTEM_NOT_READY` con `Retry-After` hasta enterarse de que la curación terminó, por `catalog.cleaned` (cola temporal) o por `systemState` en `done` leído en `Repository`.

Interaction Worker consume la cola `interactions` con `ack` manual y persiste cada reseña de forma idempotente (`upsert` por usuario y película) a través de `Repository`.

## Recommendation Service - Microservicio
Funciones:
* Leer películas, valoraciones y reseñas a través de `Repository`.
* Construir modelos de recomendación y precalcular resultados para responder con baja latencia (`< 100 ms`, sin entrenamiento durante las peticiones).
* Responder solicitudes de recomendaciones personalizadas y de películas similares.
* Mantener una estrategia de **baseline** (rating ponderado) para usuarios sin historial previo.
* **Indexación post-curación y persistencia:** construir el índice en segundo plano al consumir `catalog.cleaned` (cola durable) y persistirlo en el volumen `recommendation_data` para reutilizarlo en reinicios (*warm start*).
* Responder `423 RECOMMENDATIONS_INDEXING` con `Retry-After` hasta tener un índice activo, y publicar `recommendations.ready` solo al activar un índice nuevo.

## Cleaning Service - Microservicio
Encargado de la curación idempotente del catálogo y las reseñas al inicializar el sistema:
* **Idempotencia:** distingue arranque en frío de arranque en caliente para evitar reprocesar datos ya curados.
* **Saneamiento de películas:** detección y deduplicación de redundancias (resguardando duplicados en cuarentena para auditoría) y normalización de metadatos (años, duraciones, géneros, ratings y títulos).
* **Saneamiento de reseñas:** normalización de fechas, purga de spam, eliminación de reseñas huérfanas y consolidación de votos duplicados.
* **Inferencia semántica con LLM (vía `Repository MCP`):** desambiguación de años con varios candidatos y estimación de calificación entera (1–5) a partir del texto de la reseña cuando el rating es nulo (eliminando aquellas que no puedan asociarse a una calificación válida), pasando la curación a estado `degraded` sin publicar `catalog.cleaned` si el proveedor de LLM no está disponible.
* **Auditoría y notificación:** registra cada anomalía corregida o inferida en auditoría y publica `catalog.cleaned` en RabbitMQ al finalizar.

## AI Service - Microservicio
Encargado de las capacidades de IA orientadas al usuario:
* **Traducción dinámica multilingüe** de sinopsis y reseñas a un idioma elegido por el usuario (`es`, `en`, `pt`, `fr`, `de`, `it`), conservando el título original y los nombres propios.
* **Caché persistida** en la colección `translations` mediante `Repository` (GraphQL), para no repetir llamadas al LLM sobre el mismo texto, idioma y modelo.
* **LLM:** Gemini 3.5 Flash-Lite vía la API de Gemini, con la misma `GEMINI_API_KEY` que `Cleaning Service` pero cuota independiente de Gemma 4, con reintentos acotados por debajo del timeout del Gateway y degradación controlada (`503 LLM_UNAVAILABLE`) sin afectar al resto de la plataforma.
* **Fuera de alcance de la entrega:** el asistente cinéfilo conversacional (chat).

## Repository - Microservicio
Interfaz común y centralizada de acceso a los modelos de la base de datos, que abstrae la instancia concreta de persistencia (MongoDB) frente al resto de los microservicios:
* Centraliza las operaciones de lectura y escritura sobre las colecciones del sistema (`movies`, `reviews`, `audit_logs`, `system_state`, `translations`, `movies_quarantine` y `users`, esta última materializada desde `reviews`).
* Aísla la lógica de consultas, índices y esquema de almacenamiento del resto de la plataforma.
* Incluye la implementación de **`Repository MCP`** para exponer acceso controlado a los datos en los flujos asistidos por LLM (por ejemplo, `Cleaning Service`): el orquestador del servicio lee los lotes y aplica por MCP las decisiones del modelo ya validadas; el LLM no recibe herramientas.

---

## Referencias

- Ver [README.md](../README.md) para detalles sobre el diagrama general y el flujo entre componentes.
- Ver [contratos.md](contratos.md) para detalles sobre endpoints REST, eventos de RabbitMQ y habilitación progresiva.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre las colecciones e índices gestionados por `Repository`.
- Ver [infraestructura.md](infraestructura.md) para detalles sobre redes, volúmenes y orquestación en Docker Compose.
