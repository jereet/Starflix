# Especificación de recomendaciones

## Generales

Entregar recomendaciones personalizadas y de películas similares a partir de modelos e índices precalculados (alimentados vía `Repository`), con latencia mínima y sin cómputo pesado durante las peticiones del usuario.

## Requerimientos

### Requerimiento: Recomendaciones personalizadas

El sistema DEBE devolver una lista de películas recomendadas para un usuario según su historial de calificaciones y reseñas.

#### Escenario: Usuario con historial
- **CUANDO** el frontend solicita recomendaciones para un usuario con interacciones previas
- **ENTONCES** el sistema devuelve una lista acotada de películas ordenadas por afinidad estimada
- **Y** excluye las películas que el usuario ya calificó

#### Escenario: Usuario sin historial suficiente
- **CUANDO** el frontend solicita recomendaciones para un usuario sin historial o con historial insuficiente
- **ENTONCES** el sistema devuelve una lista de respaldo (*baseline*) basada en popularidad y calificación ponderada
- **Y** informa que se trata de recomendaciones generales

### Requerimiento: Recomendación de películas similares

El sistema DEBE devolver películas similares a una película dada, basándose en afinidad temática o en patrones de co-calificación.

#### Escenario: Película con vecinos calculados
- **CUANDO** el usuario abre la ficha de una película y solicita similares
- **ENTONCES** el sistema devuelve una lista acotada de películas relacionadas
- **Y** no incluye la película consultada dentro de los resultados

#### Escenario: Película sin suficientes datos
- **CUANDO** no existen datos suficientes para calcular similares de una película
- **ENTONCES** el sistema devuelve una lista vacía o un respaldo por género sin fallar

### Requerimiento: Resultados precalculados

El motor de recomendaciones DEBE construir sus modelos e índices fuera del ciclo de una petición HTTP y NO DEBE reentrenar modelos ni calcular similitudes contra todo el catálogo durante una solicitud del usuario.

#### Escenario: Petición de recomendaciones
- **CUANDO** llega una solicitud de recomendaciones
- **ENTONCES** el servicio responde consultando estructuras precalculadas en memoria o persistidas
- **Y** no ejecuta entrenamiento ni un recorrido completo del catálogo en esa petición

### Requerimiento: Latencia objetivo

Los endpoints de recomendaciones DEBEN responder en menos de 100 ms para el percentil 95 bajo carga normal, una vez completada la inicialización.

#### Escenario: Medición de latencia con el sistema listo
- **CUANDO** se realizan consultas repetidas de recomendaciones con el sistema plenamente operativo
- **ENTONCES** el percentil 95 de los tiempos de respuesta es inferior a 100 ms

#### Escenario: Sistema aún inicializando
- **CUANDO** el recomendador todavía no completó su indexación
- **ENTONCES** responde de inmediato `423 RECOMMENDATIONS_INDEXING` con el header `Retry-After: 10`
- **Y** no intenta calcular recomendaciones en ese momento

### Requerimiento: Persistencia para arranque en caliente

El motor DEBE persistir sus estructuras precalculadas en disco para reutilizarlas en reinicios posteriores sin repetir la indexación inicial completa.

#### Escenario: Reinicio con artefactos persistidos
- **CUANDO** el servicio se reinicia sobre un volumen con artefactos válidos de una indexación previa
- **ENTONCES** carga las estructuras precalculadas en memoria en pocos segundos
- **Y** queda inmediatamente operativo sin volver a barrer ni entrenar sobre todo el catálogo

### Requerimiento: Indexación inicial tras la curación

El motor DEBE construir su índice o modelo inicial cuando recibe el evento `catalog.cleaned` en RabbitMQ (cola durable `catalog.cleaned`) y publicar `recommendations.ready` solo al activar un índice nuevo. NO DEBE publicarlo al cargar artefactos previos en arranque en caliente ni ante un `catalog.cleaned` con el mismo `dataVersion` del índice activo.

#### Escenario: Señal de catálogo curado
- **CUANDO** el motor recibe `catalog.cleaned` desde RabbitMQ
- **ENTONCES** inicia la indexación o entrenamiento inicial con el dataset saneado (leído vía `Repository`)
- **Y** al activar el índice nuevo publica `recommendations.ready` en RabbitMQ

#### Escenario: Arranque en caliente sin republicación
- **CUANDO** el servicio carga un índice válido persistido en `recommendation_data`
- **ENTONCES** queda operativo sin publicar `recommendations.ready`

#### Escenario: `catalog.cleaned` repetido
- **CUANDO** llega un `catalog.cleaned` con el mismo `dataVersion` del índice activo
- **ENTONCES** conserva el índice vigente sin reconstruirlo ni publicar `recommendations.ready`

### Requerimiento: Disponibilidad condicionada

Las recomendaciones DEBEN permanecer deshabilitadas hasta que la curación del catálogo y la indexación del motor hayan finalizado.

#### Escenario: Consulta antes de estar listo
- **CUANDO** el frontend solicita recomendaciones durante el arranque en frío
- **ENTONCES** el sistema responde `423 RECOMMENDATIONS_INDEXING` con `Retry-After: 10`
- **Y** no devuelve resultados calculados sobre datos sucios

### Requerimiento: Recomendaciones en la página principal

La home DEBE presentar las recomendaciones en un carrusel principal de 10 películas y, con usuario activo, en rieles por motivo, sin quedar vacía durante el arranque en frío.

#### Escenario: Visitante sin usuario activo
- **CUANDO** se abre la home sin usuario activo
- **ENTONCES** el carrusel principal muestra 10 películas populares elegidas al azar entre más populares de las que se muestran, con un orden nuevo en cada carga de página
- **Y** cada slide lleva la etiqueta “Aclamada por Starflix”
- **Y** no se muestran rieles de recomendaciones ni indicador numérico de posición

#### Escenario: Usuario activo con reseñas positivas
- **CUANDO** se abre la home con un usuario activo que calificó películas con 4 o 5 estrellas
- **ENTONCES** el carrusel muestra 10 películas sin duplicados: 4 “Recomendada para vos”, 3 “Porque te gustó <Título>” y 3 “Aclamada por Starflix”, intercaladas
- **Y** si una fuente no alcanza, se completa con las otras
- **Y** debajo se muestran, en orden, “Recomendados para vos”, “Aclamadas por Starflix” y hasta tres rieles “Porque te gustó <Título>”, uno por película que gustó (5★ primero y luego las más recientes)

#### Escenario: Usuario activo sin reseñas positivas
- **CUANDO** el usuario activo no tiene reseñas con 4 o 5 estrellas
- **ENTONCES** no se muestran rieles “Porque te gustó” ni slides con ese motivo
- **Y** el carrusel se completa con personalizadas y aclamadas

#### Escenario: Recomendaciones aún no disponibles
- **CUANDO** las recomendaciones responden `423` al abrir la home, con o sin usuario activo
- **ENTONCES** el carrusel muestra 10 películas del catálogo elegidas al azar con una etiqueta neutra
- **Y** los rieles de recomendaciones se ocultan y se muestra el aviso de espera
- **Y** ni el carrusel ni los rieles cambian hasta que el usuario recarga la página

---

## Referencias

- Ver [componentes.md](../arquitectura/componentes.md) para detalles sobre el `Recommendation Service`, su estrategia *baseline* y la persistencia de artefactos precalculados.
- Ver [contratos.md](../arquitectura/contratos.md) para detalles sobre los endpoints de recomendaciones, `GET /api/users/{userId}/reviews` y los eventos `catalog.cleaned` y `recommendations.ready`.
- Ver [frontend.md](../arquitectura/frontend.md) para detalles sobre la composición de la home y el bloqueo de secciones por `423`.
- Ver [infraestructura.md](../arquitectura/infraestructura.md) para detalles sobre el volumen `recommendation_data`.
- Ver [ciclo-vida.md](ciclo-vida.md) para detalles sobre la habilitación progresiva tras la indexación inicial.
