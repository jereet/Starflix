# Especificación de ingesta de interacciones

## Generales

Recibir votos y reseñas en una sola acción y persistirlos de forma asincrónica a través de RabbitMQ (exchange `starflix.events`, routing key `interaction.created`, cola `interactions`), absorbiendo ráfagas sin bloquear al usuario ni escribir directamente en la base de datos desde el cliente.

## Requerimientos

### Requerimiento: Emisión unificada de voto y reseña

El frontend DEBE permitir calificar una película de 1 a 5 estrellas y escribir un comentario en una misma acción.

#### Escenario: Envío de una interacción completa
- **CUANDO** el usuario elige una calificación y escribe un comentario
- **ENTONCES** el sistema recibe ambos datos como una única interacción
- **Y** confirma la recepción (`202 Accepted`) al usuario sin esperar la persistencia definitiva

#### Escenario: Comentario opcional
- **CUANDO** el usuario envía solo una calificación sin comentario
- **ENTONCES** el sistema acepta la interacción y registra la reseña sin texto

### Requerimiento: Publicación asincrónica en RabbitMQ

El Interaction Service DEBE publicar cada interacción válida como un mensaje persistente en el exchange `starflix.events` con routing key `interaction.created`, para que `interaction-worker` la consuma desde la cola `interactions`, y responder al cliente sin escribir directamente en `Repository`. El `interaction-service` declara únicamente el exchange; `interaction-worker` declara y enlaza la cola.

#### Escenario: Ráfaga de interacciones
- **CUANDO** llegan muchas interacciones en un período corto
- **ENTONCES** el servicio las publica en el exchange y responde a cada solicitud de forma rápida
- **Y** el frontend no queda bloqueado esperando la escritura en la base

#### Escenario: Confirmación de encolado
- **CUANDO** una interacción válida se publica correctamente
- **ENTONCES** el sistema responde con una confirmación de aceptación
- **Y** la interacción todavía no aparece necesariamente en el catálogo

### Requerimiento: Persistencia desacoplada por el Interaction Worker

Un proceso consumidor independiente DEBE tomar los mensajes de la cola `interactions` y persistirlos de forma segura en la colección de reseñas mediante `Repository`.

#### Escenario: Consumo normal de la cola
- **CUANDO** el Interaction Worker recibe un mensaje de interacción
- **ENTONCES** lo valida y lo persiste a través de `Repository`
- **Y** confirma el procesamiento (`ack` manual) para que el mensaje no se reprocese

#### Escenario: Interacción persistida visible
- **CUANDO** el Worker terminó de persistir una interacción
- **ENTONCES** la nueva reseña aparece en la ficha de la película y en el historial del usuario

### Requerimiento: Idempotencia y resolución de duplicados

El sistema DEBE evitar que un mismo usuario acumule votos duplicados sobre la misma película, resolviendo la colisión de forma determinista mediante `upsert` por `(user_id, movie_id)`.

#### Escenario: Segundo voto del mismo usuario
- **CUANDO** un usuario vuelve a calificar una película que ya calificó
- **ENTONCES** el sistema actualiza su voto existente en lugar de crear un registro duplicado
- **Y** el historial muestra una única calificación vigente por usuario y película

#### Escenario: Reintento de un mensaje ya procesado
- **CUANDO** el Worker recibe nuevamente un mensaje que ya había persistido
- **ENTONCES** el resultado final no cambia y no se generan duplicados

### Requerimiento: Validación de interacciones

El sistema DEBE rechazar interacciones con calificaciones fuera del rango 1 a 5, usuarios inválidos o películas inexistentes, sin publicarlas en el exchange. Por `/api/interactions`, el `api-gateway` valida el formato en el borde y responde `400 BAD_USER_INPUT` sin reenviar la solicitud; `interaction-service` valida además la existencia del usuario y de la película contra `Repository`.

#### Escenario: Calificación inválida
- **CUANDO** llega a `POST /api/interactions` una interacción con calificación 0 o 6
- **ENTONCES** el `api-gateway` responde `400 BAD_USER_INPUT`
- **Y** no se publica ningún mensaje

#### Escenario: Usuario con formato inválido
- **CUANDO** llega a `POST /api/interactions` un `user_id` malformado o fuera de rango (`""`, `usr_1`, `usr_abcd`, `user_0001`, `usr_0000`, `usr_2001`)
- **ENTONCES** el `api-gateway` responde `400 BAD_USER_INPUT`
- **Y** no se publica ningún mensaje

#### Escenario: Usuario inexistente
- **CUANDO** llega un `user_id` bien formado y dentro de `usr_0001`…`usr_2000` que no existe en la colección `users` de `Repository`
- **ENTONCES** `interaction-service` responde `400 USER_NOT_FOUND`
- **Y** no se publica ningún mensaje

#### Escenario: Validación en la API interna
- **CUANDO** se invoca directamente `POST /internal/interactions` con una calificación fuera de rango o un `user_id` malformado
- **ENTONCES** `interaction-service` responde `400 INVALID_RATING` o `400 INVALID_USER_ID` según corresponda
- **Y** no se publica ningún mensaje

#### Escenario: Película inexistente o en cuarentena
- **CUANDO** llega una interacción para una película que no existe en `movies` (incluidas las enviadas a `movies_quarantine` durante la curación)
- **ENTONCES** `interaction-service` responde `404 MOVIE_NOT_FOUND`
- **Y** no se publica ningún mensaje

### Requerimiento: Resiliencia ante fallas transitorias

Si la persistencia falla por una causa transitoria, el Interaction Worker NO DEBE perder la interacción y DEBE reintentar el procesamiento sin confirmar el mensaje hasta que se persista correctamente.

#### Escenario: Persistencia temporalmente no disponible
- **CUANDO** el Worker no puede escribir a través de `Repository`
- **ENTONCES** reintenta el mensaje con backoff (`nack` con `requeue`) sin confirmar el `ack` prematuramente
- **Y** la cola `interactions` no tiene *dead-letter exchange* ni cola de descarte: el mensaje se reintenta hasta persistirse

### Requerimiento: Pausa durante la curación

Mientras el catálogo no esté saneado, el sistema DEBE rechazar o pausar la emisión de nuevas interacciones (`423`) e informar el motivo.

El `interaction-service` se habilita al recibir `catalog.cleaned` por una cola temporal exclusiva o, en arranque en caliente, al leer `systemState` en `Repository` con estado `done`. Mientras tanto responde `423 SYSTEM_NOT_READY` con `Retry-After: 10`; el `api-gateway` se limita a retransmitir esa respuesta al frontend.

#### Escenario: Intento de voto durante el arranque en frío
- **CUANDO** el usuario intenta enviar un voto antes de que la curación finalice
- **ENTONCES** el `interaction-service` responde `423 SYSTEM_NOT_READY` y el Gateway la retransmite
- **Y** el frontend deshabilita la sección de reseña y muestra un aviso de espera

#### Escenario: Reanudación tras la curación
- **CUANDO** el sistema confirma que el catálogo está curado
- **ENTONCES** el `interaction-service` acepta nuevas interacciones sin intervención manual
- **Y** el frontend avisa que las interacciones están disponibles y las habilita al recargar la página

### Requerimiento: Consulta de la reseña propia

El sistema DEBE permitir consultar la reseña vigente de un usuario sobre una película (`GET /api/interactions?movieId&userId`) para mostrarla y precargar el formulario.

#### Escenario: Usuario que ya votó
- **CUANDO** el usuario activo abre la ficha de una película que ya reseñó
- **ENTONCES** el sistema devuelve `200` con su reseña vigente
- **Y** el frontend muestra la tarjeta "Tu reseña" y precarga el formulario

#### Escenario: Usuario sin reseña
- **CUANDO** el usuario activo no reseñó la película
- **ENTONCES** el sistema devuelve `200 {"review": null}`

#### Escenario: Consulta durante la curación
- **CUANDO** la curación no finalizó
- **ENTONCES** el sistema responde `423 SYSTEM_NOT_READY` con `Retry-After: 10`

#### Escenario: Identificadores malformados
- **CUANDO** `movieId` o `userId` no respetan el formato del contrato
- **ENTONCES** el `api-gateway` responde `400 BAD_USER_INPUT` sin consultar a `interaction-service`

---

## Referencias

- Ver [contratos.md](../arquitectura/contratos.md) para detalles sobre `POST /api/interactions`, la cola `interactions`, el payload de `interaction.created` y la semántica de ingesta asincrónica.
- Ver [componentes.md](../arquitectura/componentes.md) para detalles sobre `Interaction Service`, `Interaction Worker` y `Repository`.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre la colección `reviews` y el índice único `(user_id, movie_id)`.
- Ver [ciclo-vida.md](ciclo-vida.md) para detalles sobre la pausa de interacciones durante la curación.
