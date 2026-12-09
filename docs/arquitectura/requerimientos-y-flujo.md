# Requerimientos y flujo

## Flujo de componentes a partir de requerimientos

### RF-01. Exploración del catálogo
Frontend → API Gateway → Catalog Service → Repository → MongoDB(Movies)

Referencia:
* Vista de películas con posters visuales.

### RF-02. Búsqueda y filtrado
Frontend → API Gateway → Catalog Service → Repository → MongoDB(Movies)

Referencia:
* Búsqueda por título y filtros por género

### RF-03. Consulta de información de películas
Frontend → API Gateway → Catalog Service → Repository → MongoDB(Movies) 
→ Repository → MongoDB(Reviews)

Referencia:
* Visualización completa de la información técnica, sinopsis (plot / fullplot), reparto, director y listado navegable de las críticas y calificaciones históricas de la comunidad presentes en la base.

### RF-04. Identificación de usuarios
Frontend → API Gateway → Catalog Service → Repository → MongoDB (Users, materializada desde Reviews)

Referencia:
* Un selector simple (dropdown o buscador) que permita elegir con qué usuario del catálogo (usr_0001 a usr_2000) se está interactuando. Esto permite:
  * Ver las recomendaciones personalizadas generadas para ese perfil en base a su historial previo.
  * Emitir nuevos votos en su nombre.

### RF-05. Emisión de valoraciones y reseñas
Frontend → API Gateway → Interaction Service → Repository (validación de usuario y película)  
Interaction Service → RabbitMQ (cola `interactions`) → Interaction Worker → Repository → MongoDB(Reviews)  
Frontend → API Gateway → Interaction Service → Repository → MongoDB(Reviews) (`GET /api/interactions`: reseña vigente del usuario)

Referencia:
* El usuario califica (escala de 1 a 5 estrellas) y escribe su reseña en una misma acción.

### RF-06. Gestión asincrónica de interacciones
Frontend → API Gateway → Interaction Service → Repository (validación) → RabbitMQ (cola `interactions`)  
       → Interaction Worker → Repository → MongoDB(Reviews)

Referencia:
* Publicación de una interacción.
* Flujo asincrónico: el frontend envía una interacción que se encola en RabbitMQ. Un microservicio consumidor desacoplado toma el mensaje de la cola y lo persiste de forma segura en MongoDB.

### RF-07. Recomendaciones personalizadas
Frontend → API Gateway → Recommendation Service → [Modelos e índices precalculados] Repository → MongoDB(Movies/Reviews)

Referencia:
* En la página principal, con usuario activo: "Recomendados para vos" (personalizadas), "Aclamadas por Starflix" (populares) y hasta tres "Porque te gustó <Título>" (similares a películas que el usuario calificó con 4–5★; sus reseñas se leen vía Frontend → API Gateway → Catalog Service → Repository). El carrusel principal mezcla los tres motivos; sin usuario activo muestra solo populares al azar.

### RF-08. Recomendación de películas similares
Frontend → API Gateway → Recommendation Service → [Modelos e índices precalculados] Repository → MongoDB(Movies/Reviews)

Referencia:
* En la ficha de película: "Películas similares" (basadas en afinidad temática o covisualización).

---

Nota del enunciado:  
[IMPORTANTE] El punto neurálgico de creatividad del proyecto: La cátedra otorga libertad técnica absoluta para la concepción del motor de recomendaciones. Pueden utilizar cualquiera de los enfoques vistos en clase o técnicas avanzadas de la industria: 
* Filtrado colaborativo: descomposición matricial o vecinos cercanos con scikit-surprise (SVD, SVD++, NMF, KNNWithMeans) aprovechando la densidad del catálogo de reviews.
* Filtrado basado en contenido: normalización de metadatos (metadata soup con director, reparto, géneros y sinopsis) y similitud coseno mediante bolsa de palabras (CountVectorizer), TF-IDF o embeddings vectoriales. 
* Modelos híbridos y baselines: fórmulas de rating ponderado (ej. baseline de IMDb), esquemas de dos etapas (retrieval + re-ranking).
* Modelos basados en grafos o redes neuronales 

---

### RF-09. Curación y normalización de datos
Cleaning Service → [Reglas determinísticas] Repository → MongoDB(movies, reviews, movies_quarantine)  
Cleaning Service → Repository MCP (lotes y escrituras validadas) → Repository → MongoDB(reviews, movies)  
Cleaning Service → LLM (Gemma 4, sin herramientas)

Referencia:
* En un principio, los datos del dataset se encuentran con problemas, en el primer levantamiento del servidor deben curarse.

---

Nota del enunciado:  
Reglas determinísticas y validación de integridad:
* Detectar y deduplicar películas redundantes.
* Normalizar tipos corruptos (años como strings "1994" o "2015è", duraciones como "120 min" o negativas).
* Homogeneizar géneros (convertir strings delimitados "Action, Drama" en list[str]).
* Normalizar ratings de IMDb y limpiar espacios espurios en títulos.
* Purgar o clasificar comentarios spam/basura ("...", "", "none", "test", "1234", "asdf", "asdfghjkl" se purgan; "ok", "idk", "n/a", "no comment" se clasifican conservando el voto).
* Corregir fechas guardadas como strings dispares a tipo fecha ISO (ISODate).
* Eliminar reseñas huérfanas cuyos movie_id no existan en la colección de películas.
* Resolver colisiones de votos duplicados de un mismo usuario sobre una misma película.

---

### RF-10. Resolución semántica mediante LLM
Cleaning Service → Repository MCP (lotes y escrituras validadas) → Repository → MongoDB(reviews)  
Cleaning Service → LLM (Gemma 4, sin herramientas)

Referencia:
* Esto es cuando por ejemplo hay un rating null pero se tiene una reseña de ese usuario. En tal caso el LLM debe inferir una puntuación de rating en base a la reseña.

### RF-11. Auditoría de curación de datos
Cleaning Service → Repository → MongoDB (Audit Logs)

Referencia:
* Registro de auditoría de cada corrección determinística e inferencia del LLM realizada durante la curación de datos.

### RF-12. Visualización de auditoría
Frontend → API Gateway → Cleaning Service → Repository → MongoDB (Audit Logs)

Referencia:
* Una vista especializada que permita a los evaluadores inspeccionar el resumen macro de la curación y visualizar el detalle de los registros depurados o inferidos por el agente.

### RF-13. Gestión del estado de inicialización y RF-14. Disponibilidad progresiva de funcionalidades
Cleaning Service → RabbitMQ (`catalog.cleaned`) → Recommendation Service (cola durable)  
RabbitMQ (`catalog.cleaned`) → Interaction Service y API Gateway (colas temporales)  
Recommendation Service → RabbitMQ (`recommendations.ready`, solo al activar un índice nuevo) → API Gateway (cola temporal)  
API Gateway → Frontend (SSE en `GET /api/events`)

Referencia:
* RabbitMQ coordina la finalización del proceso de limpieza (`catalog.cleaned`) para que `Recommendation Service` genere las recomendaciones sobre el dataset curado.
* `Interaction Service` se habilita al recibir `catalog.cleaned` o, en arranque en caliente, al leer `systemState` con estado `done` en `Repository`.
* Al activar un índice nuevo, `Recommendation Service` publica `recommendations.ready` en RabbitMQ (no lo republica en arranque en caliente).
* `API Gateway` no almacena estado de negocio ni consulta a `Repository`: los microservicios condicionados devuelven `423` con `Retry-After` mientras no están operativos, y el Gateway escucha `catalog.cleaned` y `recommendations.ready` para avisar al frontend por SSE (`GET /api/events`) cuándo se habilitan esas funcionalidades.

---

Nota del enunciado:  
[IMPORTANTE] Se deben restringir las funcionalidades dependientes del saneamiento completo: el módulo de recomendaciones debe permanecer deshabilitado o en espera, y la emisión de nuevas valoraciones/reseñas debe pausarse o condicionarse hasta que el catálogo adquiera consistencia.

---

### RF-15. Traducción de contenidos (deseable, implementado) y RF-16. Asistente cinéfilo conversacional (deseable, fuera de alcance)
Frontend → API Gateway (`POST /api/ai/translate`) → AI Service → LLM (Gemini 3.5 Flash-Lite vía API de Gemini)  
AI Service → Repository (GraphQL `translations` / `saveTranslations`) → MongoDB (`translations`)

* **RF-15 (implementado):** la ficha de película ofrece un desplegable de idioma (`es`, `en`, `pt`, `fr`, `de`, `it`). Al elegir uno, el frontend traduce la sinopsis corta y extendida (una solicitud por lote) y las reseñas visibles (otra solicitud por lote), ambas con orden 1:1, conservando el título original y sin alterar calificaciones ni autores. `AI Service` reutiliza las traducciones guardadas en `translations` y solo llama al LLM por los textos faltantes. Ante `503` (LLM no disponible o timeout de 30 s del Gateway) la interfaz conserva el texto original y muestra un aviso.
* **RF-16 (fuera de alcance):** el chat conversacional no forma parte de la entrega; no existe `POST /api/ai/chat`.

Referencia:
* Traducción dinámica multilingüe de contenidos:  
Dado que el catálogo semilla cuenta con sinopsis y opiniones de usuarios en inglés, es altamente deseable que el sistema integre un LLM para traducir al español (o a un idioma seleccionado por el usuario desde una suite de idiomas) todo texto recuperado de la base de datos (descripciones, tramas y reseñas de la comunidad), preservando preferentemente los nombres propios o títulos originales de las películas, con caché persistida mediante `Repository`.
* Asistente cinéfilo conversacional (chat interactivo):  
Un chat integrado en la interfaz web donde el usuario pueda dialogar interactivamente con una IA cinéfila ("Recomiéndame una película de ciencia ficción de los años 90 con un giro inesperado", "¿Qué tienen en común Inception e Interstellar?"), respondiendo con conocimiento del catálogo y justificando las sugerencias.

---

## Referencias

- Ver [README.md](../README.md) para detalles sobre el diagrama general de arquitectura.
- Ver [componentes.md](componentes.md) para detalles sobre las responsabilidades de cada microservicio mencionado en los flujos.
- Ver [contratos.md](contratos.md) para detalles sobre los endpoints REST y eventos de RabbitMQ que implementan estos flujos.
- Ver [ciclo-vida.md](../specs/ciclo-vida.md) para detalles sobre escenarios de arranque en frío, arranque en caliente y disponibilidad progresiva.
