# Componentes Arquitectónicos

## Frontend - Cliente
Frontend es el encargado de comunicarse con el usuario y mostrar la información del sistema.

## API Gateway - Microservicio
API Gateway es la única entrada al backend por medio del frontend, recibe las solicitudes y las dirige al microservicio correspondiente.

## Catalog Service - Microservicio
Será el servicio encargado de:
* Obtener las películas.
* Buscar por título.
* Filtrar por género.
* Obtener los detalles de una película.
* Obtener sus reseñas.

## Interaction Service e Interaction Worker - Microservicios
Interaction Service funciona como servicio intermediario para la publicación de reseñas y valoraciones. Encola en RabbitMQ para el procesamiento con 0 delay.  
Interaction Worker las procesa a medida que dispone de tiempo.

## Recommendation service - Microservicio
Funciones:
* Leer películas, valoraciones y reseñas a través de `Repository`.
* Construir modelos de recomendación y precalcular resultados para responder con baja latencia (`< 100 ms`, sin entrenamiento durante las peticiones).
* Responder solicitudes de recomendaciones personalizadas y de películas similares.
* Mantener una estrategia de **baseline** (rating ponderado) para usuarios sin historial previo.
* **Persistencia e indexación post-curación:** persistir resultados precalculados en el volumen `recommendation_data` para evitar recomputar en cada reinicio (*warm start*) y construir el índice en segundo plano cuando concluya la curación del catálogo (`catalog.cleaned`), publicando `recommendations.ready` al finalizar.

## Cleaning Service - Microservicio
Encargado de la curación idempotente del catálogo y las reseñas al inicializar el sistema:
* **Idempotencia:** distingue arranque en frío de arranque en caliente para evitar reprocesar datos ya curados.
* **Saneamiento de películas:** detección y deduplicación de redundancias (resguardando duplicados en cuarentena para auditoría) y normalización de metadatos (años, duraciones, géneros, ratings y títulos).
* **Saneamiento de reseñas:** normalización de fechas, purga de spam, eliminación de reseñas huérfanas y consolidación de votos duplicados.
* **Inferencia semántica con LLM:** estimación de calificación entera (1–5) a partir del texto de la reseña cuando el rating es nulo (eliminando aquellas que no puedan asociarse a una calificación válida), pasando la curación a estado `degraded` sin publicar `catalog.cleaned` si el proveedor de LLM no está disponible.
* **Auditoría y notificación:** registra cada anomalía corregida o inferida en auditoría y publica `catalog.cleaned` en RabbitMQ al finalizar.

## AI Service - Microservicio
Encargado de las capacidades de IA orientadas al usuario (deseables):
* Traducción dinámica multilingüe de contenidos (sinopsis y reseñas), con soporte de caché persistida mediante `Repository`.
* Asistente cinéfilo conversacional fundamentado en el catálogo.
* Integración desacoplada del proveedor de LLM (configurable por entorno entre modelo local o API externa).

## Repository - Microservicio
Interfaz común y centralizada de acceso a los modelos de la base de datos, que abstrae la instancia concreta de persistencia (actualmente MongoDB) frente al resto de los microservicios:
* Centraliza las operaciones de lectura y escritura sobre las colecciones del sistema (`movies`, `reviews`, `audit_logs`, `system_state`, `translations`, `movies_quarantine` y, de materializarse, `users`).
* Aísla la lógica de consultas, índices y esquema de almacenamiento del resto de la plataforma.
* Incluye la implementación de **`Repository MCP`** para exponer acceso controlado a los datos hacia los LLMs utilizados por los microservicios que lo requieran (por ejemplo, `Cleaning Service`).

---

## Referencias

- Ver [README.md](../README.md) para detalles sobre el diagrama general y el flujo entre componentes.
- Ver [contratos.md](contratos.md) para detalles sobre endpoints REST, eventos de RabbitMQ y habilitación progresiva.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre las colecciones e índices gestionados por `Repository`.
- Ver [infraestructura.md](infraestructura.md) para detalles sobre redes, volúmenes y orquestación en Docker Compose.
