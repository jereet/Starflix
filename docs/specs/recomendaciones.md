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
- **ENTONCES** responde de inmediato indicando que aún no está disponible (respuesta parcial o `423`)
- **Y** no intenta calcular recomendaciones en ese momento

### Requerimiento: Actualización en segundo plano

El motor DEBE actualizar sus estructuras de recomendación en segundo plano ante cambios en las interacciones o el catálogo, sin afectar la latencia de las consultas en curso.

#### Escenario: Actualización en segundo plano
- **CUANDO** el recomendador refresca sus modelos tras nuevas interacciones o una nueva versión del catálogo
- **ENTONCES** ejecuta el recálculo en segundo plano
- **Y** las consultas siguen respondiendo con la versión vigente mientras tanto

### Requerimiento: Indexación inicial tras la curación

El motor DEBE construir su índice o modelo inicial cuando recibe el evento `catalog.cleaned` en RabbitMQ y publicar `recommendations.ready` al finalizar.

#### Escenario: Señal de catálogo curado
- **CUANDO** el motor recibe `catalog.cleaned` desde RabbitMQ
- **ENTONCES** inicia la indexación o entrenamiento inicial con el dataset saneado (leído vía `Repository`)
- **Y** al finalizar publica `recommendations.ready` en RabbitMQ

### Requerimiento: Disponibilidad condicionada

Las recomendaciones DEBEN permanecer deshabilitadas hasta que la curación del catálogo y la indexación del motor hayan finalizado.

#### Escenario: Consulta antes de estar listo
- **CUANDO** el frontend solicita recomendaciones durante el arranque en frío
- **ENTONCES** el sistema responde que la funcionalidad no está disponible todavía
- **Y** no devuelve resultados calculados sobre datos sucios

---

## Referencias

- Ver [componentes.md](../arquitectura/componentes.md) para detalles sobre el `Recommendation Service`, su estrategia *baseline* y la persistencia/actualización en segundo plano.
- Ver [contratos.md](../arquitectura/contratos.md) para detalles sobre los endpoints de recomendaciones y los eventos `catalog.cleaned` y `recommendations.ready`.
- Ver [infraestructura.md](../arquitectura/infraestructura.md) para detalles sobre el volumen `recommendation_data`.
- Ver [ciclo-vida.md](ciclo-vida.md) para detalles sobre la habilitación progresiva tras la indexación inicial.
