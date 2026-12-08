# Especificación del API Gateway

## Generales

Concentrar el acceso al backend en un único punto de entrada liviano (sin acceso directo a `Repository` ni a la base de datos) que enruta solicitudes, valida datos en el borde y notifica al frontend cuando se habilitan funcionalidades vía RabbitMQ.

## Requerimientos

### Requerimiento: Punto único de entrada al backend

El frontend DEBE comunicarse exclusivamente con el API Gateway. Ningún otro servicio backend DEBE ser accesible directamente desde el navegador.

#### Escenario: Solicitud del frontend
- **CUANDO** el frontend necesita catálogo, recomendaciones, interacciones, auditoría o capacidades de IA
- **ENTONCES** envía la solicitud al API Gateway
- **Y** el Gateway la reenvía al microservicio correspondiente

#### Escenario: Acceso directo a un servicio interno
- **CUANDO** un cliente intenta alcanzar un microservicio backend sin pasar por el Gateway
- **ENTONCES** la solicitud no obtiene respuesta funcional desde la red del frontend

### Requerimiento: Ruteo por dominio funcional

El API Gateway DEBE enrutar cada solicitud al servicio responsable: catálogo, interacciones, recomendaciones, curación y auditoría, o experiencias con LLM.

#### Escenario: Ruteo de una consulta de catálogo
- **CUANDO** llega una solicitud de exploración, búsqueda o detalle de películas
- **ENTONCES** el Gateway la deriva al Catalog Service

#### Escenario: Ruteo de una nueva interacción
- **CUANDO** llega una solicitud de voto y reseña
- **ENTONCES** el Gateway la deriva al Interaction Service

#### Escenario: Ruteo de una consulta de auditoría
- **CUANDO** llega una solicitud a la ruta de auditoría
- **ENTONCES** el Gateway la deriva al Cleaning Service

### Requerimiento: Validación de solicitudes en el borde

El API Gateway DEBE validar la forma y los rangos de los datos de entrada antes de derivar una solicitud, rechazando las inválidas con un error de cliente.

#### Escenario: Voto fuera de rango
- **CUANDO** llega un voto con una calificación menor a 1 o mayor a 5
- **ENTONCES** el Gateway responde con un error de solicitud inválida
- **Y** no deriva la solicitud al Interaction Service

#### Escenario: Identificador de usuario inválido
- **CUANDO** una solicitud referencia un usuario malformado (`""`, `usr_1`, `usr_abcd`, `user_0001`) o bien formado pero fuera del conjunto `usr_0001` a `usr_2000` (por ejemplo `usr_0000` o `usr_2001`)
- **ENTONCES** el Gateway responde con un error `400` de solicitud inválida
- **Y** no deriva la solicitud al Interaction Service

### Requerimiento: Intermediación de estado y notificaciones de habilitación

El API Gateway NO DEBE consultar a `Repository` ni persistir estado de negocio en base de datos. DEBE reenviar sin alteración las respuestas de los microservicios (incluidos los bloqueos `423` de servicios condicionados) y mantener en memoria `GET /api/system/status` escuchando `catalog.cleaned` y `recommendations.ready` en RabbitMQ e inicializándose al arrancar contra el estado HTTP de `cleaning-service` y `recommendation-service`.

#### Escenario: Consulta durante el arranque en frío
- **CUANDO** la curación o la indexación de recomendaciones aún están en curso
- **ENTONCES** `catalog-service` responde con los datos vigentes del catálogo, mientras `interaction-service` o `recommendation-service` responden `423` según corresponda
- **Y** el Gateway traslada esas respuestas al frontend sin consultar a `Repository`

#### Escenario: Aviso de habilitación vía RabbitMQ
- **CUANDO** el Gateway recibe `catalog.cleaned` o `recommendations.ready` desde RabbitMQ
- **ENTONCES** actualiza su estado en memoria y expone esa novedad en `GET /api/system/status`
- **Y** el frontend puede refrescar o habilitar los controles correspondientes

### Requerimiento: Manejo de fallas de servicios internos

Cuando un servicio interno no responde o lo hace con error, el API Gateway DEBE devolver una respuesta de error controlada en formato uniforme sin exponer detalles internos ni dejar la solicitud colgada.

#### Escenario: Servicio de recomendaciones no disponible
- **CUANDO** el Recommendation Service no responde dentro del tiempo límite
- **ENTONCES** el Gateway responde con un error `503` de servicio no disponible
- **Y** el frontend puede mostrar un mensaje de reintento al usuario

---

## Referencias

- Ver [contratos.md](../arquitectura/contratos.md) para detalles sobre el mapeo de endpoints `/api/*` → `/internal/*`, formato de errores y eventos RabbitMQ.
- Ver [infraestructura.md](../arquitectura/infraestructura.md) para detalles sobre el aislamiento en `frontend_net` y `backend_net`.
- Ver [ciclo-vida.md](ciclo-vida.md) para detalles sobre la disponibilidad progresiva y las notificaciones de habilitación.
