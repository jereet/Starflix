# Especificación de ciclo de vida del sistema

## Generales

Coordinar el arranque en frío y en caliente del sistema, propagar los hitos de curación e indexación vía RabbitMQ (`catalog.cleaned` y `recommendations.ready`) y habilitar las funcionalidades del frontend de forma progresiva sin acoplar al API Gateway con `Repository`.

## Requerimientos

### Requerimiento: Detección del tipo de arranque

El sistema DEBE distinguir entre un arranque en frío, con datos crudos o volumen vacío, y un arranque en caliente, con datos ya saneados.

#### Escenario: Volumen vacío
- **CUANDO** el sistema arranca sobre una base sin datos curados
- **ENTONCES** se clasifica como arranque en frío e inicia el proceso de curación

#### Escenario: Volumen con datos curados
- **CUANDO** el sistema arranca sobre una base cuyo catálogo ya fue saneado
- **ENTONCES** se clasifica como arranque en caliente y omite la limpieza completa

### Requerimiento: Secuencia de arranque en frío

En un arranque en frío, el sistema DEBE inicializar el dataset, ejecutar la curación y luego disparar la indexación del recomendador antes de habilitar las funcionalidades dependientes.

#### Escenario: Primera ejecución completa
- **CUANDO** se ejecuta `docker compose up --build` sobre un entorno limpio
- **ENTONCES** MongoDB carga el dataset semilla
- **Y** el Cleaning Service diagnostica y sanea los datos vía `Repository`
- **Y** al finalizar publica `catalog.cleaned` para disparar la indexación del recomendador
- **Y** al completarse, el recomendador publica `recommendations.ready` y el frontend habilita todas sus capacidades

### Requerimiento: Arranque en caliente rápido

En un arranque en caliente, los servicios DEBEN detectar el estado saneado previo y quedar operativos en pocos segundos, con el frontend plenamente habilitado desde el inicio.

#### Escenario: Reinicio con datos persistidos
- **CUANDO** se reinicia el sistema sobre un volumen ya curado
- **ENTONCES** no se repite la limpieza pesada ni la indexación inicial completa
- **Y** los microservicios responden con funcionalidad completa desde el primer momento

### Requerimiento: Evento de catálogo curado

Al finalizar la curación, el Cleaning Service DEBE publicar el evento `catalog.cleaned` en RabbitMQ.

#### Escenario: Publicación del evento de datos listos
- **CUANDO** el agente termina de sanear el catálogo
- **ENTONCES** publica `catalog.cleaned` en RabbitMQ
- **Y** el evento incluye información suficiente para que el recomendador inicie su indexación y el API Gateway notifique la novedad al frontend

### Requerimiento: Evento de recomendador operativo

Al activar un índice nuevo, el Recommendation Service DEBE publicar el evento `recommendations.ready` en RabbitMQ. No lo republica al cargar un índice previo en arranque en caliente ni ante un `catalog.cleaned` con el mismo `dataVersion`.

#### Escenario: Publicación del evento de recomendaciones listas
- **CUANDO** el recomendador construye y activa un índice nuevo
- **ENTONCES** publica `recommendations.ready` en RabbitMQ
- **Y** el API Gateway lo traduce en el evento SSE `recommendations.available` para que el frontend avise que hay recomendaciones disponibles

### Requerimiento: Disponibilidad progresiva durante el arranque

El frontend DEBE mantener siempre disponible la exploración del catálogo y la lectura de reseñas, y DEBE restringir recomendaciones y nuevas interacciones hasta que los microservicios respectivos estén operativos.

#### Escenario: Funcionalidades durante la curación
- **CUANDO** el sistema está en arranque en frío mientras la curación está en curso
- **ENTONCES** el catálogo, los posters, las descripciones y las reseñas previas son visibles según los datos actuales en MongoDB
- **Y** las recomendaciones y el envío de nuevas valoraciones responden `423` con `Retry-After`, y el frontend oculta o deshabilita esas secciones mostrando un aviso de espera

#### Escenario: Recomendador indexando
- **CUANDO** la curación terminó pero el recomendador aún se está indexando
- **ENTONCES** el catálogo y las interacciones quedan habilitados
- **Y** el recomendador responde `423` con `Retry-After` mientras la indexación sigue en preparación

#### Escenario: Sistema plenamente operativo
- **CUANDO** ambos procesos finalizaron
- **ENTONCES** todos los microservicios entregan respuestas completas
- **Y** el frontend, al recibir el evento SSE o al detectar en segundo plano que el endpoint bloqueado ya responde, avisa que la funcionalidad está disponible y la habilita al recargar la página, sin intervención sobre el backend

#### Escenario: Curación degradada por indisponibilidad del LLM
- **CUANDO** la curación pasa a estado `degraded` por indisponibilidad del proveedor de LLM
- **ENTONCES** el catálogo y las reseñas históricas permanecen visibles en modo lectura
- **Y** las recomendaciones y el envío de nuevas interacciones permanecen deshabilitados sin emitirse `catalog.cleaned`

### Requerimiento: Consistencia tras reinicio de servicios

Únicamente `Cleaning Service` persiste su estado de curación en MongoDB vía `Repository`, mientras que `Recommendation Service` conserva su condición operativa a través de sus artefactos persistidos en disco, de modo que un reinicio del API Gateway o de cualquier servicio no haga retroceder la interfaz a un estado anterior.

#### Escenario: Reinicio del API Gateway
- **CUANDO** el API Gateway se reinicia después de que el sistema alcanzó el estado operativo
- **ENTONCES** las solicitudes siguen recibiendo respuestas completas, porque el Gateway no guarda estado y cada servicio responde según su propia condición operativa

#### Escenario: Reinicio antes de finalizar la curación
- **CUANDO** `Cleaning Service` se reinicia antes de que la curación haya alcanzado el estado `done`
- **ENTONCES** ejecuta nuevamente la curación de forma idempotente y mantiene el estado en curso hasta completarla y publicar `catalog.cleaned`

---

## Referencias

- Ver [contratos.md](../arquitectura/contratos.md) para detalles sobre la cola durable `catalog.cleaned`, el evento `recommendations.ready` (sin cola durable) y la habilitación progresiva.
- Ver [curacion.md](curacion.md) para detalles sobre la idempotencia y el estado degradado de `Cleaning Service`.
- Ver [recomendaciones.md](recomendaciones.md) para detalles sobre la indexación inicial y disponibilidad condicionada del recomendador.
- Ver [deploy.md](deploy.md) para detalles sobre arranque en frío (`down -v`) y arranque en caliente (`down` / `up`).
